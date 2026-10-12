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
from schemas.marks import MarksReplaceImpact, MarksUploadRead, MarksUploadResult
from services import marks_upload_service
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
        "deletes old marks, calculations, and reports in ONE transaction."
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
    description="Deletes this upload and its own normalized StudentMark rows. Fails with 409 if an Attainment Calculation still references it — remove the calculation first.",
)
def delete_marks_upload(marks_upload_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    marks_upload_service.delete_marks_upload(db, user, marks_upload_id)
    db.commit()
