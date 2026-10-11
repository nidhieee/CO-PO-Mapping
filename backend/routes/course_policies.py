"""Course Policy endpoints — upload a CP PDF once, then fetch the
persisted, normalized result without re-running AI extraction."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.course_policy import CoursePolicyRead, CoursePolicySummary, CoursePolicyUploadResult
from services import course_policy_service
from services.errors import AIExtractionError, ServiceError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

logger = logging.getLogger("attainx.api")
router = APIRouter(tags=["Course Policies"])


@router.post(
    "/classes/{class_id}/course-policy", response_model=CoursePolicyUploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and persist a Course Policy",
    description=(
        "Runs the existing CP extraction/AI-parsing/validation pipeline on the "
        "uploaded PDF and persists the structured result (metadata, COs, POs, "
        "PSOs, CO-PO/PSO mappings) under this Class. Re-uploading creates a new "
        "Course Policy record — the previous one is preserved, never overwritten."
    ),
)
async def upload_course_policy(
    class_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db)
) -> CoursePolicyUploadResult:
    if not file.filename.lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only PDF files are accepted for a Course Policy.")

    content = await read_upload_limited(file)
    try:
        policy, validation = course_policy_service.process_and_persist_course_policy(
            db, class_id=class_id, content=content, filename=file.filename,
        )
    except (ServiceError, HTTPException):
        raise
    except Exception as exc:
        logger.exception("Course Policy extraction failed for class %s", class_id)
        raise AIExtractionError("Course Policy extraction failed. Please check the document and try again.") from exc

    db.commit()
    db.refresh(policy)
    policy = course_policy_service.get_course_policy(db, policy.id)  # reload with relationships
    return CoursePolicyUploadResult(course_policy=policy, validation=validation)


@router.get(
    "/classes/{class_id}/course-policies", response_model=list[CoursePolicySummary],
    summary="List a class's course policy history",
    description="Every Course Policy ever persisted for this Class, most recent first.",
)
def list_course_policies(class_id: UUID, db: Session = Depends(get_db)) -> list[CoursePolicySummary]:
    return course_policy_service.list_course_policies_for_class(db, class_id)


@router.get(
    "/course-policies/{course_policy_id}", response_model=CoursePolicyRead,
    summary="Get a course policy",
    description="Fetches the full persisted Course Policy, including its COs, POs, PSOs, and mappings.",
)
def get_course_policy(course_policy_id: UUID, db: Session = Depends(get_db)) -> CoursePolicyRead:
    return course_policy_service.get_course_policy(db, course_policy_id)
