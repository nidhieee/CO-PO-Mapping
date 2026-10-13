import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from routes.course_policies import DATABASE_UNAVAILABLE_MESSAGE
from schemas.assessment import AssessmentRead
from schemas.job import JobAccepted
from schemas.question import QuestionRead, QuestionReplaceImpact
from services import assessment_service, job_service, question_service
from services.errors import DatabaseUnavailableError, ServiceError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

logger = logging.getLogger("attainx.api")
router = APIRouter(tags=["Questions"])


def _to_question_read(question) -> QuestionRead:
    data = QuestionRead.model_validate(question).model_dump()
    data["co_codes"] = [m.course_outcome.code for m in question.co_mappings if m.course_outcome]
    return QuestionRead(**data)


@router.get(
    "/assessments/{assessment_id}/questions/replace-impact", response_model=QuestionReplaceImpact,
    summary="Get impact of replacing an assessment's Question Paper",
    description="Returns counts of all dependent entities (questions, mappings, marks uploads, student marks, calculations, reports) that would be permanently deleted.",
)
def get_question_replace_impact(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> QuestionReplaceImpact:
    counts = question_service.get_replace_impact(db, user, assessment_id)
    return QuestionReplaceImpact(**counts)


def _queue_question_paper(
    db: Session, user: User, assessment_id: UUID, course_policy_id: UUID, replace: bool,
    content: bytes, filename: str,
) -> UUID:
    job = job_service.enqueue_qp_job(
        db, user, assessment_id=assessment_id, course_policy_id=course_policy_id,
        replace=replace, content=content, filename=filename,
    )
    try:
        db.commit()
    except Exception:
        job_service.remove_temp_file(job.temp_file_path)
        raise
    return job.id


@router.post(
    "/assessments/{assessment_id}/questions", response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a Question Paper",
    description=(
        "Checks the request, stores the PDF in the temp folder and queues a background "
        "extraction job; answers 202 with its `job_id` (poll `GET /jobs/{job_id}`). "
        "If questions already exist, returns 409 unless `replace=true` is passed; 409 "
        "too if this assessment already has a queued or running Question Paper job; "
        "503 if the AI service is not running. The job runs the QP extraction pipeline, "
        "maps CO tags to the class's Course Policy COs and saves each Question plus its "
        "Question-CO mappings (a question may map to more than one CO). When replacing, "
        "on extraction success it wipes old questions, marks, calculations, and reports "
        "in ONE transaction. A failed job changes nothing."
    ),
)
async def upload_questions(
    assessment_id: UUID,
    course_policy_id: UUID = Query(..., description="The Course Policy whose COs this QP's tags are validated against."),
    replace: bool = Query(False, description="Set to true to replace existing question paper and all dependent data."),
    file: UploadFile = File(...),
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> JobAccepted:
    if not file.filename.lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only PDF files are accepted for a Question Paper.")

    content = await read_upload_limited(file)
    try:
        # Database and Ollama checks block: keep them off the event loop
        job_id = await run_in_threadpool(
            _queue_question_paper, db, user, assessment_id, course_policy_id, replace,
            content, file.filename,
        )
    except (ServiceError, HTTPException):
        raise
    except (OperationalError, DBAPIError) as exc:
        # The database's fault, not the document's: say so (T1.2)
        logger.exception("Database error during Question Paper upload for assessment %s", assessment_id)
        db.rollback()
        raise DatabaseUnavailableError(DATABASE_UNAVAILABLE_MESSAGE) from exc
    return JobAccepted(job_id=job_id)


@router.get(
    "/assessments/{assessment_id}/questions", response_model=list[QuestionRead],
    summary="List an assessment's questions",
    description="Every persisted Question for this Assessment, in source order, with its CO mappings.",
)
def list_questions(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[QuestionRead]:
    questions = question_service.list_questions_for_assessment(db, user, assessment_id)
    return [_to_question_read(q) for q in questions]


@router.delete(
    "/assessments/{assessment_id}/questions", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an assessment's questions",
    description="Deletes all questions for this Assessment. Fails with 409 if marks or calculations reference them.",
)
def delete_questions(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    question_service.delete_questions_for_assessment(db, user, assessment_id)
    db.commit()


@router.post(
    "/assessments/{assessment_id}/questions/approve", response_model=AssessmentRead,
    summary="Mark an assessment's question paper as verified",
    description="Sets qp_review_status to APPROVED and records who verified it and when. 409 if there is no question paper. Owner or admin only; anyone else gets 404.",
)
def approve_questions(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    question_service.approve_questions(db, user, assessment_id)
    db.commit()
    return assessment_service.get_assessment(db, user, assessment_id)


@router.post(
    "/assessments/{assessment_id}/questions/reopen", response_model=AssessmentRead,
    summary="Reopen a verified question paper",
    description="Sets qp_review_status back to DRAFT and clears the reviewer. Owner or admin only; anyone else gets 404.",
)
def reopen_questions(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    question_service.reopen_questions(db, user, assessment_id)
    db.commit()
    return assessment_service.get_assessment(db, user, assessment_id)
