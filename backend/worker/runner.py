"""The extraction worker (T1.3).

One loop, one job at a time — the GPU fits a single extraction:

  1. Stale `running` jobs (no heartbeat for 10 minutes: their worker died)
     are re-queued once, then failed.
  2. The oldest `queued` job is claimed with SELECT ... FOR UPDATE SKIP LOCKED.
  3. The file is extracted with NO database session open; each step and a
     heartbeat are written in short sessions of their own.
  4. The result is saved with the same persist / replace rules as before
     (services/course_policy_service.py, services/question_service.py) and
     the job is marked `succeeded` — in ONE transaction. Any error rolls
     that transaction back and marks the job `failed` with a user-safe
     message, so a failed job never leaves partial data.
  5. The uploaded file is deleted from the temp folder.

`run_next_job` is the whole of one iteration; tests call it directly.
"""

import logging
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, ContextManager, Iterator, Optional
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from database import SessionLocal
from models import Job, User
from models.job import (
    ACTIVE_STATUSES,
    KIND_CP_EXTRACT,
    KIND_QP_EXTRACT,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_RUNNING,
    STATUS_SUCCEEDED,
)
from schemas.assessment import AssessmentRead
from services import db_errors
from services import course_policy_service, job_service, question_service
from services.errors import NotFoundError, ServiceError

import config

logger = logging.getLogger("attainx.worker")

POLL_SECONDS = 2
HEARTBEAT_SECONDS = 30
STALE_AFTER = timedelta(minutes=10)
# A job is claimed at most twice: the first run, and one retry after it went stale
MAX_ATTEMPTS = 2
# Files in the temp folder that no job points to are removed after this long
ORPHAN_FILE_AGE = timedelta(hours=1)
ORPHAN_SWEEP_SECONDS = 3600

DATABASE_UNAVAILABLE_MESSAGE = "Database unavailable, please try again"
STALE_MESSAGE = "Extraction stopped unexpectedly. Please try again."
TIMEOUT_MESSAGE = "Extraction took too long. Try again or enter it manually."
FILE_MISSING_MESSAGE = "The uploaded file is no longer available. Please upload it again."
NO_COURSE_POLICY_MESSAGE = "No active Course Policy found. Upload a Course Policy first."
EXTRACTION_FAILED_MESSAGE = {
    KIND_CP_EXTRACT: "Course Policy extraction failed. Please check the document and try again.",
    KIND_QP_EXTRACT: "Question Paper extraction failed. Please check the document and try again.",
}

SessionFactory = Callable[[], ContextManager[Session]]


@contextmanager
def session_scope() -> Iterator[Session]:
    """A short database session of the worker's own. The caller commits;
    anything left uncommitted is rolled back."""
    db = SessionLocal()
    try:
        yield db
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class ClaimedJob:
    """What the worker needs of a job, detached from any session."""

    id: UUID
    kind: str
    owner_id: UUID
    class_id: Optional[UUID]
    assessment_id: Optional[UUID]
    replace: bool
    temp_file_path: Optional[str]
    original_filename: str
    attempts: int
    # "add_set": another set of the question paper (M2.5); None otherwise
    mode: Optional[str] = None


class _JobGone(Exception):
    """The job row was deleted, or is no longer this worker's to finish."""


# ── Stale jobs ──────────────────────────────────────────────────────────────

