"""Course Policy persistence — integrates the existing CP extraction
pipeline (modules/cp/cp_service.process_cp) with the database.

Pipeline (unchanged): PDF bytes -> extract_cp -> parse_cp_ai -> validate_cp
This module only adds the next step: persist the resulting structured
data as normalized rows so it can be fetched later without re-running
extraction.

academic_year vs academic_year_from_document: `course_policies.academic_year`
is set to the OWNING CLASS's academic_year (the database enforces this
must match via a composite foreign key — see models/course_policy.py).
Whatever the AI extraction itself read off the PDF's cover page is kept
separately, unconstrained, in `academic_year_from_document` — it is
extracted-document metadata and may legitimately disagree (misprint, OCR
error) with the authoritative Class year.
"""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from models import (
    Assessment,
    AttainmentCalculation,
    COAttainment,
    COPOMapping,
    CourseOutcome,
    CoursePolicy,
    Document,
    MarksUpload,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    QuestionAttainment,
    QuestionCOMapping,
    Report,
    Student,
    StudentMark,
    User,
)
from models.course_policy import REVIEW_APPROVED, REVIEW_DRAFT
from modules.cp.cp_service import process_cp
from services import access, assessment_service, llm_health, provenance
from services.class_service import get_class
from services.errors import NotFoundError
from services.file_utils import guess_mime_type, normalize_strength, sha256_hex

_DEFAULT_REPORTS_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
REPORTS_DIR = Path(os.environ.get("REPORTS_DIR", str(_DEFAULT_REPORTS_DIR))).resolve()


def _report_path(report_id: UUID) -> Path:
    return REPORTS_DIR / f"{report_id}.xlsx"


def get_replace_impact(db: Session, user: User, class_id: UUID) -> dict[str, int]:
    """Returns counts of all dependent entities under a Class that would be wiped
    if its Course Policy is replaced."""
    get_class(db, user, class_id)

    assessments = db.scalar(
        select(func.count(Assessment.id)).where(Assessment.class_id == class_id)
    ) or 0

    questions = db.scalar(
        select(func.count(Question.id)).where(Question.class_id == class_id)
    ) or 0

    marks_uploads = db.scalar(
        select(func.count(MarksUpload.id)).where(MarksUpload.class_id == class_id)
    ) or 0

    student_marks = db.scalar(
        select(func.count(StudentMark.id)).where(StudentMark.class_id == class_id)
    ) or 0

    students = db.scalar(
        select(func.count(Student.id)).where(Student.class_id == class_id)
    ) or 0

    calculations = db.scalar(
        select(func.count(AttainmentCalculation.id))
        .join(Assessment, AttainmentCalculation.assessment_id == Assessment.id)
        .where(Assessment.class_id == class_id)
    ) or 0

    reports = db.scalar(
        select(func.count(Report.id))
        .join(Assessment, Report.assessment_id == Assessment.id)
        .where(Assessment.class_id == class_id)
    ) or 0

    return {
        "assessments": assessments,
        "questions": questions,
        "marks_uploads": marks_uploads,
        "student_marks": student_marks,
        "students": students,
        "calculations": calculations,
        "reports": reports,
    }


def _wipe_class_dependent_data(db: Session, class_id: UUID) -> None:
    """Wipes all reports, calculations, marks, students, questions, assessments,
    and existing course policy data for a class in a single transaction."""
    # 1. Reports and physical report files
    reports = list(
        db.scalars(
            select(Report)
            .join(Assessment, Report.assessment_id == Assessment.id)
            .where(Assessment.class_id == class_id)
        )
    )
    for rep in reports:
        # Delete generated report file from REPORTS_DIR if it exists
        try:
            p = Path(_report_path(rep.id))
            if p.exists():
                p.unlink()
        except Exception:
            pass
        db.delete(rep)
    db.flush()

    # 2. Attainment calculations and child attainments
    calculations = list(
        db.scalars(
            select(AttainmentCalculation)
            .join(Assessment, AttainmentCalculation.assessment_id == Assessment.id)
            .where(Assessment.class_id == class_id)
        )
    )
    for calc in calculations:
        db.delete(calc)
    db.flush()

    # 3. Marks uploads and student marks
    marks_uploads = list(
        db.scalars(
            select(MarksUpload).where(MarksUpload.class_id == class_id)
        )
    )
    for mu in marks_uploads:
        db.delete(mu)
    db.flush()

    # Any remaining student marks
    for sm in list(db.scalars(select(StudentMark).where(StudentMark.class_id == class_id))):
        db.delete(sm)
    db.flush()

    # 4. Students
    for s in list(db.scalars(select(Student).where(Student.class_id == class_id))):
        db.delete(s)
    db.flush()

    # 5. Question CO mappings & Questions
    for q in list(db.scalars(select(Question).where(Question.class_id == class_id))):
        db.delete(q)
    db.flush()

    # 6. Assessments
    for a in list(db.scalars(select(Assessment).where(Assessment.class_id == class_id))):
        db.delete(a)
    db.flush()

    # 7. Old Course Policies and their documents
    old_policies = list(
        db.scalars(select(CoursePolicy).where(CoursePolicy.class_id == class_id))
    )
    doc_ids = [p.document_id for p in old_policies if p.document_id]
    for p in old_policies:
        db.delete(p)
    db.flush()

    for doc_id in doc_ids:
        doc = db.scalar(select(Document).where(Document.id == doc_id))
        if doc:
            db.delete(doc)
    db.flush()


