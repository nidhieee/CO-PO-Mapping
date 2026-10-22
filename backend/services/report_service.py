"""Report persistence — calls the existing report generator
(modules/report/report_generator.generate_report) against a persisted
AttainmentCalculation and attributes the result to that specific
calculation/assessment.

Reports are saved to REPORTS_DIR (defaults to <backend>/output/reports,
absolute path). When a report for a calculation already exists, it is
reused unless regenerate=True is requested.
"""

import os
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional, Union
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, CoursePolicy, Document, Report, Student, StudentMark, User
from modules.report.report_generator import ReportContext, ReportOutcome, generate_report
from services import access, audit
from services.attainment_calc_service import get_attainment_calculation
from services.course_policy_service import get_course_policy, get_latest_course_policy_for_class
from services.errors import NotFoundError, OwnershipMismatchError, ReportGenerationError
from modules.qp.qp_sets import sets_note
from services.question_numbers import outcome_sort_key, question_order_key

_DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
OUTPUT_DIR = Path(os.environ.get("REPORTS_DIR", str(_DEFAULT_OUTPUT_DIR))).resolve()


def _report_path(report_id: UUID) -> str:
    return str(OUTPUT_DIR / f"{report_id}.xlsx")


def build_report_context_from_db(
    db: Session, *, course_policy: CoursePolicy
) -> ReportContext:
    """Builds a ReportContext dataclass from normalized DB rows (CoursePolicy,
    Course, Class, outcomes and mappings) fixing B-08 field mismatches."""
    klass = course_policy.class_
    course = klass.course if klass else None

    # Program name resolution: what the course policy itself says, else the
    # course's department (courses no longer carry a program — T0.15)
    program_name = (
        course_policy.program
        or (course_policy.raw_extraction.get("metadata", {}).get("program_name", "")
            if course_policy.raw_extraction else "")
        or (course.department if course else "")
        or ""
    )
    course_name = (
        course_policy.course_name
        or (course.name if course else "")
        or ""
    )
    course_code = (
        course_policy.course_code
        or (course.code if course else "")
        or ""
    )
    semester = course_policy.semester or (klass.semester if klass else "") or ""
    academic_year = course_policy.academic_year or (klass.academic_year if klass else "") or ""

    cos = [
        ReportOutcome(code=co.code, description=co.description or "")
        for co in course_policy.course_outcomes
    ]
    # POs / PSOs by number: PO1, PO2 … PO10 (NEW-17)
    pos = [
        ReportOutcome(code=po.code, description=po.description or "")
        for po in sorted(course_policy.program_outcomes, key=lambda o: outcome_sort_key(o.code))
    ]
    psos = [
        ReportOutcome(code=pso.code, description=pso.description or "")
        for pso in sorted(course_policy.program_specific_outcomes, key=lambda o: outcome_sort_key(o.code))
    ]

    co_po_map: dict[str, dict[str, Any]] = {}
    for mapping in course_policy.co_po_mappings:
        co = mapping.course_outcome
        if not co:
            continue
        co_code = co.code
        if co_code not in co_po_map:
            co_po_map[co_code] = {}
        if mapping.program_outcome:
            co_po_map[co_code][mapping.program_outcome.code] = mapping.strength
        elif mapping.program_specific_outcome:
            co_po_map[co_code][mapping.program_specific_outcome.code] = mapping.strength

    # Metadata hours from raw_extraction if available
    raw_meta = (course_policy.raw_extraction or {}).get("metadata", {})
    return ReportContext(
        program_name=program_name,
        course_name=course_name,
        course_code=course_code,
        semester=semester,
        academic_year=academic_year,
        instructor=raw_meta.get("instructor", ""),
        theory_hours_per_week=raw_meta.get("theory_hours_per_week", ""),
        lab_hours_per_week=raw_meta.get("lab_hours_per_week", ""),
        tutorial_hours_per_week=raw_meta.get("tutorial_hours_per_week", ""),
        course_outcomes=cos,
        program_outcomes=pos,
        program_specific_outcomes=psos,
        student_outcomes=[],
        co_po_mapping=co_po_map,
        co_so_mapping={},
        assessment_scheme=course_policy.assessment_scheme or [],
    )


def _with_sets(context, assessment):
    """The report's Course Details lists the paper's sets (M2.5)."""
    note = sets_note(getattr(assessment, "qp_sets", None))
    if note and context is not None and hasattr(context, "question_paper_sets"):
        context.question_paper_sets = note
    return context


