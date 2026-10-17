"""Workflow gates (T2.4, DEC-69): nothing is extracted, uploaded or
calculated from data a teacher has not verified.

    course policy (CP)  ->  question paper (QP)  ->  marks  ->  Generate

  * QP extraction / replace needs the class's CP verified.
  * A marks upload / replace needs the QP verified; for a marks-only
    assessment (Project, Lab, ICA …: no question paper) the CP verified.
  * Generate needs the CP, the QP (not for marks-only) and the marks
    verified; the 409 lists what is missing in `error.details.missing`.
  * The term-end exam (TEE) is not part of attainment: no marks template,
    no marks, no Generate (409, T4.1b).

And the other half of the lock (DEC-71): an admin unlock of a CP, QP or the
marks deletes the attainment calculations and reports built on it, in the
unlock's own transaction (`delete_results`), after the UI showed the counts
(`results_impact`).
"""

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Assessment, AssessmentCourseOutcome, AttainmentCalculation, CoursePolicy, Job, Report
from models.course_policy import REVIEW_APPROVED
from modules.cp.assessment_scheme import MARKS_ONLY_TYPES, is_term_end
from services.errors import ConflictError

CP_FIRST_MESSAGE = "Verify the course policy first."
QP_FIRST_MESSAGE = "Verify the question paper first."
TERM_END_MESSAGE = "The term-end exam (TEE) is not part of attainment in AttainX, so it has no card."

_MISSING_LABELS = {"course_policy": "course policy", "question_paper": "question paper", "marks": "marks"}


def is_marks_only(assessment: Assessment) -> bool:
    """Marks-only assessments (Project, Lab Exam, ICA …) have no question paper."""
    return (assessment.type or "") in MARKS_ONLY_TYPES


def is_term_end_assessment(assessment: Assessment) -> bool:
    """The term-end exam (TEE / end-term / Final Exam, T4.1b, DEC-91)."""
    return is_term_end(assessment.name, assessment.type)


def is_ica_assessment(assessment: Assessment) -> bool:
    """Internal Continuous Assessment (ICA) total rows never count in attainment."""
    type_str = (assessment.type or "").strip().upper()
    name_str = (assessment.name or "").strip().upper()
    return type_str == "ICA" or name_str == "ICA" or "INTERNAL CONTINUOUS ASSESSMENT" in name_str


def counts_in_attainment(assessment: Assessment) -> bool:
    """Every assessment counts in class attainment except the TEE and ICA (DEC-92)."""
    return not is_term_end_assessment(assessment) and not is_ica_assessment(assessment)


def require_not_term_end(assessment: Assessment) -> None:
    if is_term_end_assessment(assessment):
        raise ConflictError(TERM_END_MESSAGE)


def tested_co_ids(db: Session, assessment_id: UUID) -> list[UUID]:
    """The COs a marks-only assessment tests (its card's "COs tested")."""
    return list(db.scalars(
        select(AssessmentCourseOutcome.co_id).where(AssessmentCourseOutcome.assessment_id == assessment_id)
    ))


def class_cp_verified(db: Session, class_id: UUID) -> bool:
    status = db.scalar(select(CoursePolicy.review_status).where(CoursePolicy.class_id == class_id).limit(1))
    return status == REVIEW_APPROVED


def require_cp_verified(db: Session, class_id: UUID) -> None:
    """Before a question paper is extracted or replaced (checked when the job
    is queued and again when it saves)."""
    if not class_cp_verified(db, class_id):
        raise ConflictError(CP_FIRST_MESSAGE)


def require_marks_upload_allowed(db: Session, assessment: Assessment) -> None:
    """Before marks are uploaded or replaced (and the template downloaded)."""
    require_not_term_end(assessment)
    if is_marks_only(assessment):
        require_cp_verified(db, assessment.class_id)
    elif assessment.qp_review_status != REVIEW_APPROVED:
        raise ConflictError(QP_FIRST_MESSAGE)


def missing_for_generate(db: Session, assessment: Assessment) -> list[str]:
    """What still needs verifying before attainment can be generated."""
    missing = []
    if not class_cp_verified(db, assessment.class_id):
        missing.append("course_policy")
    if not is_marks_only(assessment) and assessment.qp_review_status != REVIEW_APPROVED:
        missing.append("question_paper")
    if assessment.marks_review_status != REVIEW_APPROVED:
        missing.append("marks")
    return missing


def require_ready_to_generate(db: Session, assessment: Assessment) -> None:
    require_not_term_end(assessment)
    missing = missing_for_generate(db, assessment)
    if missing:
        labels = [_MISSING_LABELS[m] for m in missing]
        text = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
        raise ConflictError(
            f"Verify the {text} first, then generate attainment.", details={"missing": missing}
        )


# ── Results built on verified data (DEC-71) ──────────────────────────────────

def results_impact(db: Session, assessment_ids: list[UUID]) -> dict[str, int]:
    """How many calculations and reports an unlock would delete."""
    if not assessment_ids:
        return {"calculations": 0, "reports": 0}
    calculations = db.scalar(
        select(func.count(AttainmentCalculation.id)).where(AttainmentCalculation.assessment_id.in_(assessment_ids))
    ) or 0
    reports = db.scalar(select(func.count(Report.id)).where(Report.assessment_id.in_(assessment_ids))) or 0
    return {"calculations": calculations, "reports": reports}


def delete_results(db: Session, assessment_ids: list[UUID]) -> dict[str, int]:
    """Deletes the reports (rows and files) and calculations of these
    assessments, in the caller's transaction. Returns the counts."""
    from services.report_service import _report_path

    counts = results_impact(db, assessment_ids)
    if not assessment_ids:
        return counts
    for report in list(db.scalars(select(Report).where(Report.assessment_id.in_(assessment_ids)))):
        try:
            path = Path(_report_path(report.id))
            if path.exists():
                path.unlink()
        except OSError:
            pass
        db.delete(report)
    db.flush()
    for calculation in list(db.scalars(
        select(AttainmentCalculation).where(AttainmentCalculation.assessment_id.in_(assessment_ids))
    )):
        db.delete(calculation)
    db.flush()
    return counts


def class_assessment_ids(db: Session, class_id: UUID) -> list[UUID]:
    return list(db.scalars(select(Assessment.id).where(Assessment.class_id == class_id)))


# ── Failed extractions a newer CP / QP made history (T2.5, DEC-74) ───────────

def supersede_failed_jobs(db: Session, kind: str, *, class_id: UUID = None, assessment_id: UUID = None) -> None:
    """A course policy or question paper was just saved (extracted, or started
    by hand): earlier failed extractions of the same target are no longer
    shown. They are marked dismissed, in the caller's transaction, so the
    active-job endpoints need no clock comparison."""
    from models.job import STATUS_FAILED

    query = select(Job).where(Job.kind == kind, Job.status == STATUS_FAILED, Job.dismissed_at.is_(None))
    if class_id is not None:
        query = query.where(Job.class_id == class_id)
    if assessment_id is not None:
        query = query.where(Job.assessment_id == assessment_id)
    now = datetime.now(timezone.utc)
    for job in db.scalars(query):
        job.dismissed_at = now
    db.flush()