def requeue_stale_jobs(session_factory: SessionFactory = session_scope) -> int:
    """Running jobs:
    1. Jobs running longer than JOB_TIMEOUT_MINUTES (default 30 min): failed immediately.
    2. Jobs without a heartbeat for 10 minutes: back to `queued` if they have been tried once,
       `failed` if this was already the retry.
    Returns how many jobs were touched."""
    cutoff = _now() - STALE_AFTER
    timeout_cutoff = _now() - timedelta(minutes=config.get_job_timeout_minutes())
    with session_factory() as db:
        timed_out = list(db.scalars(
            select(Job)
            .where(
                Job.status == STATUS_RUNNING,
                Job.heartbeat_at >= cutoff,
                Job.started_at.is_not(None),
                Job.started_at < timeout_cutoff,
            )
            .with_for_update(skip_locked=True)
        ))
        for job in timed_out:
            logger.error("Job %s ran longer than %s minutes; failed", job.id, config.get_job_timeout_minutes())
            job.status = STATUS_FAILED
            job.error = TIMEOUT_MESSAGE
            job.finished_at = _now()
            job_service.remove_temp_file(job.temp_file_path)
            job.temp_file_path = None

        stale = list(db.scalars(
            select(Job)
            .where(Job.status == STATUS_RUNNING, Job.heartbeat_at < cutoff)
            .with_for_update(skip_locked=True)
        ))
        for job in stale:
            if job.attempts < MAX_ATTEMPTS:
                logger.warning("Job %s went stale; re-queued", job.id)
                job.status = STATUS_QUEUED
                job.step = None
                job.step_index = 0
                job.started_at = None
                job.heartbeat_at = None
            else:
                logger.error("Job %s went stale again; failed", job.id)
                job.status = STATUS_FAILED
                job.error = STALE_MESSAGE
                job.finished_at = _now()
                job_service.remove_temp_file(job.temp_file_path)
                job.temp_file_path = None
        db.commit()
        return len(timed_out) + len(stale)


# ── Claiming ────────────────────────────────────────────────────────────────

