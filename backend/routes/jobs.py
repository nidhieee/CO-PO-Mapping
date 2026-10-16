"""Background extraction jobs (T1.3) — progress and results.

Jobs are created by the Course Policy and Question Paper upload endpoints
and run by the worker (`python -m worker`); these endpoints only read them.
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import Job, User
from schemas.job import JobRead
from services import job_service

router = APIRouter(tags=["Jobs"])


def to_job_read(job: Job) -> JobRead:
    data = JobRead.model_validate(job)
    data.steps = list(job_service.steps_for(job.kind))
    until = job.finished_at or datetime.now(timezone.utc)
    data.elapsed_seconds = max(0, int((until - job.created_at).total_seconds()))
    return data


@router.get(
    "/jobs/{job_id}", response_model=JobRead,
    summary="Get a job",
    description=(
        "Status, current step and — once finished — the result or a user-safe error. "
        "Poll it until `status` is `succeeded` or `failed`. Only the uploader, the "
        "owner of the class and admins can read a job; anyone else gets 404."
    ),
)
def get_job(job_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> JobRead:
    return to_job_read(job_service.get_job(db, user, job_id))


@router.post(
    "/jobs/{job_id}/dismiss", response_model=JobRead,
    summary="Dismiss a failed job",
    description=(
        "Hides a failed extraction: the active-job endpoints stop returning it (T2.5). "
        "Same access as `GET /jobs/{id}` (anyone else 404); 409 while the job is still "
        "queued or running."
    ),
)
def dismiss_job(job_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> JobRead:
    job = job_service.dismiss_job(db, user, job_id)
    db.commit()
    return to_job_read(job)


@router.get(
    "/classes/{class_id}/jobs/active", response_model=Optional[JobRead],
    summary="Get a class's active Course Policy job",
    description=(
        "The queued or running Course Policy extraction of this class; else its latest "
        "failed one that is not dismissed and finished after the class's current course "
        "policy was saved (T2.5); else `null`."
    ),
)
def get_active_class_job(
    class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> Optional[JobRead]:
    job = job_service.get_active_job_for_class(db, user, class_id)
    return to_job_read(job) if job is not None else None


@router.get(
    "/assessments/{assessment_id}/jobs/active", response_model=Optional[JobRead],
    summary="Get an assessment's active Question Paper job",
    description=(
        "The queued or running Question Paper extraction of this assessment; else its latest "
        "failed one that is not dismissed and finished after the current question paper "
        "(its newest question, or the start of manual entry; T2.5); else `null`."
    ),
)
def get_active_assessment_job(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> Optional[JobRead]:
    job = job_service.get_active_job_for_assessment(db, user, assessment_id)
    return to_job_read(job) if job is not None else None