def _report_marks(db: Session, calculation) -> dict:
    """What the report's live formulas work from (NEW-16): the scored
    questions in question-number order with their COs and top-level question, and every student of the
    calculation's marks upload with a number, "AB" or blank per question —
    the same rows the engine counted."""
    from modules.qp.qp_sets import set_labels
    from services.attainment_calc_service import attempt_units, primary_set_label, scored_questions, set_tags
    from services.attainment_calc_service import student_set_labels

    questions = scored_questions(db, calculation.assessment)
    units = attempt_units(db, calculation.assessment, questions)
    rows = db.execute(
        select(StudentMark.student_id, StudentMark.question_id, StudentMark.marks, StudentMark.absent)
        .where(StudentMark.marks_upload_id == calculation.marks_upload_id)
    ).all()
    cells: dict = {}
    for student_id, question_id, mark, absent in rows:
        cells.setdefault(student_id, {})[question_id] = "AB" if absent else (Decimal(mark) if mark is not None else None)
    students = list(db.scalars(select(Student).where(Student.id.in_(list(cells))))) if cells else []
    students.sort(key=lambda s: (
        not (s.sap_id or "").isdigit(), int(s.sap_id) if (s.sap_id or "").isdigit() else 0,
        s.sap_id or s.student_identifier or "",
    ))

    question_rows = []
    for q in questions:
        codes = sorted(
            {m.course_outcome.code for m in q.co_mappings if m.course_outcome is not None}, key=outcome_sort_key,
        )
        question_rows.append({
            "label": q.question_no, "max_marks": Decimal(q.max_marks or 0), "co_codes": codes,
            # The attempt rule works per top-level question (M2.3c)
            "unit": units[q.id][0], "compulsory": not units[q.id][1],
        })
    co_codes = sorted({c for q in question_rows for c in q["co_codes"]}, key=outcome_sort_key)
    # Several sets (M2.5b): each set's CO tags per question and each student's set
    sets = set_labels(calculation.assessment.qp_sets)
    tags_by_set = set_tags(calculation.assessment, questions) if sets else None
    student_sets: dict = {}
    if tags_by_set:
        student_sets = student_set_labels(db, calculation.marks_upload_id)
        co_codes = sorted({c for tags in tags_by_set.values() for codes in tags.values() for c in codes} | set(co_codes),
                          key=outcome_sort_key)
    primary = primary_set_label(calculation.assessment)
    return {
        "assessment_name": calculation.assessment.name,
        "questions": question_rows,
        "co_codes": co_codes,
        "sets": sets if tags_by_set else [],
        "set_tags": {
            label: [sorted(tags.get(q.id) or [], key=outcome_sort_key) for q in questions]
            for label, tags in (tags_by_set or {}).items()
        },
        "students": [
            {
                "sap_id": s.sap_id or s.student_identifier or "", "roll_no": s.roll_no or "", "name": s.name or "",
                "marks": [cells[s.id].get(q.id) for q in questions],
                **({"set_label": student_sets.get(s.id, primary)} if tags_by_set else {}),
            }
            for s in students
        ],
    }


def get_existing_report_for_calculation(
    db: Session, user: User, calculation_id: UUID
) -> Optional[Report]:
    """Finds an existing generated report for this calculation if available on disk."""
    get_attainment_calculation(db, user, calculation_id)
    stmt = (
        select(Report)
        .where(Report.calculation_id == calculation_id)
        .order_by(Report.generated_at.desc())
    )
    reports = db.scalars(stmt).all()
    for report in reports:
        path = _report_path(report.id)
        if os.path.exists(path):
            return report
    return None


