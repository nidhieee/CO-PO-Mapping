"""Marks Upload endpoints.

Uploaded marks are immutable: there is no endpoint to edit an individual
mark. Correcting a mistake is DELETE (removes exactly this upload's own
StudentMark rows) followed by a fresh POST with the corrected file.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.marks import MarksUploadRead, MarksUploadResult
from services import marks_upload_service
from services.errors import AIExtractionError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

router = APIRouter(tags=["Marks"])


def _to_upload_read(upload, db: Session) -> MarksUploadRead:
    data = MarksUploadRead.model_validate(upload).model_dump()
    data["student_count"] = marks_upload_service.count_students_for_upload(db, upload.id)
    return MarksUploadRead(**data)


@router.post(
    "/assessments/{assessment_id}/marks-uploads", response_model=MarksUploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and persist a marks workbook",
    description=(
        "Runs the existing marks-parsing pipeline on the uploaded Excel workbook "
        "and persists normalized per-student marks against this Assessment's "
        "already-persisted Questions. Requires a recognizable student-identifier "
        "column (e.g. 'SAP ID', 'Roll No') in every sheet with question columns. "
        "A missing mark is stored as NULL, never as 0. The upload is immutable "
        "once created — to correct it, DELETE this upload and re-upload."
    ),
)
async def upload_marks(
    assessment_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db)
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
        db, assessment_id=assessment_id, content=content, filename=file.filename,
    )
    db.commit()
    db.refresh(marks_upload)
    return MarksUploadResult(marks_upload=_to_upload_read(marks_upload, db), validation=validation)


@router.get(
    "/assessments/{assessment_id}/marks-uploads", response_model=list[MarksUploadRead],
    summary="List an assessment's marks uploads", description="Every Marks Upload for this Assessment, most recent first.",
)
def list_marks_uploads(assessment_id: UUID, db: Session = Depends(get_db)) -> list[MarksUploadRead]:
    uploads = marks_upload_service.list_marks_uploads_for_assessment(db, assessment_id)
    return [_to_upload_read(u, db) for u in uploads]


@router.delete(
    "/marks-uploads/{marks_upload_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a marks upload",
    description="Deletes this upload and its own normalized StudentMark rows. Fails with 409 if an Attainment Calculation still references it — remove the calculation first.",
)
def delete_marks_upload(marks_upload_id: UUID, db: Session = Depends(get_db)) -> None:
    marks_upload_service.delete_marks_upload(db, marks_upload_id)
    db.commit()
