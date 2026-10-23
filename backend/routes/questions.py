import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from routes.course_policies import DATABASE_UNAVAILABLE_MESSAGE
from schemas.assessment import AssessmentRead
from schemas.job import JobAccepted
from schemas.common import UnlockImpact, ValidationReport
from schemas.question import (
    QuestionCOTags,
    QuestionCreate,
    QuestionGroupCreate,
    QuestionGroupRead,
    QuestionGroupSuggestion,
    QuestionGroupUpdate,
    QuestionRead,
    QuestionMove,
    QuestionSetCOTags,
    QuestionSetsRead,
    QuestionReorder,
    QuestionReplaceImpact,
    QuestionUpdate,
)
from services import assessment_service, job_service, question_service, upload_security
from services import db_errors
from services import question_edit_service as qp_edit
from services.errors import DatabaseUnavailableError, ServiceError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

logger = logging.getLogger("attainx.api")
router = APIRouter(tags=["Questions"])


def _to_question_read(question) -> QuestionRead:
    data = QuestionRead.model_validate(question).model_dump()
    data["co_codes"] = [m.course_outcome.code for m in question.co_mappings if m.course_outcome]
    data["co_ids"] = [m.co_id for m in question.co_mappings if m.course_outcome]
    return QuestionRead(**data)


# ── Set A / B papers (M2.5, DEC-110) ───────────────────────────────────────

def _queue_question_set(db: Session, user: User, assessment_id: UUID, content: bytes, filename: str) -> UUID:
    job = job_service.enqueue_qp_set_job(db, user, assessment_id=assessment_id, content=content, filename=filename)
    try:
        db.commit()
    except Exception:
        job_service.remove_temp_file(job.temp_file_path)
        raise
    return job.id


