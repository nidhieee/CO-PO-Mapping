"""Question persistence — integrates the existing QP extraction pipeline
(modules/qp/qp_service.process_qp) with the database.

Pipeline (unchanged): PDF bytes -> extract_pdf_text -> parse_qp_ai ->
validate_qp. This module only adds persistence.

Question -> CO mapping is many-to-many (QuestionCOMapping), matching
qp_schema.QuestionRecord.co_ids being a List[str] — a question tagged
with multiple COs persists a mapping row per CO, never collapsed to one.

`questions.max_marks` is NOT NULL in the database (a real constraint,
not something this task may loosen). qp_schema allows `marks: Optional[
float] = None` for a question whose marks genuinely couldn't be
determined from the source text. Such questions are not persisted (there
is no honest value to put in a NOT NULL column) — they are reported back
to the caller under `validation["unpersisted_questions"]` instead of
being silently dropped; the existing qp_validator.py already flags
"Marks missing" for them independently.

`questions.parent_question_id` (hierarchy) is left unset by this phase:
qp_parser_ai's final QuestionRecord output does not expose an explicit
parent link (only the source's own `question_no` string, e.g. "Q1(a)"),
so populating parent_question_id here would mean guessing a hierarchy
that isn't "actually represented" in the pipeline's output — the column
exists and is ready once/if the QP pipeline is extended to expose it.
"""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from models import Assessment, CoursePolicy, Document, Question, QuestionCOMapping, User
from models.course_policy import REVIEW_APPROVED, REVIEW_DRAFT
from modules.qp.qp_service import process_qp
from services import audit, llm_health, provenance
from services.assessment_service import get_assessment
from services.course_policy_service import get_course_policy
from services.errors import NotFoundError, OwnershipMismatchError
from services.file_utils import guess_mime_type, sha256_hex


def check_question_upload(
    db: Session, user: User, *, assessment_id: UUID, course_policy_id: UUID, replace: bool
) -> tuple[Assessment, CoursePolicy, int]:
    """The rules a Question Paper upload must pass before anything is
    extracted or saved. Returns (assessment, course policy, number of
    questions the assessment already has).

    Raises ConflictError if the assessment already has questions and
    `replace` is False, and OwnershipMismatchError if the Course Policy
    doesn't belong to the same Class as the Assessment — the two must
    describe the same academic context.
    """
    from services.errors import ConflictError

    assessment = get_assessment(db, user, assessment_id)
    course_policy = get_course_policy(db, user, course_policy_id)
    if course_policy.class_id != assessment.class_id:
        raise OwnershipMismatchError(
            "The Course Policy does not belong to the same Class as this Assessment."
        )

    existing_count = db.scalar(
        select(func.count(Question.id)).where(Question.assessment_id == assessment_id)
    ) or 0
    if existing_count > 0 and not replace:
        raise ConflictError(
            "This assessment already has a question paper. Replace it instead."
        )

    return assessment, course_policy, existing_count


def validated_cos_of(course_policy: CoursePolicy) -> list[dict]:
    """The Course Policy's COs in the shape the QP pipeline validates tags against."""
    return [
        {"id": co.code, "description": co.description} for co in course_policy.course_outcomes
    ]


def extract_questions(
    content: bytes, filename: str, validated_cos: list[dict], progress=None
) -> dict:
    """Runs the QP pipeline on the file. Touches no database, so the worker
    calls it without holding a session (T1.3). Raises if extraction fails.

    Returns {"parsed_data", "validation"} for `persist_questions`.
    `progress`, if given, is called with the name of each step as it starts.
    """
    # Ollama down or model missing -> 503 before anything is extracted or changed
    llm_health.require_llm()

    result = process_qp(content, filename, validated_cos=validated_cos, progress=progress)
    return {
        "parsed_data": result.get("parsed_data") or {},
        "validation": result.get("validation") or {},
    }


def process_and_persist_questions(
    db: Session,
    user: User,
    *,
    assessment_id: UUID,
    course_policy_id: UUID,
    content: bytes,
    filename: str,
    replace: bool = False,
) -> tuple[list[Question], dict]:
    """Checks, then extraction, then `persist_questions`: a failed
    extraction raises before anything in the database changes."""
    _, course_policy, _ = check_question_upload(
        db, user, assessment_id=assessment_id, course_policy_id=course_policy_id, replace=replace
    )
    extraction = extract_questions(content, filename, validated_cos_of(course_policy))
    return persist_questions(
        db, user, assessment_id=assessment_id, course_policy_id=course_policy_id,
        content=content, filename=filename, replace=replace, extraction=extraction,
    )


