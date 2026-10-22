"""Class Attainment Report Service (T4.2, DEC-29, DEC-84–DEC-90).

Builds and persists the class-level end-of-semester workbook in the layout of the NBA DLD
template with live Excel formulas.

Stored in REPORTS_DIR (defaults to <backend>/output/reports, absolute path).
Latest generation replaces previous for the same class.
Audited under report.class_generate and report.class_download.
"""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import config
from models import (
    Assessment,
    AssessmentCourseOutcome,
    AttainmentCalculation,
    Class,
    Course,
    CourseOutcome,
    CoursePolicy,
    Document,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    QuestionCOMapping,
    Student,
    StudentMark,
    User,
)
from modules.report.class_workbook_generator import generate_class_attainment_workbook
from services import access, audit, workflow
from services.class_attainment_service import _scheme_marks
from services.course_policy_service import get_latest_course_policy_for_class
from services.errors import ConflictError, NotFoundError, ReportGenerationError
from services.question_numbers import outcome_sort_key
from modules.qp.qp_sets import set_labels
from services.attainment_calc_service import (
    attempt_units, primary_set_label, scored_questions, set_tags, student_set_labels,
)

_DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
OUTPUT_DIR = Path(os.environ.get("REPORTS_DIR", str(_DEFAULT_OUTPUT_DIR))).resolve()


def _class_report_filename(class_id: UUID) -> str:
    return f"class_{class_id}.xlsx"


def _class_report_path(class_id: UUID) -> str:
    return str(OUTPUT_DIR / _class_report_filename(class_id))


def get_class_report_path_for_download(db: Session, user: User, class_id: UUID) -> tuple[Class, str]:
    """Validates access (owner/admin only; others 404) and returns the class and file path.
    Audited under report.class_download.
    """
    klass = db.get(Class, class_id)
    if klass is None or not access.can_access_class(db, user, class_id):
        raise NotFoundError(f"Class {class_id} not found.")

    course = db.get(Course, klass.course_id)
    if not (access.is_admin(user) or (course and course.owner_id == user.id)):
        raise NotFoundError(f"Class {class_id} not found.")

    doc = db.scalar(
        select(Document).where(Document.class_id == class_id, Document.document_type == "CLASS_REPORT")
    )
    path = _class_report_path(class_id)
    if doc is None or not os.path.exists(path):
        raise NotFoundError(f"Class report for class {class_id} has not been generated yet.")

    audit.record(
        db,
        user,
        "report.class_download",
        klass,
        after={"document_id": doc.id, "class_id": class_id},
        summary=f"Downloaded the class attainment report for {klass.class_name}",
    )
    return klass, path


def get_class_report_status(db: Session, user: User, class_id: UUID) -> dict:
    """Returns the calculation gate and existing report metadata."""
    klass = db.get(Class, class_id)
    if klass is None or not access.can_access_class(db, user, class_id):
        raise NotFoundError(f"Class {class_id} not found.")

    course = db.get(Course, klass.course_id)
    if not (access.is_admin(user) or (course and course.owner_id == user.id)):
        raise NotFoundError(f"Class {class_id} not found.")

    assessments = list(
        db.scalars(
            select(Assessment)
            .where(Assessment.class_id == class_id)
            .order_by(Assessment.date.asc().nulls_last(), Assessment.created_at, Assessment.name)
        )
    )
    counted = [a for a in assessments if workflow.counts_in_attainment(a)]
    calculations = {}
    if counted:
        for calc in db.scalars(
            select(AttainmentCalculation).where(
                AttainmentCalculation.assessment_id.in_([a.id for a in counted])
            )
        ):
            calculations[calc.assessment_id] = calc

    pending = [a.name for a in counted if a.id not in calculations]
    doc = db.scalar(
        select(Document).where(Document.class_id == class_id, Document.document_type == "CLASS_REPORT")
    )
    has_file = os.path.exists(_class_report_path(class_id)) if doc else False

    return {
        "class_id": class_id,
        "can_generate": len(counted) > 0 and len(pending) == 0,
        "pending_assessments": pending,
        "total_assessments": len(counted),
        "calculated_assessments": len(calculations),
        "has_report": doc is not None and has_file,
        "document_id": doc.id if doc else None,
        "generated_at": doc.uploaded_at if doc else None,
        "file_size": doc.file_size if doc else None,
    }


def generate_class_report(db: Session, user: User, class_id: UUID) -> tuple[Document, bytes]:
    """Generates the DLD workbook with live Excel formulas, saves it, and records an audit event.
    Owner/admin only; others 404.
    Fails with 409 if any counted assessment card lacks calculation.
    Latest replaces previous.
    """
    klass, workbook_bytes = build_class_workbook(db, user, class_id)
    return _save_class_report(db, user, klass, class_id, workbook_bytes)


