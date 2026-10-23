"""Background extraction jobs (T1.3): queueing and reading them.

An upload request calls `enqueue_cp_job` / `enqueue_qp_job`: every check
that can turn the request away runs first (the class / assessment exists
and is the user's, the upload rules, Ollama is reachable, no other job is
active for the same target), then the file is written to the temp folder
and a `queued` row is inserted. The worker (backend/worker/) does the rest.

Like every service, these functions flush only — the route commits.
"""

import os
import uuid
from pathlib import Path
from typing import Optional
from uuid import UUID

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Job, User
from models.job import ACTIVE_STATUSES, KIND_CP_EXTRACT, KIND_QP_EXTRACT, STATUS_FAILED, STATUS_QUEUED
from services import access, course_policy_service, llm_health, question_service, upload_security
from services.assessment_service import get_assessment
from services.class_service import get_class
from services.errors import ConflictError, NotFoundError

# The steps each kind of job reports, in order (docs/parsing.md)
CP_STEPS = (
    "Reading PDF",
    "Course details",
    "Course outcomes",
    "Program outcomes",
    "CO-PO mapping",
    "Assessment scheme",
    "Saving",
)
QP_STEPS = ("Reading PDF", "Questions", "CO tags", "Saving")
STEPS_BY_KIND = {KIND_CP_EXTRACT: CP_STEPS, KIND_QP_EXTRACT: QP_STEPS}

_DEFAULT_TMP_DIR = Path(__file__).resolve().parent.parent / "tmp_jobs"

CP_JOB_ACTIVE_MESSAGE = "A course policy is already being extracted for this class."
QP_JOB_ACTIVE_MESSAGE = "A question paper is already being extracted for this assessment."
CP_REPLACE_RUNNING_MESSAGE = (
    "The course policy of this class is being extracted. Try again when it has finished."
)


def job_tmp_dir() -> Path:
    """Where uploaded files wait for the worker: JOB_TMP_DIR, default
    <repo>/backend/tmp_jobs. Read on every call and created if missing."""
    folder = Path(os.environ.get("JOB_TMP_DIR") or _DEFAULT_TMP_DIR).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def remove_temp_file(path: Optional[str]) -> None:
    """Deletes a job's uploaded file; a missing file is fine."""
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def steps_for(kind: str) -> tuple[str, ...]:
    return STEPS_BY_KIND[kind]


# ── Queueing ────────────────────────────────────────────────────────────────

def _active_job(db: Session, kind: str, *, class_id=None, assessment_id=None) -> Optional[Job]:
    query = select(Job).where(Job.kind == kind, Job.status.in_(ACTIVE_STATUSES))
    if class_id is not None:
        query = query.where(Job.class_id == class_id)
    if assessment_id is not None:
        query = query.where(Job.assessment_id == assessment_id)
    return db.scalar(query.order_by(Job.created_at.desc()).limit(1))


def _enqueue(
    db: Session, user: User, *, kind: str, class_id: UUID, assessment_id: Optional[UUID],
    replace: bool, content: bytes, filename: str, conflict_message: str, mode: Optional[str] = None,
) -> Job:
    upload_security.check_active_jobs_limit(db, user)
    clean_name = upload_security.sanitize_filename(filename)

    job_id = uuid.uuid4()
    path = job_tmp_dir() / f"{job_id}.pdf"
    path.write_bytes(content)

    job = Job(
        id=job_id, kind=kind, status=STATUS_QUEUED, owner_id=user.id,
        class_id=class_id, assessment_id=assessment_id, replace=replace, mode=mode,
        temp_file_path=str(path), original_filename=clean_name,
        steps_total=len(steps_for(kind)), step_index=0, attempts=0,
    )
    try:
        # Two uploads at the same moment: the partial unique index lets one in
        with db.begin_nested():
            db.add(job)
            db.flush()
    except IntegrityError as exc:
        remove_temp_file(str(path))
        raise ConflictError(conflict_message) from exc
    except Exception:
        remove_temp_file(str(path))
        raise
    return job


def enqueue_cp_job(db: Session, user: User, *, class_id: UUID, content: bytes, filename: str) -> Job:
    """Queues the extraction of a Course Policy for a class (first upload
    or replace — a CP upload always replaces whatever the class has)."""
    get_class(db, user, class_id)
    # A verified course policy is locked: no replace until an admin unlocks it
    course_policy_service.require_class_policy_unlocked(db, class_id)
    if _active_job(db, KIND_CP_EXTRACT, class_id=class_id) is not None:
        raise ConflictError(CP_JOB_ACTIVE_MESSAGE)
    # Ollama down or model missing -> 503, nothing queued
    llm_health.require_llm()
    return _enqueue(
        db, user, kind=KIND_CP_EXTRACT, class_id=class_id, assessment_id=None, replace=True,
        content=content, filename=filename, conflict_message=CP_JOB_ACTIVE_MESSAGE,
    )