def persist_questions(
    db: Session,
    user: User,
    *,
    assessment_id: UUID,
    course_policy_id: UUID,
    content: bytes,
    filename: str,
    replace: bool = False,
    extraction: dict,
) -> tuple[list[Question], dict]:
    """Saves extracted questions (`extraction` from `extract_questions`)
    for `assessment_id`, mapping CO tags to `course_policy_id`'s COs.

    If the assessment already has questions and `replace` is True, wipes
    the old questions, marks, calculations and reports first — all in the
    caller's ONE transaction.
    """
    assessment, course_policy, existing_count = check_question_upload(
        db, user, assessment_id=assessment_id, course_policy_id=course_policy_id, replace=replace
    )
    qp_parsed = extraction["parsed_data"]
    validation = extraction["validation"]

    # For the audit entry: what a replace takes with it
    replacing = replace and existing_count > 0
    deleted = get_replace_impact(db, user, assessment_id) if replacing else {}

    if replace and existing_count > 0:
        _wipe_assessment_questions_and_dependents(db, assessment_id)

    document = Document(
        class_id=assessment.class_id,
        document_type="QUESTION_PAPER",
        file_name=filename,
        mime_type=guess_mime_type(filename),
        file_size=len(content),
        sha256_hash=sha256_hex(content),
    )
    db.add(document)
    db.flush()

    co_by_code = {co.code: co for co in course_policy.course_outcomes}

    persisted: list[Question] = []
    unpersisted_no_marks: list[str] = []
    unmapped_co_tags: list[str] = []

    for i, q in enumerate(qp_parsed.get("questions") or []):
        marks = q.get("marks")
        if marks is None:
            unpersisted_no_marks.append(q.get("question_no", f"#{i}"))
            continue

        question = Question(
            assessment_id=assessment_id,
            class_id=assessment.class_id,
            question_no=q.get("question_no", ""),
            question_text=q.get("text"),
            max_marks=marks,
            section=q.get("section"),
            is_compulsory=q.get("is_compulsory"),
            choice_group=q.get("choice_group"),
            display_order=i,
            raw_data=q,
            provenance=provenance.for_question(q),
        )
        db.add(question)
        db.flush()
        persisted.append(question)

        for co_code in q.get("co_ids") or []:
            co_row = co_by_code.get(co_code)
            if co_row is None:
                unmapped_co_tags.append(f"{q.get('question_no')} -> {co_code}")
                continue
            db.add(QuestionCOMapping(
                question_id=question.id, co_id=co_row.id, class_id=assessment.class_id,
            ))

    # A new or replaced question paper has not been verified by anyone yet
    _reset_qp_review(assessment)
    db.flush()

    count = f"{len(persisted)} question{'' if len(persisted) == 1 else 's'}"
    if replacing:
        taken = audit.counts_text(deleted, _QP_DELETED_LABELS)
        summary = f"Replaced question paper ({count})" + (f" — deleted {taken}" if taken else "")
    else:
        summary = f"Extracted question paper — {count}"
    audit.record(
        db, user, "qp.replace" if replacing else "qp.extract", assessment,
        before={"deleted": deleted} if replacing else None,
        after={
            "file_name": filename, "question_count": len(persisted),
            "question_ids": [q.id for q in persisted],
            "questions_without_marks": len(unpersisted_no_marks),
        },
        summary=summary,
    )

    if unpersisted_no_marks or unmapped_co_tags:
        validation = {
            **validation,
            "unpersisted_questions": unpersisted_no_marks,
            "unmapped_co_tags": unmapped_co_tags,
        }

    return persisted, validation


_QP_DELETED_LABELS = {
    "questions": "questions", "marks_uploads": "marks uploads", "student_marks": "student marks",
    "calculations": "calculations", "reports": "reports",
}


def _reset_qp_review(assessment: Assessment) -> None:
    assessment.qp_review_status = REVIEW_DRAFT
    assessment.qp_reviewed_by = None
    assessment.qp_reviewed_at = None


def approve_questions(db: Session, user: User, assessment_id: UUID) -> Assessment:
    """Marks an assessment's question paper as verified by `user` (the
    owner or an admin). Flushes only — the caller owns the transaction."""
    from services.errors import ConflictError

    assessment = get_assessment(db, user, assessment_id)
    has_questions = db.scalar(
        select(Question.id).where(Question.assessment_id == assessment_id).limit(1)
    ) is not None
    if not has_questions:
        raise ConflictError("This assessment has no question paper to verify yet.")
    was = assessment.qp_review_status
    assessment.qp_review_status = REVIEW_APPROVED
    assessment.qp_reviewed_by = user.id
    assessment.qp_reviewed_at = datetime.now(timezone.utc)
    db.flush()
    audit.record(
        db, user, "qp.verify", assessment,
        before={"qp_review_status": was}, after={"qp_review_status": REVIEW_APPROVED},
        summary=f"Marked the question paper of {assessment.name} as verified",
    )
    return assessment


def reopen_questions(db: Session, user: User, assessment_id: UUID) -> Assessment:
    """Puts an assessment's question paper back to DRAFT and clears who
    verified it."""
    assessment = get_assessment(db, user, assessment_id)
    was = assessment.qp_review_status
    _reset_qp_review(assessment)
    db.flush()
    audit.record(
        db, user, "qp.reopen", assessment,
        before={"qp_review_status": was}, after={"qp_review_status": REVIEW_DRAFT},
        summary=f"Reopened the question paper of {assessment.name} (not verified)",
    )
    return assessment