def build_class_workbook(
    db: Session, user: User, class_id: UUID, *, require_all: bool = True,
) -> tuple[Class, bytes]:
    """The class workbook's bytes, in memory: nothing is saved or audited
    (used by generate_class_report and scripts/verify_attainment.py, M2.6).
    Same access and gates as the class report. `require_all=False` (the
    verify script only, M2.6b): instead of refusing (409) while a card has no
    calculation, the workbook is built from the calculated cards — a partial
    workbook for checking, never saved."""
    klass = db.get(Class, class_id)
    if klass is None or not access.can_access_class(db, user, class_id):
        raise NotFoundError(f"Class {class_id} not found.")

    course = db.get(Course, klass.course_id)
    if not (access.is_admin(user) or (course and course.owner_id == user.id)):
        raise NotFoundError(f"Class {class_id} not found.")

    policy = get_latest_course_policy_for_class(db, user, class_id)
    if policy is None:
        raise ConflictError("This class has no course policy yet.")

    assessments = list(
        db.scalars(
            select(Assessment)
            .where(Assessment.class_id == class_id)
            .order_by(Assessment.date.asc().nulls_last(), Assessment.created_at, Assessment.name)
        )
    )
    counted = [a for a in assessments if workflow.counts_in_attainment(a)]
    if not counted:
        raise ConflictError("No assessments in this class count towards attainment.")

    calculations: dict[UUID, AttainmentCalculation] = {}
    for calc in db.scalars(
        select(AttainmentCalculation).where(
            AttainmentCalculation.assessment_id.in_([a.id for a in counted])
        )
    ):
        calculations[calc.assessment_id] = calc

    pending = [a.name for a in counted if a.id not in calculations]
    if pending and not require_all:
        counted = [a for a in counted if a.id in calculations]
        pending = []
    if pending:
        raise ConflictError(
            "Cannot generate class report: some assessments have no calculation yet.",
            details={"pending": pending},
        )

    # 1. Instructor, course and class metadata
    owner = db.get(User, course.owner_id) if course and course.owner_id else None
    instructor = (owner.full_name or owner.email or "") if owner else ""
    program_name = (
        policy.program
        or (policy.raw_extraction.get("metadata", {}).get("program_name", "") if policy.raw_extraction else "")
        or (course.department if course else "")
        or ""
    )
    course_name = policy.course_name or (course.name if course else "") or ""
    semester = policy.semester or (klass.semester or "") or ""
    academic_year = policy.academic_year or (klass.academic_year or "") or ""

    # 2. Outcomes & Mappings
    # COs by number: CO1, CO2 … CO10 (M2.3b)
    cos = sorted(policy.course_outcomes, key=lambda c: outcome_sort_key(c.code))
    # POs / PSOs by number: PO1, PO2 … PO10 (NEW-17)
    pos = sorted(policy.program_outcomes, key=lambda p: outcome_sort_key(p.code))
    psos = sorted(policy.program_specific_outcomes, key=lambda p: outcome_sort_key(p.code))

    co_po_mappings: dict[str, dict[str, Any]] = {}
    for m in policy.co_po_mappings:
        co = m.course_outcome
        if not co:
            continue
        target = m.program_outcome or m.program_specific_outcome
        if not target:
            continue
        co_po_mappings.setdefault(co.code, {})[target.code] = m.strength

    # 3. Assessment Scheme
    scheme_rows = []
    for item in policy.assessment_scheme or []:
        tool = item.get("assessment_type") or item.get("tool") or ""
        marks_str = item.get("weightage") or item.get("marks") or ""
        # Category: the group heading of the scheme table (M3.4)
        scheme_rows.append({"tool": tool, "category": item.get("group") or "", "marks": marks_str})

    scheme_weights = _scheme_marks(policy)

    # 4. Scorable questions and marks data per assessment
    assessments_data = []
    for asm in counted:
        is_marks_only = workflow.is_marks_only(asm)
        weight_val = scheme_weights.get(str(asm.id))
        if weight_val is None:
            weight_val = asm.total_marks or Decimal(20)

        asm_questions = []
        tested_co_codes = []
        if is_marks_only:
            tested_co_codes = list(
                db.scalars(
                    select(CourseOutcome.code)
                    .join(AssessmentCourseOutcome, AssessmentCourseOutcome.co_id == CourseOutcome.id)
                    .where(AssessmentCourseOutcome.assessment_id == asm.id)
                )
            ) or [co.code for co in cos]
        # The questions the engine scored, in number order: the leaves, or a
        # marks-only card's "Marks" row with its real max marks (NEW-16b: the
        # scheme weight is not the max)
        leaves = scored_questions(db, asm)
        units = attempt_units(db, asm, leaves)
        for leaf in leaves:
            q_cos = sorted(
                {m.course_outcome.code for m in leaf.co_mappings if m.course_outcome is not None},
                key=outcome_sort_key,
            )
            asm_questions.append({
                "id": leaf.id,
                "label": leaf.question_no,
                "text": (asm.name if is_marks_only else None) or leaf.question_text or leaf.question_no,
                "max_marks": Decimal(leaf.max_marks),
                "co_codes": q_cos or (tested_co_codes if is_marks_only else []),
                # The attempt rule works per top-level question (M2.3c)
                "unit": units[leaf.id][0], "compulsory": not units[leaf.id][1],
            })

        # The marks the calculation used (its upload), as the engine counted them
        marks_rows = db.execute(
            select(
                Student.id,
                Student.sap_id,
                Student.student_identifier,
                Student.name,
                Question.question_no,
                StudentMark.marks,
                StudentMark.absent,
            )
            .join(StudentMark, StudentMark.student_id == Student.id)
            .outerjoin(Question, Question.id == StudentMark.question_id)
            .where(StudentMark.marks_upload_id == calculations[asm.id].marks_upload_id)
            .order_by(Student.sap_id, Student.id)
        ).all()

        students_map: dict[UUID, dict] = {}
        for s_id, sap, ident, s_name, q_no, mark_val, is_absent in marks_rows:
            if s_id not in students_map:
                students_map[s_id] = {
                    "id": s_id,
                    "sap_id": sap or ident or "",
                    "name": s_name or "",
                    "marks": {},
                }
            label = q_no or "Marks"
            if is_absent:
                val = "AB"
            elif mark_val is not None:
                val = float(mark_val)
            else:
                val = ""
            students_map[s_id]["marks"][label] = val

        # Several sets (M2.5b): each set's CO tags per question and each student's set
        labels = set_labels(asm.qp_sets) if not is_marks_only else []
        tags_by_set = set_tags(asm, leaves) if labels else None
        if tags_by_set:
            chosen = student_set_labels(db, calculations[asm.id].marks_upload_id)
            primary = primary_set_label(asm)
            for s_id, entry in students_map.items():
                entry["set_label"] = chosen.get(s_id, primary)

        students_list = list(students_map.values())
        students_list.sort(key=lambda s: (int(s["sap_id"]) if s["sap_id"].isdigit() else 999999, s["sap_id"]))

        assessments_data.append({
            "id": asm.id,
            "name": asm.name,
            "type": asm.type or "Assessment",
            "weight": weight_val,
            "is_marks_only": is_marks_only,
            "questions": asm_questions,
            "tested_co_codes": tested_co_codes,
            "students": students_list,
            "sets": labels if tags_by_set else [],
            "set_tags": {
                label: [sorted(tags.get(leaf.id) or [], key=outcome_sort_key) for leaf in leaves]
                for label, tags in (tags_by_set or {}).items()
            },
        })

    # 5. Union of distinct students across class marks uploads
    class_students = list(
        db.scalars(
            select(Student)
            .distinct()
            .join(StudentMark, StudentMark.student_id == Student.id)
            .where(StudentMark.class_id == class_id)
        )
    )
    all_students = [
        {"id": s.id, "sap_id": s.sap_id or s.student_identifier or "", "name": s.name or ""}
        for s in class_students
    ]
    all_students.sort(key=lambda s: (int(s["sap_id"]) if s["sap_id"].isdigit() else 999999, s["sap_id"]))

    # Generate workbook bytes
    workbook_bytes = generate_class_attainment_workbook(
        program_name=program_name,
        course_name=course_name,
        semester=semester,
        academic_year=academic_year,
        instructor=instructor,
        course_outcomes=[{"id": co.id, "code": co.code, "description": co.description or ""} for co in cos],
        program_outcomes=[{"id": po.id, "code": po.code, "description": po.description or ""} for po in pos],
        program_specific_outcomes=[{"id": pso.id, "code": pso.code, "description": pso.description or ""} for pso in psos],
        co_po_mappings=co_po_mappings,
        assessment_scheme=scheme_rows,
        assessments_data=assessments_data,
        all_students=all_students,
    )

    return klass, workbook_bytes


