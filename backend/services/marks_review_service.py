"""Verifying an assessment's marks (T2.4, DEC-70) — the third sign-off,
after the course policy and the question paper.

  * `validate_marks` — the checks shown in the review modal: errors block
    verifying (no marks, no students, import errors), warnings do not.
  * `approve_marks` — owner or admin; runs the checks first (409 with the
    list in error.details.errors). Verified marks are locked: replace and
    delete answer 409 until an admin unlocks them.
  * `unlock_marks` — admin only (anyone else 404): back to DRAFT, and the
    calculations and reports built on the marks are deleted (DEC-71).
  * `marks_grid` — the read-only students × questions table.

Every service here flushes only; the route commits.
"""

from collections import defaultdict
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, MarksUpload, Question, Student, StudentMark, User
from models.course_policy import REVIEW_APPROVED, REVIEW_DRAFT
from services import access, audit, review_validation, workflow
from services.assessment_service import get_assessment
from services.errors import ConflictError, NotFoundError

MARKS_LOCKED_MESSAGE = "These marks are verified and locked. Only an admin can unlock them."


def require_marks_unlocked(assessment: Assessment) -> None:
    if assessment.marks_review_status == REVIEW_APPROVED:
        raise ConflictError(MARKS_LOCKED_MESSAGE)


def reset_marks_review(assessment: Assessment) -> None:
    """A new, replaced or deleted marks upload has not been verified by anyone."""
    assessment.marks_review_status = REVIEW_DRAFT
    assessment.marks_reviewed_by = None
    assessment.marks_reviewed_at = None


def latest_upload(db: Session, assessment_id: UUID):
    return db.scalar(
        select(MarksUpload).where(MarksUpload.assessment_id == assessment_id)
        .order_by(MarksUpload.uploaded_at.desc()).limit(1)
    )


def _sheet_validations(upload: MarksUpload) -> list[tuple[str, dict]]:
    return [(name, v or {}) for name, v in (upload.validation_result or {}).items() if isinstance(v, dict) or v is None]


def _check(db: Session, assessment: Assessment) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []
    ref = review_validation._ref("assessment", assessment.id, assessment.name)
    upload = latest_upload(db, assessment.id)
    if upload is None:
        errors.append(review_validation._item("NO_MARKS", "Upload the marks sheet first.", ref))
        return {"errors": errors, "warnings": warnings}

    student_ids = set(db.scalars(select(StudentMark.student_id).where(StudentMark.marks_upload_id == upload.id)))
    if not student_ids:
        errors.append(review_validation._item("NO_STUDENTS", "The marks sheet has no student with marks.", ref))
    for name, sheet in _sheet_validations(upload):
        for message in sheet.get("errors") or []:
            errors.append(review_validation._item("IMPORT_ERROR", f"{name}: {message}", ref))
        for message in sheet.get("warnings") or []:
            warnings.append(review_validation._item("IMPORT_WARNING", f"{name}: {message}", ref))

    # Scorable questions (leaves) with no marks column, unless a parent column covers them
    if not workflow.is_marks_only(assessment):
        questions = list(db.scalars(select(Question).where(Question.assessment_id == assessment.id)))
        with_marks = set(db.scalars(
            select(StudentMark.question_id).where(StudentMark.marks_upload_id == upload.id).distinct()
        ))
        by_id = {q.id: q for q in questions}
        parents = {q.parent_question_id for q in questions if q.parent_question_id}
        for q in sorted(questions, key=lambda x: (x.display_order is None, x.display_order or 0)):
            if q.id in parents or q.id in with_marks:
                continue
            ancestor, covered = q.parent_question_id, False
            while ancestor is not None and not covered:
                covered = ancestor in with_marks
                ancestor = by_id[ancestor].parent_question_id if ancestor in by_id else None
            if not covered:
                warnings.append(review_validation._item(
                    "QUESTION_WITHOUT_MARKS", f"{q.question_no} has no column in the marks sheet.",
                    review_validation._ref("question", q.id, q.question_no),
                ))
    return {"errors": errors, "warnings": warnings}


def validate_marks(db: Session, user: User, assessment_id: UUID) -> dict:
    assessment = get_assessment(db, user, assessment_id)
    return _check(db, assessment)