def process_and_persist_course_policy(
    db: Session, user: User, *, class_id: UUID, content: bytes, filename: str
) -> tuple[CoursePolicy, dict]:
    """Runs the CP pipeline first. If successful, wipes any existing CP and dependent
    data under `class_id` in ONE transaction, then saves the new CP and creates
    one assessment per component of its assessment scheme (T0.12).

    The created assessments and any "no scheme" warning are exposed on the
    returned policy as `auto_assessments` / `assessment_warning`.
    """
    klass = get_class(db, user, class_id)

    # 0. Ollama down or model missing -> 503 before anything is extracted or changed
    llm_health.require_llm()

    # 1. Run full extraction FIRST. If it fails, raises exception before any DB changes.
    result = process_cp(content, filename)
    cp_parsed = result.get("parsed_data") or {}
    validation = result.get("validation") or {}
    # Which step produced what, recorded on each saved row (T1.2)
    methods = provenance.cp_methods(content, filename)

    # 2. On extraction success: wipe all previous class data if any exists
    _wipe_class_dependent_data(db, class_id)

    document = Document(
        class_id=class_id,
        document_type="COURSE_POLICY",
        file_name=filename,
        mime_type=guess_mime_type(filename),
        file_size=len(content),
        sha256_hash=sha256_hex(content),
    )
    db.add(document)
    db.flush()

    metadata = cp_parsed.get("metadata") or {}
    policy = CoursePolicy(
        class_id=class_id,
        document_id=document.id,
        academic_year=klass.academic_year,
        course_name=metadata.get("course_name"),
        course_code=metadata.get("course_code"),
        abbreviation=metadata.get("course_abbreviation"),
        department=metadata.get("department"),
        program=metadata.get("program"),
        semester=metadata.get("semester"),
        credits=metadata.get("credits") or None,
        regulation=metadata.get("regulation"),
        academic_year_from_document=metadata.get("academic_year"),
        raw_extraction=cp_parsed,
        assessment_scheme=cp_parsed.get("assessment_scheme") or [],
        status="VALID" if validation.get("valid") else "NEEDS_REVIEW",
        review_status=REVIEW_DRAFT,
    )
    db.add(policy)
    db.flush()

    co_by_code: dict[str, CourseOutcome] = {}
    for i, co in enumerate(cp_parsed.get("course_outcomes") or []):
        code = co.get("id")
        if not code:
            continue
        row = CourseOutcome(
            course_policy_id=policy.id, class_id=class_id,
            code=code, description=co.get("description") or "", display_order=i,
            provenance=provenance.for_outcome(co),
        )
        db.add(row)
        co_by_code[code] = row

    po_by_code: dict[str, ProgramOutcome] = {}
    for i, po in enumerate(cp_parsed.get("program_outcomes") or []):
        code = po.get("id")
        if not code:
            continue
        row = ProgramOutcome(
            course_policy_id=policy.id,
            code=code, description=po.get("description") or "", display_order=i,
            provenance=provenance.for_outcome(po, from_regex=methods["po_regex"]),
        )
        db.add(row)
        po_by_code[code] = row

    pso_by_code: dict[str, ProgramSpecificOutcome] = {}
    for i, pso in enumerate(cp_parsed.get("program_specific_outcomes") or []):
        code = pso.get("id")
        if not code:
            continue
        row = ProgramSpecificOutcome(
            course_policy_id=policy.id,
            code=code, description=pso.get("description") or "", display_order=i,
            provenance=provenance.for_outcome(pso, from_regex=methods["pso_regex"]),
        )
        db.add(row)
        pso_by_code[code] = row

    db.flush()

    unmapped_targets: list[str] = []
    invalid_strengths: list[str] = []
    co_po_mapping = cp_parsed.get("co_po_mapping") or {}
    for co_code, targets in co_po_mapping.items():
        co_row = co_by_code.get(co_code)
        if co_row is None or not isinstance(targets, dict):
            continue
        for target_code, raw_strength in targets.items():
            strength = normalize_strength(raw_strength)
            if strength is None:
                invalid_strengths.append(f"{co_code} -> {target_code} ({raw_strength!r})")
                continue
            po_row = po_by_code.get(target_code)
            pso_row = pso_by_code.get(target_code)
            cell_provenance = provenance.for_mapping_cell(
                methods, co_code, target_code, raw_strength
            )
            if po_row is not None:
                db.add(COPOMapping(
                    course_policy_id=policy.id, co_id=co_row.id,
                    po_id=po_row.id, pso_id=None, strength=strength,
                    provenance=cell_provenance,
                ))
            elif pso_row is not None:
                db.add(COPOMapping(
                    course_policy_id=policy.id, co_id=co_row.id,
                    po_id=None, pso_id=pso_row.id, strength=strength,
                    provenance=cell_provenance,
                ))
            else:
                unmapped_targets.append(f"{co_code} -> {target_code}")

    klass.setup_status = "active"
    db.flush()

    if unmapped_targets:
        validation = {**validation, "unmapped_co_po_targets": unmapped_targets}
    if invalid_strengths:
        validation = {**validation, "invalid_co_po_strengths": invalid_strengths}

    db.refresh(policy)

    # Same transaction as the CP save: a failure here rolls the CP back too.
    auto = assessment_service.create_assessments_from_course_policy(db, user, class_id, policy)
    policy.auto_assessments = auto["created"]
    policy.assessment_warning = auto["warning"]

    policy.version = 1
    policy.is_active = True
    return policy, validation