def _save_class_report(db: Session, user: User, klass: Class, class_id: UUID, workbook_bytes: bytes) -> tuple[Document, bytes]:
    # 6. Save to disk (latest replaces previous)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    file_path = _class_report_path(class_id)
    try:
        with open(file_path, "wb") as f:
            f.write(workbook_bytes)
    except OSError as exc:
        raise ReportGenerationError(f"Could not write class report to disk: {exc}") from exc

    # 7. Update or create Document
    doc = db.scalar(
        select(Document).where(Document.class_id == class_id, Document.document_type == "CLASS_REPORT")
    )
    file_name = _class_report_filename(class_id)
    if doc is None:
        doc = Document(
            class_id=class_id,
            document_type="CLASS_REPORT",
            file_name=file_name,
            storage_path=file_path,
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            file_size=len(workbook_bytes),
        )
        db.add(doc)
    else:
        doc.file_name = file_name
        doc.storage_path = file_path
        doc.file_size = len(workbook_bytes)
        doc.mime_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        doc.uploaded_at = func.now()

    db.flush()

    audit.record(
        db,
        user,
        "report.class_generate",
        klass,
        after={"document_id": doc.id, "class_id": class_id, "file_size": len(workbook_bytes)},
        summary=f"Generated the class attainment report for {klass.class_name}",
    )

    return doc, workbook_bytes
