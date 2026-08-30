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

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from models import Document, Question, QuestionCOMapping
from modules.qp.qp_service import process_qp
from services.assessment_service import get_assessment
from services.course_policy_service import get_course_policy
from services.errors import NotFoundError, OwnershipMismatchError
from services.file_utils import guess_mime_type, sha256_hex


def process_and_persist_questions(
    db: Session, *, assessment_id: UUID, course_policy_id: UUID, content: bytes, filename: str
) -> tuple[list[Question], dict]:
    """Runs the existing QP pipeline against `assessment_id`, validating
    CO tags against `course_policy_id`'s COs, and persists the result.

    Raises OwnershipMismatchError if the Course Policy doesn't belong to
    the same Class as the Assessment — the two must describe the same
    academic context.
    """
    assessment = get_assessment(db, assessment_id)
    course_policy = get_course_policy(db, course_policy_id)
    if course_policy.class_id != assessment.class_id:
        raise OwnershipMismatchError(
            "The Course Policy does not belong to the same Class as this Assessment."
        )

    validated_cos = [
        {"id": co.code, "description": co.description} for co in course_policy.course_outcomes
    ]

    result = process_qp(content, filename, validated_cos=validated_cos)
    qp_parsed = result.get("parsed_data") or {}
    validation = result.get("validation") or {}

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

    db.flush()

    if unpersisted_no_marks or unmapped_co_tags:
        validation = {
            **validation,
            "unpersisted_questions": unpersisted_no_marks,
            "unmapped_co_tags": unmapped_co_tags,
        }

    return persisted, validation


def list_questions_for_assessment(db: Session, assessment_id: UUID) -> list[Question]:
    get_assessment(db, assessment_id)
    return list(
        db.scalars(
            select(Question)
            .where(Question.assessment_id == assessment_id)
            .order_by(Question.display_order)
            .options(selectinload(Question.co_mappings).selectinload(QuestionCOMapping.course_outcome))
        )
    )
