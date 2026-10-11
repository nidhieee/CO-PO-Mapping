import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.question import QuestionRead, QuestionUploadResult
from services import question_service
from services.errors import AIExtractionError, ServiceError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

logger = logging.getLogger("attainx.api")
router = APIRouter(tags=["Questions"])


def _to_question_read(question) -> QuestionRead:
    data = QuestionRead.model_validate(question).model_dump()
    data["co_codes"] = [m.course_outcome.code for m in question.co_mappings if m.course_outcome]
    return QuestionRead(**data)


@router.post(
    "/assessments/{assessment_id}/questions", response_model=QuestionUploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and persist a Question Paper",
    description=(
        "Runs the existing QP extraction/AI-parsing/validation pipeline on the "
        "uploaded PDF, validates CO tags against `course_policy_id`'s persisted "
        "COs, and persists each Question plus its Question-CO mappings (a "
        "question may map to more than one CO). `course_policy_id` must belong "
        "to the same Class as this Assessment."
    ),
)
async def upload_questions(
    assessment_id: UUID,
    course_policy_id: UUID = Query(..., description="The Course Policy whose COs this QP's tags are validated against."),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> QuestionUploadResult:
    if not file.filename.lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only PDF files are accepted for a Question Paper.")

    content = await read_upload_limited(file)
    try:
        questions, validation = question_service.process_and_persist_questions(
            db, assessment_id=assessment_id, course_policy_id=course_policy_id,
            content=content, filename=file.filename,
        )
    except (ServiceError, HTTPException):
        raise
    except Exception as exc:
        logger.exception("Question Paper extraction failed for assessment %s", assessment_id)
        raise AIExtractionError("Question Paper extraction failed. Please check the document and try again.") from exc

    db.commit()
    questions = question_service.list_questions_for_assessment(db, assessment_id)
    return QuestionUploadResult(
        questions=[_to_question_read(q) for q in questions], validation=validation,
    )


@router.get(
    "/assessments/{assessment_id}/questions", response_model=list[QuestionRead],
    summary="List an assessment's questions",
    description="Every persisted Question for this Assessment, in source order, with its CO mappings.",
)
def list_questions(assessment_id: UUID, db: Session = Depends(get_db)) -> list[QuestionRead]:
    questions = question_service.list_questions_for_assessment(db, assessment_id)
    return [_to_question_read(q) for q in questions]