def get_replace_impact(db: Session, user: User, assessment_id: UUID) -> dict[str, int]:
    """Returns counts of all questions, marks, calculations, and reports that
    would be deleted if this assessment's questions are replaced."""
    from sqlalchemy import func
    from models import AttainmentCalculation, MarksUpload, QuestionCOMapping, Report, StudentMark

    get_assessment(db, user, assessment_id)

    questions = db.scalar(
        select(func.count(Question.id)).where(Question.assessment_id == assessment_id)
    ) or 0

    question_co_mappings = db.scalar(
        select(func.count(QuestionCOMapping.id))
        .join(Question, QuestionCOMapping.question_id == Question.id)
        .where(Question.assessment_id == assessment_id)
    ) or 0

    marks_uploads = db.scalar(
        select(func.count(MarksUpload.id)).where(MarksUpload.assessment_id == assessment_id)
    ) or 0

    student_marks = db.scalar(
        select(func.count(StudentMark.id)).where(StudentMark.assessment_id == assessment_id)
    ) or 0

    calculations = db.scalar(
        select(func.count(AttainmentCalculation.id)).where(AttainmentCalculation.assessment_id == assessment_id)
    ) or 0

    reports = db.scalar(
        select(func.count(Report.id)).where(Report.assessment_id == assessment_id)
    ) or 0

    return {
        "questions": questions,
        "question_co_mappings": question_co_mappings,
        "marks_uploads": marks_uploads,
        "student_marks": student_marks,
        "calculations": calculations,
        "reports": reports,
    }


def _wipe_assessment_questions_and_dependents(db: Session, assessment_id: UUID) -> None:
    """Wipes an assessment's reports (rows + files), calculations, marks uploads,
    student marks, questions, and question-CO mappings in a single transaction."""
    from pathlib import Path
    from models import AttainmentCalculation, MarksUpload, Report, StudentMark
    from services.report_service import _report_path

    # 1. Reports and physical report files
    reports = list(db.scalars(select(Report).where(Report.assessment_id == assessment_id)))
    for rep in reports:
        try:
            p = Path(_report_path(rep.id))
            if p.exists():
                p.unlink()
        except Exception:
            pass
        db.delete(rep)
    db.flush()

    # 2. Attainment calculations
    calcs = list(db.scalars(select(AttainmentCalculation).where(AttainmentCalculation.assessment_id == assessment_id)))
    for c in calcs:
        db.delete(c)
    db.flush()

    # 3. Marks uploads and student marks
    marks_uploads = list(db.scalars(select(MarksUpload).where(MarksUpload.assessment_id == assessment_id)))
    for mu in marks_uploads:
        db.delete(mu)
    db.flush()

    for sm in list(db.scalars(select(StudentMark).where(StudentMark.assessment_id == assessment_id))):
        db.delete(sm)
    db.flush()

    # 4. Questions (cascades question_co_mappings)
    questions = list(db.scalars(select(Question).where(Question.assessment_id == assessment_id)))
    for q in questions:
        db.delete(q)
    db.flush()


def delete_questions_for_assessment(db: Session, user: User, assessment_id: UUID) -> None:
    """Explicitly deletes this assessment's questions. Blocked with ConflictError
    if marks or calculations use them."""
    from models import AttainmentCalculation, MarksUpload, StudentMark
    from services.errors import ConflictError

    assessment = get_assessment(db, user, assessment_id)

    has_marks = db.scalar(
        select(StudentMark.id).where(StudentMark.assessment_id == assessment_id).limit(1)
    ) is not None
    has_uploads = db.scalar(
        select(MarksUpload.id).where(MarksUpload.assessment_id == assessment_id).limit(1)
    ) is not None
    if has_marks or has_uploads:
        raise ConflictError("Cannot delete questions because Student Marks are uploaded for this assessment. Replace the question paper or delete the marks first.")

    has_calcs = db.scalar(
        select(AttainmentCalculation.id).where(AttainmentCalculation.assessment_id == assessment_id).limit(1)
    ) is not None
    if has_calcs:
        raise ConflictError("Cannot delete questions because an Attainment Calculation references them. Remove the calculation first.")

    questions = list(db.scalars(select(Question).where(Question.assessment_id == assessment_id)))
    for q in questions:
        db.delete(q)
    _reset_qp_review(assessment)
    db.flush()
    if questions:
        audit.record(
            db, user, "qp.delete", assessment,
            before={"question_count": len(questions)},
            summary=f"Deleted the question paper of {assessment.name} — {len(questions)} questions",
        )


def list_questions_for_assessment(db: Session, user: User, assessment_id: UUID) -> list[Question]:
    get_assessment(db, user, assessment_id)
    return list(
        db.scalars(
            select(Question)
            .where(Question.assessment_id == assessment_id)
            .order_by(Question.display_order)
            .options(selectinload(Question.co_mappings).selectinload(QuestionCOMapping.course_outcome))
        )
    )