def get_course_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    policy = db.scalar(
        select(CoursePolicy)
        .where(CoursePolicy.id == course_policy_id)
        .options(
            selectinload(CoursePolicy.course_outcomes),
            selectinload(CoursePolicy.program_outcomes),
            selectinload(CoursePolicy.program_specific_outcomes),
            selectinload(CoursePolicy.co_po_mappings),
        )
    )
    if policy is None or not access.can_access_class(db, user, policy.class_id):
        raise NotFoundError(f"Course Policy {course_policy_id} not found.")
    policy.version = 1
    policy.is_active = True
    return policy


def approve_course_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    """Marks a Course Policy as verified by `user` (its owner or an admin).
    Flushes only — the caller owns the transaction."""
    policy = get_course_policy(db, user, course_policy_id)
    policy.review_status = REVIEW_APPROVED
    policy.reviewed_by = user.id
    policy.reviewed_at = datetime.now(timezone.utc)
    db.flush()
    return policy


def reopen_course_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    """Puts a Course Policy back to DRAFT and clears who verified it."""
    policy = get_course_policy(db, user, course_policy_id)
    policy.review_status = REVIEW_DRAFT
    policy.reviewed_by = None
    policy.reviewed_at = None
    db.flush()
    return policy


def list_course_policies_for_class(db: Session, user: User, class_id: UUID) -> list[CoursePolicy]:
    get_class(db, user, class_id)
    policies = list(
        db.scalars(
            select(CoursePolicy)
            .where(CoursePolicy.class_id == class_id)
            .order_by(CoursePolicy.created_at.desc())
        )
    )
    for p in policies:
        p.version = 1
        p.is_active = True
    return policies


def get_latest_course_policy_for_class(
    db: Session, user: User, class_id: UUID
) -> Optional[CoursePolicy]:
    """The Course Policy for a Class, or None."""
    get_class(db, user, class_id)
    policy = db.scalar(
        select(CoursePolicy)
        .where(CoursePolicy.class_id == class_id)
        .order_by(CoursePolicy.created_at.desc())
        .limit(1)
        .options(selectinload(CoursePolicy.course_outcomes))
    )
    if policy is not None:
        policy.version = 1
        policy.is_active = True
    return policy