def claim_next_job(session_factory: SessionFactory = session_scope) -> Optional[ClaimedJob]:
    """Marks the oldest queued job as running and returns it, or None."""
    with session_factory() as db:
        job = db.scalar(
            select(Job)
            .where(Job.status == STATUS_QUEUED)
            .order_by(Job.created_at, Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return None
        now = _now()
        job.status = STATUS_RUNNING
        job.attempts += 1
        job.started_at = now
        job.heartbeat_at = now
        job.step = job_service.steps_for(job.kind)[0]
        job.step_index = 0
        job.error = None
        claimed = ClaimedJob(
            id=job.id, kind=job.kind, owner_id=job.owner_id, class_id=job.class_id,
            assessment_id=job.assessment_id, replace=job.replace,
            temp_file_path=job.temp_file_path, original_filename=job.original_filename,
            attempts=job.attempts, mode=job.mode,
        )
        db.commit()
        return claimed


# ── Progress and heartbeat ──────────────────────────────────────────────────

def _still_mine(job: ClaimedJob):
    """WHERE clause: the row is still this claim's to update."""
    return (Job.id == job.id, Job.status == STATUS_RUNNING, Job.attempts == job.attempts)


class _Progress:
    """Called with a step name as each step starts; writes it to the job
    row (with a heartbeat) in a short session of its own."""

    def __init__(self, job: ClaimedJob, session_factory: SessionFactory):
        self._job = job
        self._session_factory = session_factory
        self._steps = job_service.steps_for(job.kind)

    def __call__(self, step: str) -> None:
        if step not in self._steps:
            return
        try:
            with self._session_factory() as db:
                db.execute(
                    update(Job).where(*_still_mine(self._job)).values(
                        step=step, step_index=self._steps.index(step), heartbeat_at=_now()
                    )
                )
                db.commit()
        except Exception:
            # Progress is a courtesy: never fail an extraction over it
            logger.warning("Could not record step %r of job %s", step, self._job.id, exc_info=True)


def _start_heartbeat(
    job: ClaimedJob, session_factory: SessionFactory, interval: Optional[float]
) -> Callable[[], None]:
    """Refreshes heartbeat_at every `interval` seconds on a background
    thread (one LLM call can outlast the stale limit). Returns the function
    that stops it. `interval=None` starts nothing."""
    if not interval:
        return lambda: None
    stop = threading.Event()

    def beat() -> None:
        timeout_delta = timedelta(minutes=config.get_job_timeout_minutes())
        while not stop.wait(interval):
            try:
                with session_factory() as db:
                    current_job = db.scalar(select(Job).where(Job.id == job.id).with_for_update())
                    if current_job is None or current_job.status != STATUS_RUNNING:
                        break
                    now = _now()
                    if current_job.started_at and (now - current_job.started_at > timeout_delta):
                        logger.error("Job %s timed out after %s minutes; failing", job.id, config.get_job_timeout_minutes())
                        current_job.status = STATUS_FAILED
                        current_job.error = TIMEOUT_MESSAGE
                        current_job.finished_at = now
                        job_service.remove_temp_file(current_job.temp_file_path)
                        current_job.temp_file_path = None
                        db.commit()
                        break
                    current_job.heartbeat_at = now
                    db.commit()
            except Exception:
                logger.warning("Heartbeat of job %s failed", job.id, exc_info=True)

    thread = threading.Thread(target=beat, name=f"heartbeat-{job.id}", daemon=True)
    thread.start()

    def stop_heartbeat() -> None:
        stop.set()
        thread.join(timeout=5)

    return stop_heartbeat


# ── Finishing ───────────────────────────────────────────────────────────────

def _lock_for_finish(db: Session, job: ClaimedJob) -> Job:
    """The job row, locked, if it is still this claim's to finish."""
    row = db.scalar(select(Job).where(Job.id == job.id).with_for_update())
    if row is None or row.status != STATUS_RUNNING or row.attempts != job.attempts:
        raise _JobGone()
    return row


def _owner(db: Session, job: ClaimedJob) -> User:
    user = db.get(User, job.owner_id)
    if user is None:
        raise _JobGone()
    return user


def _mark_succeeded(row: Job, result: dict) -> None:
    row.status = STATUS_SUCCEEDED
    row.result = jsonable_encoder(result)
    row.step = None
    row.step_index = row.steps_total
    row.error = None
    row.finished_at = _now()
    row.heartbeat_at = _now()
    row.temp_file_path = None


def _mark_failed(session_factory: SessionFactory, job: ClaimedJob, message: str) -> None:
    with session_factory() as db:
        db.execute(
            update(Job).where(*_still_mine(job)).values(
                status=STATUS_FAILED, error=message, finished_at=_now(), temp_file_path=None
            )
        )
        db.commit()


def _release(session_factory: SessionFactory, job: ClaimedJob) -> None:
    """The worker is being stopped mid-job: hand the job back untouched."""
    with session_factory() as db:
        db.execute(
            update(Job).where(*_still_mine(job)).values(
                status=STATUS_QUEUED, attempts=job.attempts - 1, step=None, step_index=0,
                started_at=None, heartbeat_at=None,
            )
        )
        db.commit()


def user_safe_error(kind: str, exc: Exception) -> str:
    """The text a teacher sees for a failed job — never a stack trace or a
    raw database / LLM message (same rules the upload routes used)."""
    if isinstance(exc, ServiceError):
        return exc.message
    # Only a connection problem is "unavailable" (NEW-23); a missing column
    # (migration not applied) or another statement error is a server error
    if db_errors.is_connection_error(exc):
        return DATABASE_UNAVAILABLE_MESSAGE
    if isinstance(exc, DBAPIError):
        db_errors.log_database_error(logger, exc, f"a {kind} job")
        return db_errors.SERVER_ERROR_MESSAGE
    return EXTRACTION_FAILED_MESSAGE[kind]


# ── The two kinds of job ────────────────────────────────────────────────────

def _run_cp_job(
    job: ClaimedJob, content: bytes, session_factory: SessionFactory, progress: _Progress
) -> None:
    # No session is open while the LLM works
    extraction = course_policy_service.extract_course_policy(
        content, job.original_filename, progress=progress
    )

    progress("Saving")
    with session_factory() as db:
        row = _lock_for_finish(db, job)
        policy, validation = course_policy_service.persist_course_policy(
            db, _owner(db, job), class_id=job.class_id, content=content,
            filename=job.original_filename, extraction=extraction,
        )
        _mark_succeeded(row, {
            "course_policy_id": policy.id,
            "validation": validation,
            "created_assessments": [
                AssessmentRead.model_validate(a).model_dump(mode="json")
                for a in policy.auto_assessments
            ],
            "assessment_warning": policy.assessment_warning,
        })
        db.commit()


def _run_qp_job(
    job: ClaimedJob, content: bytes, session_factory: SessionFactory, progress: _Progress
) -> None:
    # What the extraction needs from the database, read up front
    with session_factory() as db:
        user = _owner(db, job)
        policy = course_policy_service.get_latest_course_policy_for_class(db, user, job.class_id)
        if policy is None:
            raise NotFoundError(NO_COURSE_POLICY_MESSAGE)
        course_policy_id = policy.id
        validated_cos = question_service.validated_cos_of(policy)

    # No session is open while the LLM works
    extraction = question_service.extract_questions(
        content, job.original_filename, validated_cos, progress=progress
    )

    progress("Saving")
    if job.mode == job_service.MODE_ADD_SET:
        # Another set (M2.5): into qp_sets only, the questions are not touched
        with session_factory() as db:
            row = _lock_for_finish(db, job)
            added = question_service.add_question_sets(
                db, _owner(db, job), assessment_id=job.assessment_id, course_policy_id=course_policy_id,
                filename=job.original_filename, extraction=extraction,
            )
            _mark_succeeded(row, {
                "assessment_id": job.assessment_id,
                "set_labels": [s["label"] for s in added],
                "question_count": sum(len(s["questions"]) for s in added),
            })
            db.commit()
        return
    with session_factory() as db:
        row = _lock_for_finish(db, job)
        questions, validation = question_service.persist_questions(
            db, _owner(db, job), assessment_id=job.assessment_id,
            course_policy_id=course_policy_id, content=content,
            filename=job.original_filename, replace=job.replace, extraction=extraction,
        )
        _mark_succeeded(row, {
            "assessment_id": job.assessment_id,
            "question_ids": [q.id for q in questions],
            "question_count": len(questions),
            "validation": validation,
        })
        db.commit()


_RUNNERS = {KIND_CP_EXTRACT: _run_cp_job, KIND_QP_EXTRACT: _run_qp_job}


def run_job(
    job: ClaimedJob,
    session_factory: SessionFactory = session_scope,
    *,
    heartbeat_seconds: Optional[float] = HEARTBEAT_SECONDS,
) -> None:
    """Runs one claimed job to `succeeded` or `failed`."""
    progress = _Progress(job, session_factory)
    stop_heartbeat = _start_heartbeat(job, session_factory, heartbeat_seconds)
    try:
        progress(job_service.steps_for(job.kind)[0])
        try:
            content = Path(job.temp_file_path or "").read_bytes()
        except OSError as exc:
            raise NotFoundError(FILE_MISSING_MESSAGE) from exc
        _RUNNERS[job.kind](job, content, session_factory, progress)
        logger.info("Job %s (%s) succeeded", job.id, job.kind)
    except _JobGone:
        # Deleted with its class / assessment, or re-queued as stale and
        # picked up again: nothing was saved and there is nothing to mark.
        logger.warning("Job %s is gone or no longer ours; dropped", job.id)
        stop_heartbeat()
        _remove_file_unless_requeued(session_factory, job)
        return
    except Exception as exc:
        logger.exception("Job %s (%s) failed", job.id, job.kind)
        stop_heartbeat()
        try:
            _mark_failed(session_factory, job, user_safe_error(job.kind, exc))
        except Exception:
            # Database unreachable: the job stays `running` and is picked
            # up by the stale check, which still needs the file.
            logger.exception("Could not mark job %s as failed", job.id)
            return
    except BaseException:
        # Ctrl+C / shutdown: give the job back so it runs again later
        stop_heartbeat()
        try:
            _release(session_factory, job)
        except Exception:
            logger.exception("Could not release job %s", job.id)
        raise
    finally:
        stop_heartbeat()
    job_service.remove_temp_file(job.temp_file_path)


def _remove_file_unless_requeued(session_factory: SessionFactory, job: ClaimedJob) -> None:
    try:
        with session_factory() as db:
            still_needed = db.scalar(
                select(Job.id).where(Job.id == job.id, Job.status.in_(ACTIVE_STATUSES))
            ) is not None
    except Exception:
        return
    if not still_needed:
        job_service.remove_temp_file(job.temp_file_path)


def run_next_job(
    session_factory: SessionFactory = session_scope,
    *,
    heartbeat_seconds: Optional[float] = HEARTBEAT_SECONDS,
) -> Optional[UUID]:
    """One iteration of the worker loop: handle stale jobs, then claim and
    run the oldest queued job. Returns its id, or None if nothing was queued."""
    requeue_stale_jobs(session_factory)
    job = claim_next_job(session_factory)
    if job is None:
        return None
    logger.info("Job %s (%s) started: %s", job.id, job.kind, job.original_filename)
    run_job(job, session_factory, heartbeat_seconds=heartbeat_seconds)
    return job.id


# ── Temp folder housekeeping ────────────────────────────────────────────────

def remove_orphan_files(session_factory: SessionFactory = session_scope) -> int:
    """Deletes files in the temp folder that are over an hour old and belong
    to no queued/running job (its class was deleted, or a request died
    between writing the file and saving the job). Returns how many."""
    with session_factory() as db:
        in_use = {
            Path(path).name
            for path in db.scalars(
                select(Job.temp_file_path).where(
                    Job.status.in_(ACTIVE_STATUSES), Job.temp_file_path.is_not(None)
                )
            )
        }
    cutoff = time.time() - ORPHAN_FILE_AGE.total_seconds()
    removed = 0
    for path in job_service.job_tmp_dir().glob("*.pdf"):
        try:
            if path.name not in in_use and path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError:
            pass
    return removed


# ── The loop ────────────────────────────────────────────────────────────────

MAX_BACKOFF_SECONDS = 60
SCHEMA_BEHIND_WAIT_SECONDS = 60


class LoopErrors:
    """The worker loop's errors without a flood (NEW-24): the first of a run
    of identical errors is logged with its traceback, each repeat as one line
    "Worker error repeated (N times): <Type>: <first line>"; the wait backs off
    2 s, 4, 8 … up to 60 s and resets after a loop without an error. A schema
    behind the code is logged as the alembic line and checked once a minute."""

    def __init__(self, log: logging.Logger = logger):
        self.log = log
        self.signature: Optional[tuple[str, str]] = None
        self.count = 0

    def success(self) -> None:
        self.signature, self.count = None, 0

    def failure(self, exc: BaseException) -> float:
        """Logs `exc` and returns how long to wait before the next try."""
        first_line = (str(exc).strip().splitlines() or [""])[0][:200]
        signature = (type(exc).__name__, first_line)
        self.count = self.count + 1 if signature == self.signature else 1
        self.signature = signature
        if db_errors.is_schema_error(exc):
            if self.count == 1:
                self.log.error("%s (worker: %s)", db_errors.SCHEMA_BEHIND_MESSAGE, type(exc).__name__)
            else:
                self.log.error("%s (still behind, %d checks)", db_errors.SCHEMA_BEHIND_MESSAGE, self.count)
            return SCHEMA_BEHIND_WAIT_SECONDS
        if self.count == 1:
            self.log.error("Worker loop error", exc_info=exc)
        else:
            self.log.error("Worker error repeated (%d times): %s: %s", self.count, signature[0], first_line)
        return min(POLL_SECONDS * 2 ** (self.count - 1), MAX_BACKOFF_SECONDS)


def run_loop(*, sleep=time.sleep, iterations: Optional[int] = None, errors: Optional[LoopErrors] = None) -> None:
    """The worker's loop (run_forever); `iterations` and `sleep` for tests."""
    errors = errors or LoopErrors()
    last_sweep = 0.0
    done = 0
    while iterations is None or done < iterations:
        done += 1
        try:
            if time.monotonic() - last_sweep >= ORPHAN_SWEEP_SECONDS:
                last_sweep = time.monotonic()
                remove_orphan_files()
            ran = run_next_job()
            errors.success()
            if ran is not None:
                continue  # look for the next job straight away
        except Exception as exc:
            # e.g. the database is unreachable or behind: keep the worker alive
            sleep(errors.failure(exc))
            continue
        sleep(POLL_SECONDS)


def run_forever() -> None:
    """`python -m worker`: runs jobs one at a time until interrupted."""
    # Is the database behind the code's migrations? One WARNING if so (NEW-23)
    db_errors.check_schema_version_in_background(logger)
    logger.info("Worker started; temp folder: %s", job_service.job_tmp_dir())
    run_loop()
