"""Course Policy endpoints — upload a CP PDF once, then fetch the
persisted, normalized result without re-running AI extraction."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.class_ import CoursePolicyReplaceImpact
from schemas.course_policy import CoursePolicyRead, CoursePolicySummary, CoursePolicyUploadResult
from services import course_policy_service
from services.errors import (
    AIExtractionError,
    DatabaseUnavailableError,
    ServiceError,
    UnsupportedFileTypeError,
)
from services.file_utils import read_upload_limited

logger = logging.getLogger("attainx.api")
router = APIRouter(tags=["Course Policies"])

DATABASE_UNAVAILABLE_MESSAGE = "Database unavailable, please try again"


@router.get(
    "/classes/{class_id}/course-policy/replace-impact", response_model=CoursePolicyReplaceImpact,
    summary="Get impact of replacing a class's Course Policy",
    description="Returns counts of all dependent entities (assessments, questions, marks, calculations, reports) that would be permanently deleted.",
)
def get_course_policy_replace_impact(
    class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> CoursePolicyReplaceImpact:
    counts = course_policy_service.get_replace_impact(db, user, class_id)
    return CoursePolicyReplaceImpact(**counts)


@router.post(
    "/classes/{class_id}/course-policy", response_model=CoursePolicyUploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Upload or replace a Course Policy",
    description=(
        "Runs the existing CP extraction pipeline on the uploaded PDF. On success, "
        "if the class already had a Course Policy, permanently replaces it and wipes "
        "all dependent class data in ONE atomic transaction. Also creates one "
        "assessment per component of the policy's assessment scheme "
        "(`created_assessments`); `assessment_warning` is set when no scheme was found."
    ),
)
async def upload_course_policy(
    class_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(current_user)
) -> CoursePolicyUploadResult:
    if not file.filename.lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only PDF files are accepted for a Course Policy.")

    content = await read_upload_limited(file)
    try:
        policy, validation = course_policy_service.process_and_persist_course_policy(
            db, user, class_id=class_id, content=content, filename=file.filename,
        )
        created_assessments = policy.auto_assessments
        assessment_warning = policy.assessment_warning

        db.commit()
        db.refresh(policy)
    except (ServiceError, HTTPException):
        raise
    except (OperationalError, DBAPIError) as exc:
        # The database's fault, not the document's: say so (T1.2)
        logger.exception("Database error during Course Policy upload for class %s", class_id)
        db.rollback()
        raise DatabaseUnavailableError(DATABASE_UNAVAILABLE_MESSAGE) from exc
    except Exception as exc:
        logger.exception("Course Policy extraction failed for class %s", class_id)
        raise AIExtractionError("Course Policy extraction failed. Please check the document and try again.") from exc

    policy = course_policy_service.get_course_policy(db, user, policy.id)  # reload with relationships
    return CoursePolicyUploadResult(
        course_policy=policy, validation=validation,
        created_assessments=created_assessments, assessment_warning=assessment_warning,
    )


@router.get(
    "/classes/{class_id}/course-policies", response_model=list[CoursePolicySummary],
    summary="List a class's course policy",
    description="The Course Policy persisted for this Class.",
)
def list_course_policies(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[CoursePolicySummary]:
    return course_policy_service.list_course_policies_for_class(db, user, class_id)


@router.get(
    "/course-policies/{course_policy_id}", response_model=CoursePolicyRead,
    summary="Get a course policy",
    description="Fetches the full persisted Course Policy, including its COs, POs, PSOs, and mappings.",
)
def get_course_policy(course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoursePolicyRead:
    return course_policy_service.get_course_policy(db, user, course_policy_id)


@router.post(
    "/course-policies/{course_policy_id}/approve", response_model=CoursePolicyRead,
    summary="Mark a course policy as verified",
    description="Sets review_status to APPROVED and records who verified it and when. Owner or admin only; anyone else gets 404.",
)
def approve_course_policy(course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoursePolicyRead:
    course_policy_service.approve_course_policy(db, user, course_policy_id)
    db.commit()
    return course_policy_service.get_course_policy(db, user, course_policy_id)


@router.post(
    "/course-policies/{course_policy_id}/reopen", response_model=CoursePolicyRead,
    summary="Reopen a verified course policy",
    description="Sets review_status back to DRAFT and clears the reviewer. Owner or admin only; anyone else gets 404.",
)
def reopen_course_policy(course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoursePolicyRead:
    course_policy_service.reopen_course_policy(db, user, course_policy_id)
    db.commit()
    return course_policy_service.get_course_policy(db, user, course_policy_id)
