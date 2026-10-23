"""Marks Upload endpoints.

Marks come in only through the AttainX marks template (T3.2/T3.3): GET
…/marks-template.xlsx, fill it in, POST …/marks-uploads?dry_run=true to
check it, then ?dry_run=false to save it.

Uploaded marks are immutable: there is no endpoint to edit an individual
mark. Correcting a mistake is DELETE (removes exactly this upload's own
StudentMark rows) followed by a fresh POST with the corrected file.
"""

from uuid import UUID

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.assessment import AssessmentRead
from schemas.common import UnlockImpact, ValidationReport
from schemas.marks import (
    MarksCellEdit, MarksGrid, MarksReplaceImpact, MarksStudentCreate, MarksStudentUpdate, MarksUploadRead,
    MarksUploadResult,
)
from services import (
    assessment_service, marks_edit_service, marks_review_service, marks_template_service, marks_upload_service,
    upload_security,
)
from services.errors import AIExtractionError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

router = APIRouter(tags=["Marks"])

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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


@router.get(
    "/assessments/{assessment_id}/marks-template.xlsx",
    summary="Download the marks template",
    description=(
        "The AttainX marks template for this assessment: header block, one column per scorable "
        "(leaf) question of the verified question paper in paper order with its max marks and CO "
        "(marks-only assessments: one \"Marks\" column), 200 blank student rows, a locked Final "
        "formula and a signed hidden _meta sheet. Owner or admin (others 404). 409 \"Verify the "
        "question paper first.\" (marks-only: \"Verify the course policy first.\")."
    ),
    response_class=Response,
    responses={200: {"content": {XLSX_MIME: {}}}},
)
def download_marks_template(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> Response:
    content, filename = marks_template_service.build_marks_template(db, user, assessment_id)
    return Response(
        content=content, media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/assessments/{assessment_id}/marks-uploads", response_model=MarksUploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Check (dry run) or save a filled-in marks template",
    description=(
        "Only the AttainX template for this assessment is accepted (422 otherwise: not the "
        "template, changed / damaged, another assessment's, or made before the question paper "
        "was last verified). Every row is checked and every problem reported with its cell. "
        "dry_run=true answers 200 with the preview (students found, new vs existing, per-question "
        "attempted counts, errors, warnings) and saves nothing. dry_run=false saves students "
        "(keyed by SAP ID within the class) and marks in ONE transaction (201); any error -> 422 "
        "with the list in error.details.errors. A second upload needs replace=true (409 otherwise), "
        "which deletes the old marks, calculations and reports in the same transaction. "
        "409 \"Verify the question paper first.\" (marks-only: the course policy) and while the "
        "marks are verified (locked). New or replaced marks start as DRAFT."
    ),
)
async def upload_marks(
    assessment_id: UUID,
    response: Response,
    file: UploadFile = File(...),
    dry_run: bool = Query(False, description="true: check the file and return the preview; nothing is saved."),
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
        raise UnsupportedFileTypeError("Only .xlsx files are accepted.")

    assessment_service.get_assessment(db, user, assessment_id)
    upload_security.check_upload_rate_limit(user.id)

    content = await read_upload_limited(file)
    upload_security.validate_xlsx_upload(content)
    clean_filename = upload_security.sanitize_filename(file.filename)

    result = marks_template_service.upload_marks_template(
        db, user, assessment_id=assessment_id, content=content, filename=clean_filename,
        dry_run=dry_run, replace=replace,
    )
    if dry_run:
        # Nothing was written
        response.status_code = status.HTTP_200_OK
        return MarksUploadResult(marks_upload=None, validation=result["preview"])
    db.commit()
    marks_upload = result["marks_upload"]
    db.refresh(marks_upload)
    return MarksUploadResult(marks_upload=_to_upload_read(marks_upload, db), validation=result["preview"])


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


# ── Correcting marks before verification (T3.4, DEC-83) ─────────────────────

_EDIT_RULES = (
    "Owner or admin (others 404); 409 while the marks are verified (locked) or before any marks are "
    "uploaded. Answers the updated grid."
)


@router.patch(
    "/assessments/{assessment_id}/marks/cells", response_model=MarksGrid,
    summary="Correct marks cells",
    description=(
        "A list of {student_id, question_id, value}: value is a number from 0 to the question's max, "
        "\"AB\" (absent) or null (blank; counted by the attempt rule at Generate, M2.3c). Every cell is checked; any problem -> 422 with "
        "the list in error.details.errors (e.g. \"SAP 70322300123 · Q2(a): 3 is more than 1.5\") and "
        "nothing is saved. Audited as marks.edit (counts only). " + _EDIT_RULES
    ),
)
def edit_marks_cells(
    assessment_id: UUID, cells: list[MarksCellEdit] = Body(...),
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> MarksGrid:
    marks_edit_service.edit_cells(db, user, assessment_id, [c.model_dump() for c in cells])
    db.commit()
    return marks_review_service.marks_grid(db, user, assessment_id)


@router.patch(
    "/assessments/{assessment_id}/students/{student_id}", response_model=MarksGrid,
    summary="Correct a student's roll no, name or set",
    description=(
        "Only a student in this assessment's marks (else 404). set_label: one of the paper's sets when it has "
        "several (422 otherwise, M2.5b). Audited as marks.edit (field names only). " + _EDIT_RULES
    ),
)
def edit_marks_student(
    assessment_id: UUID, student_id: UUID, body: MarksStudentUpdate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> MarksGrid:
    marks_edit_service.update_student(db, user, assessment_id, student_id, body.model_dump(exclude_unset=True))
    db.commit()
    return marks_review_service.marks_grid(db, user, assessment_id)


@router.post(
    "/assessments/{assessment_id}/marks/students", response_model=MarksGrid, status_code=status.HTTP_201_CREATED,
    summary="Add a student missing from the marks",
    description=(
        "SAP ID (digits, 422 otherwise), roll no, name; the set when the paper has several (M2.5b). "
        "The SAP ID is unique in the class: a student of the "
        "class with it is reused; 409 if they are already in these marks. Every column starts blank. "
        "Audited as marks.student_add (ids only). " + _EDIT_RULES
    ),
)
def add_marks_student(
    assessment_id: UUID, body: MarksStudentCreate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> MarksGrid:
    marks_edit_service.add_student(db, user, assessment_id, body.model_dump())
    db.commit()
    return marks_review_service.marks_grid(db, user, assessment_id)


@router.delete(
    "/assessments/{assessment_id}/marks/students/{student_id}", response_model=MarksGrid,
    summary="Remove a student from the marks",
    description=(
        "Deletes that student's marks for this assessment only; the student stays in the class. "
        "Audited as marks.student_remove (counts only). " + _EDIT_RULES
    ),
)
def remove_marks_student(
    assessment_id: UUID, student_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> MarksGrid:
    marks_edit_service.remove_student(db, user, assessment_id, student_id)
    db.commit()
    return marks_review_service.marks_grid(db, user, assessment_id)