def build_report_bytes(
    db: Session,
    user: User,
    calculation,
    *,
    course_policy_id: UUID | None = None,
    context: Optional[Union[ReportContext, dict]] = None,
) -> bytes:
    """The per-assessment report's bytes, in memory: nothing is saved (used
    by generate_and_persist_report and scripts/verify_attainment.py, M2.6)."""
    # 2. Validate course_policy_id ownership against the calculation's class
    assessment_class_id = calculation.assessment.class_id
    if course_policy_id is not None:
        policy = get_course_policy(db, user, course_policy_id)
        if policy.class_id != assessment_class_id:
            raise OwnershipMismatchError(
                f"Course Policy {course_policy_id} belongs to class {policy.class_id}, "
                f"not calculation's class {assessment_class_id}."
            )
        if context is None:
            context = build_report_context_from_db(db, course_policy=policy)
    elif context is None:
        # Check if class has a latest course policy
        latest_policy = get_latest_course_policy_for_class(db, user, assessment_class_id)
        if latest_policy:
            context = build_report_context_from_db(db, course_policy=latest_policy)

    co_attainment = [
        {"co": qa.course_outcome.code if qa.course_outcome else str(qa.co_id), "attainment_pct": float(qa.attainment_percentage)}
        for qa in calculation.co_attainments
    ]
    question_attainment = [
        {
            "question_no": qa.question.question_no if qa.question else str(qa.question_id),
            "co_ids": [qa.course_outcome.code] if qa.course_outcome else [],
            "max_marks": float(qa.max_marks),
            "threshold_marks": float(qa.threshold_marks),
            "students_above_threshold": qa.students_above_threshold,
            "total_students": qa.valid_student_count,
            # Nobody attempted it: no % (T4.1)
            "attainment_pct": float(qa.attainment_percentage) if qa.attainment_percentage is not None else "",
        }
        # Question-number order (NEW-19): the relationship itself has no order
        for qa in sorted(
            calculation.question_attainments,
            key=lambda qa: (qa.question is None, question_order_key(qa.question) if qa.question is not None else ()),
        )
    ]

    return generate_report(
        cp_parsed=_with_sets(context, calculation.assessment),
        co_attainment=co_attainment, question_attainment=question_attainment,
        marks=_report_marks(db, calculation),
    )



def generate_and_persist_report(
    db: Session,
    user: User,
    *,
    calculation_id: UUID,
    course_policy_id: UUID | None = None,
    regenerate: bool = False,
    context: Optional[Union[ReportContext, dict]] = None,
) -> tuple[Report, bytes]:
    """Generates the report for one AttainmentCalculation and persists its
    metadata. Reuses an existing report if regenerate is False and a valid
    report file exists on disk."""
    calculation = get_attainment_calculation(db, user, calculation_id)

    # 1. Check reuse
    if not regenerate:
        existing = get_existing_report_for_calculation(db, user, calculation_id)
        if existing:
            path = _report_path(existing.id)
            try:
                with open(path, "rb") as f:
                    return existing, f.read()
            except OSError:
                pass  # Fall through to regenerate

    report_bytes = build_report_bytes(db, user, calculation, course_policy_id=course_policy_id, context=context)

    report = Report(
        assessment_id=calculation.assessment_id,
        calculation_id=calculation.id,
        report_type="ATTAINMENT_SUMMARY",
        status="GENERATED",
    )
    db.add(report)
    db.flush()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = _report_path(report.id)
    try:
        with open(path, "wb") as f:
            f.write(report_bytes)
    except OSError as exc:
        raise ReportGenerationError(f"Could not write report file to disk: {exc}") from exc

    document = Document(
        class_id=calculation.assessment.class_id,
        document_type="REPORT",
        file_name=f"{report.id}.xlsx",
        storage_path=path,
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        file_size=len(report_bytes),
    )
    db.add(document)
    db.flush()
    report.document_id = document.id
    db.flush()
    db.refresh(report)

    return report, report_bytes


def get_report(db: Session, user: User, report_id: UUID) -> Report:
    report = db.get(Report, report_id)
    if report is None or not access.can_access_assessment(db, user, report.assessment_id):
        raise NotFoundError(f"Report {report_id} not found.")
    return report


def get_report_file_path(db: Session, user: User, report_id: UUID) -> str:
    report = get_report(db, user, report_id)
    path = _report_path(report.id)
    if not os.path.exists(path):
        raise NotFoundError(f"Report {report_id}'s file is not available on disk.")
    return path


def download_report(db: Session, user: User, report_id: UUID) -> str:
    """The report's file path, with the download written to the audit log.
    Flushes only — the route commits."""
    path = get_report_file_path(db, user, report_id)
    report = get_report(db, user, report_id)
    assessment = db.get(Assessment, report.assessment_id)
    audit.record(
        db, user, "report.download", assessment,
        after={"report_id": report.id, "calculation_id": report.calculation_id},
        summary=f"Downloaded the attainment report of {assessment.name}",
    )
    return path


def delete_report(db: Session, user: User, report_id: UUID, *, _audit: bool = True) -> None:
    report = get_report(db, user, report_id)
    if _audit:
        assessment = db.get(Assessment, report.assessment_id)
        audit.record(
            db, user, "report.delete", assessment,
            before={"report_id": report.id, "calculation_id": report.calculation_id},
            summary=f"Deleted the attainment report of {assessment.name}",
        )
    path = _report_path(report.id)
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass
    db.delete(report)
    db.flush()