@router.post(
    "/assessments/{assessment_id}/question-sets", response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Add another set (A / B) of the question paper",
    description=(
        "Queues a qp_extract job in mode add_set (poll `GET /jobs/{job_id}`): the PDF's set(s) are "
        "extracted and saved to the assessment's `qp_sets` for comparison; the questions are not "
        "touched. The set label comes from the PDF (\"Set B\") or the file name (\"_B\"), else the next "
        "free letter. Same checks as a question paper upload: 409 while the paper is verified or a job "
        "is running, 409 without a question paper yet, 503 if the AI service is not running."
    ),
)
async def upload_question_set(
    assessment_id: UUID, file: UploadFile = File(...),
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> JobAccepted:
    upload_security.check_upload_rate_limit(user.id)
    if not (file.filename or "").lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only PDF files are accepted.")
    content = await read_upload_limited(file)
    upload_security.validate_pdf_upload(content)
    clean_filename = upload_security.sanitize_filename(file.filename)
    try:
        job_id = await run_in_threadpool(_queue_question_set, db, user, assessment_id, content, clean_filename)
    except (ServiceError, HTTPException):
        raise
    except DBAPIError as exc:
        db.rollback()
        if not db_errors.is_connection_error(exc):
            raise
        logger.exception("Database unavailable during a question set upload for assessment %s", assessment_id)
        raise DatabaseUnavailableError(DATABASE_UNAVAILABLE_MESSAGE) from exc
    return JobAccepted(job_id=job_id)


@router.get(
    "/assessments/{assessment_id}/question-sets", response_model=QuestionSetsRead,
    summary="The question paper's sets and how they compare",
    description=(
        "`sets`: the primary (its questions are the paper) and each other set; `comparisons`: per other "
        "set, structure `errors` (block verifying, QP_SET_STRUCTURE), CO differences as `notes` "
        "(information: each student is scored with their own set's COs, M2.5b) "
        "and one row per question number with each set's marks and COs."
    ),
)
def get_question_sets(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> QuestionSetsRead:
    return question_service.question_sets(db, user, assessment_id)


@router.put(
    "/assessments/{assessment_id}/question-sets/{label}/co-tags", response_model=QuestionSetsRead,
    summary="Set one question's COs in another set",
    description=(
        "A non-primary set only (M2.5b): each student is scored with their own set's COs. `co_codes` are "
        "codes of the class's course policy COs (else 422); 409 while the paper is verified; 404 for an unknown "
        "set or question. Returns the sets and their comparison."
    ),
)
def set_question_set_co_tags(
    assessment_id: UUID, label: str, body: QuestionSetCOTags,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> QuestionSetsRead:
    question_service.set_question_set_co_tags(db, user, assessment_id, label, body.question_no, body.co_codes)
    db.commit()
    return question_service.question_sets(db, user, assessment_id)


@router.delete(
    "/assessments/{assessment_id}/question-sets/{label}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a set of the question paper",
    description="A non-primary set only (422 for the primary, 404 for an unknown label); 409 while verified.",
)
def delete_question_set(
    assessment_id: UUID, label: str, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> None:
    question_service.remove_question_set(db, user, assessment_id, label)
    db.commit()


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
        "too if this assessment already has a queued or running Question Paper job, or while "
        "its question paper is verified (locked until an admin unlocks it; checked again when "
        "the job saves); "
        "503 if the AI service is not running. The job runs the QP extraction pipeline, "
        "409 \"Verify the course policy first.\" until the class's course policy is verified "
        "(checked again when the job saves). "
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
    upload_security.check_upload_rate_limit(user.id)
    if not (file.filename or "").lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only PDF files are accepted.")

    content = await read_upload_limited(file)
    upload_security.validate_pdf_upload(content)
    clean_filename = upload_security.sanitize_filename(file.filename)

    try:
        # Database and Ollama checks block: keep them off the event loop
        job_id = await run_in_threadpool(
            _queue_question_paper, db, user, assessment_id, course_policy_id, replace,
            content, clean_filename,
        )
    except (ServiceError, HTTPException):
        raise
    except DBAPIError as exc:
        db.rollback()
        # Only a connection problem is "unavailable" (NEW-23); a missing column
        # (migration not applied) or another statement error is a server error
        if not db_errors.is_connection_error(exc):
            raise
        # The database's fault, not the document's: say so (T1.2)
        logger.exception("Database unavailable during Question Paper upload for assessment %s", assessment_id)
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
    description=(
        "Runs `GET /assessments/{id}/questions/validate` first: any blocking error -> 409 with "
        "the list in `error.details.errors` (warnings do not block); 409 too if there is no "
        "question paper. Then sets qp_review_status to APPROVED and records who verified it and "
        "when. A verified paper is locked: every question / group edit, replace, delete and a "
        "second verify answer 409 until an admin unlocks it. Owner or admin only; anyone else gets 404."
    ),
)
def approve_questions(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    question_service.approve_questions(db, user, assessment_id)
    db.commit()
    return assessment_service.get_assessment(db, user, assessment_id)


@router.post(
    "/assessments/{assessment_id}/questions/reopen", response_model=AssessmentRead, deprecated=True,
    summary="Reopen a verified question paper (removed)",
    description=(
        "Faculty can no longer reopen a verified question paper (T2.3): 409 for a verified one "
        "(an admin uses `POST /assessments/{id}/questions/unlock`); a draft one is returned unchanged."
    ),
)
def reopen_questions(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    question_service.reopen_questions(db, user, assessment_id)
    return assessment_service.get_assessment(db, user, assessment_id)


@router.get(
    "/assessments/{assessment_id}/questions/unlock-impact", response_model=UnlockImpact,
    summary="What unlocking the question paper would delete (admin)",
    description="Admin only; anyone else 404. The calculations and reports of this assessment.",
)
def questions_unlock_impact(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> UnlockImpact:
    return UnlockImpact(**question_service.unlock_impact(db, user, assessment_id))


@router.post(
    "/assessments/{assessment_id}/questions/unlock", response_model=AssessmentRead,
    summary="Unlock a verified question paper (admin)",
    description=(
        "Admin only; anyone else (the owner included) gets 404. Sets qp_review_status back to "
        "DRAFT and clears who verified it and when, so the questions and optional groups can be "
        "edited, the paper replaced and verified again; the assessment's calculations and "
        "reports are deleted in the same transaction (T2.4). Audited as qp.unlock. A draft "
        "paper is returned unchanged."
    ),
)
def unlock_questions(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    question_service.unlock_questions(db, user, assessment_id)
    db.commit()
    return assessment_service.get_assessment(db, user, assessment_id)


# ── Review edits (T2.1) ─────────────────────────────────────────────────────
# Owner or admin only; anyone else 404. A verified (APPROVED) question paper
# is locked: every write answers 409 (T2.3). Every write is audited (qp.edit).
# Last save wins.

@router.post(
    "/assessments/{assessment_id}/questions/manual", response_model=QuestionRead,
    status_code=status.HTTP_201_CREATED, summary="Add a question by hand",
    description=(
        "Adds one question (the upload is `POST /assessments/{id}/questions`). 409 if the "
        "question number is already used, or while marks or a calculation exist for the assessment."
    ),
)
def create_question(
    assessment_id: UUID, body: QuestionCreate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> QuestionRead:
    question = qp_edit.create_question(db, user, assessment_id, body.model_dump())
    db.commit()
    return _to_question_read(question)


@router.post(
    "/assessments/{assessment_id}/questions/{question_id}/move", response_model=list[QuestionRead],
    summary="Move a question up or down (swap numbers)",
    description=(
        "Swaps the question's number with its previous (`up`) or next (`down`) sibling's (same parent), "
        "sub-parts renamed with it: moving Q3 up makes Q3 -> Q2 and Q2 -> Q3 (Q3(a) -> Q2(a)). Marks, "
        "CO tags and optional groups stay with the question. 409 while the question paper is verified, "
        "422 when there is no sibling that way. Returns the paper in question-number order (NEW-19)."
    ),
)
def move_question(
    assessment_id: UUID, question_id: UUID, body: QuestionMove,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[QuestionRead]:
    qp_edit.move_question(db, user, assessment_id, question_id, body.direction)
    db.commit()
    return [_to_question_read(q) for q in qp_edit.list_questions(db, user, assessment_id)]


@router.put(
    "/assessments/{assessment_id}/questions/reorder", response_model=list[QuestionRead],
    summary="Reorder the questions (old clients)",
    description=(
        "`question_ids` lists every question of the paper exactly once (else 422). Questions are "
        "always listed in question-number order (NEW-19), so this only sets the stored order; the "
        "arrows use `POST …/questions/{id}/move`, which swaps numbers."
    ),
)
def reorder_questions(
    assessment_id: UUID, body: QuestionReorder,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[QuestionRead]:
    qp_edit.reorder_questions(db, user, assessment_id, body.question_ids)
    db.commit()
    return [_to_question_read(q) for q in qp_edit.list_questions(db, user, assessment_id)]


@router.get(
    "/assessments/{assessment_id}/questions/validate", response_model=ValidationReport,
    summary="Check a question paper before verifying it",
    description=(
        "Blocking `errors` and non-blocking `warnings`, each {code, message, ref}; the Phase 2 "
        "validation rules in docs/PLAN.md. The paper's total is the compulsory marks plus the "
        "best `choose_count` questions of each optional group."
    ),
)
def validate_questions(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> ValidationReport:
    return qp_edit.validate(db, user, assessment_id)


@router.patch(
    "/assessments/{assessment_id}/questions/{question_id}", response_model=QuestionRead,
    summary="Edit a question",
    description=(
        "Changes only the fields sent. 409 if the new number is already used, or for a marks "
        "change while marks or a calculation exist; 422 for a parent outside the paper or a loop."
    ),
)
def update_question(
    assessment_id: UUID, question_id: UUID, body: QuestionUpdate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> QuestionRead:
    question = qp_edit.update_question(
        db, user, assessment_id, question_id, body.model_dump(exclude_unset=True)
    )
    db.commit()
    return _to_question_read(question)


@router.delete(
    "/assessments/{assessment_id}/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a question",
    description="Deletes one question and its CO tags; its sub-parts become top-level. 409 while marks or a calculation exist.",
)
def delete_question(
    assessment_id: UUID, question_id: UUID,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> None:
    qp_edit.delete_question(db, user, assessment_id, question_id)
    db.commit()


@router.put(
    "/assessments/{assessment_id}/questions/{question_id}/co-tags", response_model=QuestionRead,
    summary="Set a question's COs",
    description=(
        "Replaces the question's CO tags; each must be a CO of the class's course policy (else 422). "
        "[] clears. A question with sub-parts is scored through them and takes no CO (422)."
    ),
)
def set_question_co_tags(
    assessment_id: UUID, question_id: UUID, body: QuestionCOTags,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> QuestionRead:
    question = qp_edit.set_co_tags(db, user, assessment_id, question_id, body.co_ids)
    db.commit()
    return _to_question_read(question)


@router.get(
    "/assessments/{assessment_id}/question-groups", response_model=list[QuestionGroupRead],
    summary="List the optional question groups",
)
def list_question_groups(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[QuestionGroupRead]:
    return qp_edit.list_groups(db, user, assessment_id)


@router.get(
    "/assessments/{assessment_id}/question-groups/suggestions", response_model=list[QuestionGroupSuggestion],
    summary="Optional groups suggested by the extraction",
    description=(
        "Top-level questions (never sub-parts) that share an extracted choice label (their own "
        "`choice_group`, or the one all their sub-parts share), at least two per suggestion, each "
        "set once, none already in a group, with the label a group of those questions gets. Nothing "
        "is created: the teacher confirms one by posting it as a group with its `choose_count`."
    ),
)
def suggest_question_groups(
    assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[QuestionGroupSuggestion]:
    return qp_edit.suggest_groups(db, user, assessment_id)


@router.post(
    "/assessments/{assessment_id}/question-groups", response_model=QuestionGroupRead,
    status_code=status.HTTP_201_CREATED, summary="Add an optional question group",
    description=(
        "\"Attempt `choose_count` of these questions\". Needs at least 2 top-level questions of this "
        "paper (a sub-part -> 422) and 1 <= choose_count <= questions - 1 (else 422); 409 if a question "
        "is already in another group. The label is worked out from the questions in number order "
        "(\"Q2–Q4\" when consecutive, else \"Q2, Q4\"); a `label` sent is ignored (NEW-11)."
    ),
)
def create_question_group(
    assessment_id: UUID, body: QuestionGroupCreate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> QuestionGroupRead:
    group = qp_edit.create_group(db, user, assessment_id, body.model_dump())
    db.commit()
    return group


@router.patch(
    "/assessments/{assessment_id}/question-groups/{group_id}", response_model=QuestionGroupRead,
    summary="Edit an optional question group",
    description=(
        "Changes choose_count and/or the member list (`question_ids` replaces it); same rules as adding. "
        "The label follows the members (a `label` sent is ignored, NEW-11)."
    ),
)
def update_question_group(
    assessment_id: UUID, group_id: UUID, body: QuestionGroupUpdate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> QuestionGroupRead:
    group = qp_edit.update_group(db, user, assessment_id, group_id, body.model_dump(exclude_unset=True))
    db.commit()
    return group


@router.delete(
    "/assessments/{assessment_id}/question-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an optional question group",
    description="Its questions stay and become compulsory.",
)
def delete_question_group(
    assessment_id: UUID, group_id: UUID,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> None:
    qp_edit.delete_group(db, user, assessment_id, group_id)
    db.commit()