def approve_marks(db: Session, user: User, assessment_id: UUID) -> Assessment:
    assessment = get_assessment(db, user, assessment_id)
    require_marks_unlocked(assessment)
    errors = _check(db, assessment)["errors"]
    if errors:
        raise ConflictError(
            review_validation.blocking_message(errors, "marks"), details={"errors": errors}
        )
    was = assessment.marks_review_status
    assessment.marks_review_status = REVIEW_APPROVED
    assessment.marks_reviewed_by = user.id
    assessment.marks_reviewed_at = datetime.now(timezone.utc)
    db.flush()
    audit.record(
        db, user, "marks.verify", assessment,
        before={"marks_review_status": was}, after={"marks_review_status": REVIEW_APPROVED},
        summary=f"Marked the marks of {assessment.name} as verified",
    )
    return assessment


def _admin_assessment(db: Session, user: User, assessment_id: UUID) -> Assessment:
    assessment = get_assessment(db, user, assessment_id)
    if not access.is_admin(user):
        raise NotFoundError(f"Assessment {assessment_id} not found.")
    return assessment


def unlock_impact(db: Session, user: User, assessment_id: UUID) -> dict[str, int]:
    """Admin only: what unlocking the marks would delete."""
    assessment = _admin_assessment(db, user, assessment_id)
    return workflow.results_impact(db, [assessment.id])


def unlock_marks(db: Session, user: User, assessment_id: UUID) -> Assessment:
    """Admin only: back to DRAFT; the calculations and reports built on
    these marks are deleted (DEC-71). Draft marks are returned unchanged."""
    assessment = _admin_assessment(db, user, assessment_id)
    if assessment.marks_review_status != REVIEW_APPROVED:
        return assessment
    before = {
        "marks_review_status": REVIEW_APPROVED, "marks_reviewed_by": assessment.marks_reviewed_by,
        "marks_reviewed_at": assessment.marks_reviewed_at,
    }
    deleted = workflow.delete_results(db, [assessment.id])
    reset_marks_review(assessment)
    db.flush()
    taken = audit.counts_text(deleted, {"calculations": "calculations", "reports": "reports"})
    audit.record(
        db, user, "marks.unlock", assessment,
        before={**before, "deleted": deleted}, after={"marks_review_status": REVIEW_DRAFT},
        summary=f"Unlocked the marks of {assessment.name} (not verified)" + (f" — deleted {taken}" if taken else ""),
    )
    return assessment


def marks_grid(db: Session, user: User, assessment_id: UUID) -> dict:
    """The latest upload as students × questions (read-only), with a summary."""
    assessment = get_assessment(db, user, assessment_id)
    upload = latest_upload(db, assessment.id)
    empty = {"marks_upload_id": None, "questions": [], "students": [], "final_rule": None,
             "summary": {"students": 0, "questions": 0, "skipped_rows": 0, "warnings": 0}}
    if upload is None:
        return empty
    rows = db.execute(
        select(StudentMark.student_id, StudentMark.question_id, StudentMark.marks, StudentMark.absent)
        .where(StudentMark.marks_upload_id == upload.id)
    ).all()
    question_ids = {r.question_id for r in rows}
    student_ids = {r.student_id for r in rows}
    questions = sorted(
        db.scalars(select(Question).where(Question.id.in_(question_ids))) if question_ids else [],
        key=lambda q: (q.display_order is None, q.display_order or 0, q.question_no),
    )
    students = sorted(
        db.scalars(select(Student).where(Student.id.in_(student_ids))) if student_ids else [],
        key=lambda s: s.student_identifier,
    )
    cell: dict[UUID, dict[UUID, object]] = defaultdict(dict)
    numbers: dict[UUID, dict[UUID, object]] = defaultdict(dict)
    for r in rows:
        value = float(r.marks) if r.marks is not None else None
        cell[r.student_id][r.question_id] = "AB" if r.absent else value
        numbers[r.student_id][r.question_id] = value
    # The app's Final (compulsory + best k per optional group) for template uploads
    finals: dict[UUID, float] = {}
    rule = None
    if upload.template_version:
        from services.marks_template_service import final_rule, final_scores

        finals = final_scores(db, assessment, numbers)
        rule = final_rule(db, assessment, [q.id for q in questions])
    sheets = _sheet_validations(upload)
    return {
        "marks_upload_id": upload.id,
        "questions": [{"id": q.id, "question_no": q.question_no, "max_marks": float(q.max_marks)} for q in questions],
        "students": [
            {"id": s.id, "identifier": s.sap_id or s.student_identifier, "name": s.name,
             "roll_no": s.roll_no, "marks": [cell[s.id].get(q.id) for q in questions],
             "final": finals.get(s.id)}
            for s in students
        ],
        "final_rule": rule,
        "summary": {
            "students": len(students),
            "questions": len(questions),
            "skipped_rows": sum(int(v.get("skipped_row_count") or 0) for _, v in sheets),
            "warnings": sum(len(v.get("warnings") or []) for _, v in sheets),
        },
    }