def enqueue_qp_job(
    db: Session, user: User, *, assessment_id: UUID, course_policy_id: UUID, replace: bool,
    content: bytes, filename: str,
) -> Job:
    """Queues the extraction of a Question Paper for an assessment."""
    assessment, _, _ = question_service.check_question_upload(
        db, user, assessment_id=assessment_id, course_policy_id=course_policy_id, replace=replace
    )
    if _active_job(db, KIND_QP_EXTRACT, assessment_id=assessment_id) is not None:
        raise ConflictError(QP_JOB_ACTIVE_MESSAGE)
    # A CP job replaces the class's assessments: this one would vanish with them
    if _active_job(db, KIND_CP_EXTRACT, class_id=assessment.class_id) is not None:
        raise ConflictError(CP_REPLACE_RUNNING_MESSAGE)
    # Ollama down or model missing -> 503, nothing queued
    llm_health.require_llm()
    return _enqueue(
        db, user, kind=KIND_QP_EXTRACT, class_id=assessment.class_id, assessment_id=assessment_id,
        replace=replace, content=content, filename=filename,
        conflict_message=QP_JOB_ACTIVE_MESSAGE,
    )


MODE_ADD_SET = "add_set"


def enqueue_qp_set_job(db: Session, user: User, *, assessment_id: UUID, content: bytes, filename: str) -> Job:
    """Queues "Add another set" (M2.5): a qp_extract job in mode add_set,
    saved to the assessment's qp_sets only. Same gates as a question paper
    upload (the paper not verified, the course policy verified, one active
    job per assessment, no CP job running, Ollama up) plus a primary paper."""
    assessment = question_service.check_question_set_upload(db, user, assessment_id)
    if _active_job(db, KIND_QP_EXTRACT, assessment_id=assessment_id) is not None:
        raise ConflictError(QP_JOB_ACTIVE_MESSAGE)
    if _active_job(db, KIND_CP_EXTRACT, class_id=assessment.class_id) is not None:
        raise ConflictError(CP_REPLACE_RUNNING_MESSAGE)
    llm_health.require_llm()
    return _enqueue(
        db, user, kind=KIND_QP_EXTRACT, class_id=assessment.class_id, assessment_id=assessment_id,
        replace=False, content=content, filename=filename, conflict_message=QP_JOB_ACTIVE_MESSAGE,
        mode=MODE_ADD_SET,
    )


# ── Reading ─────────────────────────────────────────────────────────────────

def _can_read(db: Session, user: User, job: Job) -> bool:
    """The uploader, an admin, and whoever owns the class / assessment the
    job works on (an admin may have uploaded on a teacher's behalf)."""
    if access.is_admin(user) or job.owner_id == user.id:
        return True
    return job.class_id is not None and access.can_access_class(db, user, job.class_id)


def get_job(db: Session, user: User, job_id: UUID) -> Job:
    job = db.get(Job, job_id)
    if job is None or not _can_read(db, user, job):
        raise NotFoundError(f"Job {job_id} not found.")
    return job


def _latest_failed(db: Session, kind: str, **target) -> Optional[Job]:
    """The newest failed, not dismissed job for the target. Saving a newer
    course policy or question paper dismisses older failures
    (`workflow.supersede_failed_jobs`), so this is "newer than the current
    CP / QP" without comparing clocks (T2.5, DEC-74)."""
    query = select(Job).where(Job.kind == kind, Job.status == STATUS_FAILED, Job.dismissed_at.is_(None))
    for column, value in target.items():
        query = query.where(getattr(Job, column) == value)
    return db.scalar(query.order_by(func.coalesce(Job.finished_at, Job.created_at).desc()).limit(1))


def get_active_job_for_class(db: Session, user: User, class_id: UUID) -> Optional[Job]:
    """The queued/running Course Policy job of a class; else its latest
    failed one that is not dismissed and is newer than the class's current
    course policy (T2.5); else None."""
    get_class(db, user, class_id)
    active = _active_job(db, KIND_CP_EXTRACT, class_id=class_id)
    if active is not None:
        return active
    return _latest_failed(db, KIND_CP_EXTRACT, class_id=class_id)


def get_active_job_for_assessment(db: Session, user: User, assessment_id: UUID) -> Optional[Job]:
    """The queued/running Question Paper job of an assessment; else its latest
    failed one that is not dismissed and is newer than the current question
    paper (its newest question, or the start of manual entry; T2.5); else None."""
    get_assessment(db, user, assessment_id)
    active = _active_job(db, KIND_QP_EXTRACT, assessment_id=assessment_id)
    if active is not None:
        return active
    return _latest_failed(db, KIND_QP_EXTRACT, assessment_id=assessment_id)


def dismiss_job(db: Session, user: User, job_id: UUID) -> Job:
    """Hides a failed job (T2.5): the active-job endpoints stop returning it.
    Same access as reading it (else 404); a job still queued or running
    cannot be dismissed (409). Dismissing twice keeps the first time."""
    job = get_job(db, user, job_id)
    if job.status in ACTIVE_STATUSES:
        raise ConflictError("This job is still running and cannot be dismissed.")
    if job.dismissed_at is None:
        job.dismissed_at = datetime.now(timezone.utc)
        db.flush()
    return job
