"""Marks Upload endpoints.

Uploaded marks are immutable: there is no endpoint to edit an individual
mark. Correcting a mistake is DELETE (removes exactly this upload's own
StudentMark rows) followed by a fresh POST with the corrected file.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.assessment import AssessmentRead
from schemas.common import UnlockImpact, ValidationReport
from schemas.marks import MarksGrid, MarksReplaceImpact, MarksUploadRead, MarksUploadResult
from services import assessment_service, marks_review_service, marks_upload_service
from services.errors import AIExtractionError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

router = APIRouter(tags=["Marks"])


def _to_upload_read(upload, db: Session) -> MarksUploadRead:
    data = MarksUploadRead.model_validate(upload).model_dump()
    data["student_count"] = marks_upload_service.count_students_for_upload(db, upload.id)
    return MarksUploadRead(**data)


@router.get(
    "/assessments/{assessment_id}/marks/replace-impact", response_model=MarksReplaceImpact,
    summary="Get impact of replacing an assessment's Student Marks",
    description="Returns counts of all dependent entities (marks uploads, student marks, calculations, reports) that would be permanently deleted.",
)
def get_marks_replace_impact(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> MarksReplaceImpact:
    counts = marks_upload_service.get_replace_impact(db, user, assessment_id)
    return MarksReplaceImpact(**counts)


@router.post(
    "/assessments/{assessment_id}/marks-uploads", response_model=MarksUploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and persist a marks workbook",
    description=(
        "Runs the existing marks-parsing pipeline on the uploaded Excel workbook "
        "and persists normalized per-student marks against this Assessment's "
        "already-persisted Questions. If a marks upload already exists, returns 409 "
        "unless replace=true is passed. When replacing, on validation success it "
        "deletes old marks, calculations, and reports in ONE transaction. "
        "409 \"Verify the question paper first.\" until the question paper is verified "
        "(a marks-only assessment: \"Verify the course policy first.\"), and while the "
        "marks are verified (locked). New or replaced marks start as DRAFT."
    ),
)
async def upload_marks(
    assessment_id: UUID,
    file: UploadFile = File(...),
    replace: bool = Query(False, description="Set to true to replace existing marks upload and dependent calculations/reports."),
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> MarksUploadResult:
    filename_lower = (file.filename or "").lower()
    if filename_lower.endswith(".xls") and not filename_lower.endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Old .xls format is not supported. Save the file as .xlsx and upload again.",
        )
    if not filename_lower.endswith(".xlsx"):
        raise UnsupportedFileTypeError("Only .xlsx files are accepted for Student Marks.")

    content = await read_upload_limited(file)
    marks_upload, validation = marks_upload_service.process_and_persist_marks_upload(
        db, user, assessment_id=assessment_id, content=content, filename=file.filename, replace=replace,
    )
    db.commit()
    db.refresh(marks_upload)
    return MarksUploadResult(marks_upload=_to_upload_read(marks_upload, db), validation=validation)


@router.get(
    "/assessments/{assessment_id}/marks-uploads", response_model=list[MarksUploadRead],
    summary="List an assessment's marks uploads", description="Every Marks Upload for this Assessment, most recent first.",
)
def list_marks_uploads(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[MarksUploadRead]:
    uploads = marks_upload_service.list_marks_uploads_for_assessment(db, user, assessment_id)
    return [_to_upload_read(u, db) for u in uploads]


@router.delete(
    "/marks-uploads/{marks_upload_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a marks upload",
    description=(
        "Deletes this upload and its own normalized StudentMark rows. Fails with 409 if an "
        "Attainment Calculation still references it — remove the calculation first — or while "
        "the assessment's marks are verified (locked)."
    ),
)
def delete_marks_upload(marks_upload_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    marks_upload_service.delete_marks_upload(db, user, marks_upload_id)
    db.commit()


# ── Marks verification (T2.4) ───────────────────────────────────────────────

@router.get(
    "/assessments/{assessment_id}/marks", response_model=MarksGrid,
    summary="The marks as students × questions",
    description="The latest marks upload, read-only, with a summary (students, questions, skipped rows, warnings).",
)
def get_marks_grid(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> MarksGrid:
    return marks_review_service.marks_grid(db, user, assessment_id)


@router.get(
    "/assessments/{assessment_id}/marks/validate", response_model=ValidationReport,
    summary="Check the marks before verifying them",
    description=(
        "Errors (block verifying): no marks upload, no student with marks, import errors. "
        "Warnings: import warnings, scorable questions without a marks column."
    ),
)
def validate_marks(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ValidationReport:
    return marks_review_service.validate_marks(db, user, assessment_id)


@router.post(
    "/assessments/{assessment_id}/marks/approve", response_model=AssessmentRead,
    summary="Mark the marks as verified",
    description=(
        "Runs `GET …/marks/validate` first: any error -> 409 with the list in `error.details.errors`. "
        "Verified marks are locked: replace, delete and a second verify answer 409 until an admin "
        "unlocks them. Owner or admin; anyone else 404. Audited as marks.verify."
    ),
)
def approve_marks(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    marks_review_service.approve_marks(db, user, assessment_id)
    db.commit()
    return assessment_service.get_assessment(db, user, assessment_id)


@router.get(
    "/assessments/{assessment_id}/marks/unlock-impact", response_model=UnlockImpact,
    summary="What unlocking the marks would delete (admin)",
    description="Admin only; anyone else 404. The calculations and reports of this assessment.",
)
def marks_unlock_impact(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> UnlockImpact:
    return UnlockImpact(**marks_review_service.unlock_impact(db, user, assessment_id))


@router.post(
    "/assessments/{assessment_id}/marks/unlock", response_model=AssessmentRead,
    summary="Unlock verified marks (admin)",
    description=(
        "Admin only; anyone else (the owner included) 404. Back to DRAFT; the assessment's "
        "calculations and reports are deleted in the same transaction. Audited as marks.unlock. "
        "Draft marks are returned unchanged."
    ),
)
def unlock_marks(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    marks_review_service.unlock_marks(db, user, assessment_id)
    db.commit()
    return assessment_service.get_assessment(db, user, assessment_id)
