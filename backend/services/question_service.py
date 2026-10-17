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

`questions.parent_question_id` (hierarchy, T2.3b): the pipeline emits the
scorable items only and no parent links, so `_save_extracted_questions`
reads the hierarchy from the question numbers ("Q1(a)(i)" sits under
"Q1(a)", under "Q1"), adds each missing parent as a `derived` row whose
marks are the sum of its leaf sub-parts, and links every row to its parent.
A question with sub-parts is scored through them and has no CO (DEC-67).
CO tags are matched to the course policy's COs by number ("CO-1", "CO 1",
"co1" and a policy code "CO-1" all mean CO1).
"""

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from models import Assessment, CoursePolicy, Document, Question, QuestionCOMapping, QuestionGroup, User
from models.course_policy import REVIEW_APPROVED, REVIEW_DRAFT
from modules.marks.marks_normalizer import normalize_question_id
from modules.qp.qp_service import process_qp
from services import access, audit, llm_health, provenance, review_validation, workflow
from services.assessment_service import get_assessment
from services.course_policy_service import get_course_policy
from services.errors import ConflictError, NotFoundError, OwnershipMismatchError
from services.file_utils import guess_mime_type, sha256_hex


QP_LOCKED_MESSAGE = "This question paper is verified and locked. Only an admin can unlock it."


def require_qp_unlocked(assessment: Assessment) -> None:
    """A verified question paper is locked (T2.3, DEC-63): no edit, no
    re-verify, no replace or delete (409) until an admin unlocks it."""
    if assessment.qp_review_status == REVIEW_APPROVED:
        raise ConflictError(QP_LOCKED_MESSAGE)


def check_question_upload(
    db: Session, user: User, *, assessment_id: UUID, course_policy_id: UUID, replace: bool
) -> tuple[Assessment, CoursePolicy, int]:
    """The rules a Question Paper upload must pass before anything is
    extracted or saved. Returns (assessment, course policy, number of
    questions the assessment already has).

    Raises ConflictError if the question paper is verified (locked; checked
    when the job is queued and again when it saves), if the class's course
    policy is not verified yet (T2.4), or if the assessment
    already has questions and `replace` is False, and OwnershipMismatchError
    if the Course Policy doesn't belong to the same Class as the Assessment —
    the two must describe the same academic context.
    """
    assessment = get_assessment(db, user, assessment_id)
    require_qp_unlocked(assessment)
    course_policy = get_course_policy(db, user, course_policy_id)
    if course_policy.class_id != assessment.class_id:
        raise OwnershipMismatchError(
            "The Course Policy does not belong to the same Class as this Assessment."
        )
    # Gate (T2.4, DEC-69): questions are tagged against a verified course policy only
    workflow.require_cp_verified(db, assessment.class_id)

    existing_count = db.scalar(
        select(func.count(Question.id)).where(Question.assessment_id == assessment_id)
    ) or 0
    if existing_count > 0 and replace:
        # A replace deletes the marks: verified marks are locked (T2.4)
        from services.marks_review_service import require_marks_unlocked

        require_marks_unlocked(assessment)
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
        from services.marks_review_service import reset_marks_review

        _wipe_assessment_questions_and_dependents(db, assessment_id)
        reset_marks_review(assessment)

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

    persisted, unpersisted_no_marks, unmapped_co_tags = _save_extracted_questions(
        db, assessment, course_policy, qp_parsed.get("questions") or [], raw_content=content
    )

    # A new or replaced question paper has not been verified by anyone yet
    _reset_qp_review(assessment)
    db.flush()
    # Earlier failed extractions of this paper are history now (T2.5)
    from models.job import KIND_QP_EXTRACT

    workflow.supersede_failed_jobs(db, KIND_QP_EXTRACT, assessment_id=assessment.id)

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


# ── Saving an extracted paper: CO tags and the question hierarchy (T2.3b) ──

_CO_TAG = re.compile(r"C\s*O\s*[-‐-―_.:]?\s*0*(\d+)", re.IGNORECASE)


def co_keys(text: object) -> list[str]:
    """The CO numbers written in a tag, as "CO<n>": "CO-1", "CO 1", "co1",
    "[CO01]" -> ["CO1"]; "CO1, CO-2" -> ["CO1", "CO2"]. Used on both sides,
    the extracted tag and the course policy's own code, so a policy whose
    COs were saved as "CO-1" still matches a tag read as "CO1" (T2.3b)."""
    return [f"CO{int(n)}" for n in _CO_TAG.findall(str(text or ""))]


def question_path(question_no: str) -> Optional[list[str]]:
    """A question number split into its levels: "Q1(a)(i)" -> ["1", "(a)",
    "(i)"]; "Q2" -> ["2"]. None when it does not read as a question number."""
    norm = normalize_question_id(question_no)
    if not norm:
        return None
    match = re.fullmatch(r"(\d+)((?:\([^()]+\))*)", norm)
    if not match:
        return None
    return [match.group(1), *re.findall(r"\([^()]+\)", match.group(2))]


def _ancestor_label(raw_no: str, depth: int) -> str:
    """How the paper writes the ancestor `depth` levels deep, taken from a
    descendant's number: ("Q1(a)(i)", 1) -> "Q1"; ("Q1(a)(i)", 2) -> "Q1(a)"."""
    path = question_path(raw_no) or []
    match = re.fullmatch(r"\s*(.*?\d+)\s*((?:\([^()]*\)\s*)*)", raw_no or "")
    if match:
        parts = re.findall(r"\([^()]*\)", match.group(2))
        if len(parts) == len(path) - 1:
            return match.group(1) + "".join(parts[: depth - 1])
    return "Q" + "".join(path[:depth])


def _strip_quiz_unprinted_cos(content: bytes, extracted: list[dict]) -> None:
    """For Quiz assessments, strip default/hallucinated CO tags unless the CO is
    actually printed in the document text. Modifies `extracted` in place."""
    from shared.pdf_utils import extract_pdf_text
    raw_text = ""
    try:
        pdf_res = extract_pdf_text(content)
        if isinstance(pdf_res, dict):
            raw_text = pdf_res.get("raw_text") or ""
        elif isinstance(pdf_res, str):
            raw_text = pdf_res
    except Exception:
        raw_text = ""
    if not raw_text:
        try:
            raw_text = content.decode("utf-8", errors="ignore")
        except Exception:
            raw_text = ""

    printed_co_nums = set(_CO_TAG.findall(raw_text))

    for q in extracted:
        co_ids = q.get("co_ids")
        if not co_ids:
            continue
        cleaned_cos = []
        for tag in co_ids:
            nums = _CO_TAG.findall(str(tag))
            if nums and any(n in printed_co_nums for n in nums):
                cleaned_cos.append(tag)
        q["co_ids"] = cleaned_cos


def _save_extracted_questions(
    db: Session,
    assessment: Assessment,
    course_policy: CoursePolicy,
    extracted: list[dict],
    raw_content: Optional[bytes] = None,
) -> tuple[list[Question], list[str], list[str]]:
    """Saves the extracted questions with their hierarchy and CO tags.

    The QP pipeline emits the scorable items only (e.g. Q1(a)(i) … Q1(b)(ii),
    Q2(a), Q2(b)) and no parent links. Each question number's levels give the
    hierarchy: a missing parent (Q1, Q1(a), Q2 …) is added as its own row,
    marked `derived`, whose marks are the sum of its leaf sub-parts, and every
    row gets its `parent_question_id` (DEC-67). A question with sub-parts is
    scored through them, so it carries no CO: a CO written at the parent (an
    extracted parent, or a heading the pipeline returned without marks) goes
    to those of its sub-parts that have no tag of their own.

    Returns (saved rows, numbers dropped for lack of marks, tags matching no CO).
    """
    # For Quiz assessments, strip default/hallucinated CO tags (e.g. default 'CO1'
    # copied by LLMs from the schema example in modules/qp/qp_parser_ai.py).
    # NOTE FOR MANAV:
    # In `backend/modules/qp/qp_parser_ai.py` (lines 54-63), the few-shot schema example has:
    #   "questions": [{"question_no": "Q1", "text": "...", "marks": 5, "co_ids": ["CO1"]}]
    # Because "CO1" is present in the example schema, LLMs replicate "CO1" on every
    # quiz question even when no CO is printed in the paper.
    # In `modules/qp/qp_parser_ai.py`, consider setting `"co_ids": []` in schema_example
    # or adding an explicit instruction: "If no CO tag is explicitly written for a question,
    # return an empty list [] for co_ids. Do NOT guess or default to CO1."
    if (assessment.type or "").strip().lower() == "quiz" and raw_content:
        _strip_quiz_unprinted_cos(raw_content, extracted)

    co_by_key: dict[str, object] = {}
    for co in course_policy.course_outcomes:
        for key in co_keys(co.code)[:1]:
            co_by_key.setdefault(key, co)

    entries = [(q, question_path(q.get("question_no", ""))) for q in extracted]
    marked = [(q, p) for q, p in entries if q.get("marks") is not None]
    # Extracted without marks: kept only as the heading of a parent (its text and CO)
    headings: dict[str, dict] = {}
    for q, p in entries:
        if q.get("marks") is None and p:
            headings.setdefault("".join(p), q)
    marked_keys = {"".join(p) for _, p in marked if p}
    # Every level above a marked question
    ancestors: set[str] = set()
    for _, p in marked:
        for depth in range(1, len(p or [])):
            ancestors.add("".join(p[:depth]))

    unpersisted_no_marks = [
        q.get("question_no", f"#{i}") for i, (q, p) in enumerate(entries)
        if q.get("marks") is None and not (p and "".join(p) in ancestors)
    ]

    def is_leaf(path: Optional[list[str]]) -> bool:
        return not path or "".join(path) not in ancestors

    def under(path: list[str], other: Optional[list[str]]) -> bool:
        return bool(other) and len(other) > len(path) and other[: len(path)] == path

    def leaves_under(path: list[str]) -> list[dict]:
        return [q for q, p in marked if is_leaf(p) and under(path, p)]

    def leaf_marks(path: list[str]) -> Decimal:
        return sum((Decimal(str(q["marks"])) for q in leaves_under(path)), Decimal(0))

    def common(path: list[str], field: str):
        values = {q.get(field) for q in leaves_under(path)}
        return values.pop() if len(values) == 1 else None

    # Paper order, each missing parent just before its first sub-part
    order: list[tuple[str, dict, Optional[list[str]]]] = []
    placed: set[str] = set()
    for q, p in marked:
        for depth in range(1, len(p or [])):
            key = "".join(p[:depth])
            if key in marked_keys or key in placed:
                continue
            placed.add(key)
            order.append(("derived", q, p[:depth]))
        order.append(("extracted", q, p))

    rows: list[tuple[Question, Optional[list[str]], dict]] = []
    row_by_key: dict[str, Question] = {}
    for position, (kind, q, path) in enumerate(order):
        if kind == "derived":
            heading = headings.get("".join(path)) or {}
            question = Question(
                assessment_id=assessment.id, class_id=assessment.class_id,
                question_no=heading.get("question_no") or _ancestor_label(q.get("question_no", ""), len(path)),
                question_text=heading.get("text") or None,
                max_marks=leaf_marks(path),
                section=heading.get("section") or common(path, "section"),
                is_compulsory=heading.get("is_compulsory", common(path, "is_compulsory")),
                choice_group=heading.get("choice_group") or common(path, "choice_group"),
                display_order=position,
                raw_data={"derived_parent": True, "heading": heading or None},
                provenance=provenance.for_derived_parent(heading or None),
            )
            source = heading
        else:
            question = Question(
                assessment_id=assessment.id, class_id=assessment.class_id,
                question_no=q.get("question_no", ""),
                question_text=q.get("text"),
                # An extracted parent is scored through its sub-parts too
                max_marks=q.get("marks") if is_leaf(path) else leaf_marks(path),
                section=q.get("section"),
                is_compulsory=q.get("is_compulsory"),
                choice_group=q.get("choice_group"),
                display_order=position,
                raw_data=q,
                provenance=provenance.for_question(q),
            )
            source = q
        db.add(question)
        rows.append((question, path, source))
        if path:
            row_by_key.setdefault("".join(path), question)
    db.flush()

    for question, path, _ in rows:
        if path and len(path) > 1:
            parent = row_by_key.get("".join(path[:-1]))
            if parent is not None and parent is not question:
                question.parent_question_id = parent.id

    # CO tags on scorable rows only; an untagged sub-part takes its nearest tagged parent's
    tags_by_key = {"".join(p): list(src["co_ids"]) for _, p, src in rows if p and src.get("co_ids")}
    for key, heading in headings.items():
        if heading.get("co_ids"):
            tags_by_key.setdefault(key, list(heading["co_ids"]))
    unmapped_co_tags: list[str] = []
    for question, path, source in rows:
        if not is_leaf(path):
            continue
        tags = list(source.get("co_ids") or [])
        if not tags and path:
            for depth in range(len(path) - 1, 0, -1):
                tags = tags_by_key.get("".join(path[:depth])) or []
                if tags:
                    break
        linked: set = set()
        for tag in tags:
            matched = [co_by_key[k] for k in co_keys(tag) if k in co_by_key]
            if not matched:
                unmapped_co_tags.append(f"{question.question_no} -> {tag}")
            for co in matched:
                if co.id not in linked:
                    linked.add(co.id)
                    db.add(QuestionCOMapping(question_id=question.id, co_id=co.id, class_id=assessment.class_id))
    db.flush()
    return [question for question, _, _ in rows], unpersisted_no_marks, unmapped_co_tags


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
    owner or an admin). 409 without questions, and 409 with the list in
    error.details.errors while validation finds blocking errors.
    A verified paper is locked, so verifying it again is refused (409).
    Flushes only — the caller owns the transaction."""
    assessment = get_assessment(db, user, assessment_id)
    require_qp_unlocked(assessment)
    has_questions = db.scalar(
        select(Question.id).where(Question.assessment_id == assessment_id).limit(1)
    ) is not None
    if not has_questions:
        raise ConflictError("This assessment has no question paper to verify yet.")
    # Blocking validation errors refuse the verify (T2.1, DEC-45); warnings do not
    errors = review_validation.validate_question_paper(db, assessment)["errors"]
    if errors:
        raise ConflictError(
            review_validation.blocking_message(errors, "question paper"), details={"errors": errors}
        )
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
    """Kept for old clients only (T2.3): a verified question paper is locked
    and only an admin can unlock it (`unlock_questions`), so this refuses a
    verified paper (409) and leaves a draft one as it is."""
    assessment = get_assessment(db, user, assessment_id)
    require_qp_unlocked(assessment)
    return assessment


def unlock_questions(db: Session, user: User, assessment_id: UUID) -> Assessment:
    """Admin only (anyone else 404, the owner included): puts a verified
    question paper back to DRAFT and clears who verified it, so it can be
    edited, replaced and verified again (T2.3). The calculations and reports
    built on it are deleted in the same transaction (T2.4, DEC-71). A draft
    one is returned unchanged. Flushes only."""
    assessment = _admin_assessment(db, user, assessment_id)
    if assessment.qp_review_status != REVIEW_APPROVED:
        return assessment
    before = {
        "qp_review_status": REVIEW_APPROVED, "qp_reviewed_by": assessment.qp_reviewed_by,
        "qp_reviewed_at": assessment.qp_reviewed_at,
    }
    deleted = workflow.delete_results(db, [assessment.id])
    _reset_qp_review(assessment)
    db.flush()
    taken = audit.counts_text(deleted, _RESULT_LABELS)
    audit.record(
        db, user, "qp.unlock", assessment,
        before={**before, "deleted": deleted}, after={"qp_review_status": REVIEW_DRAFT},
        summary=f"Unlocked the question paper of {assessment.name} (not verified)"
        + (f" — deleted {taken}" if taken else ""),
    )
    return assessment


_RESULT_LABELS = {"calculations": "calculations", "reports": "reports"}


def _admin_assessment(db: Session, user: User, assessment_id: UUID) -> Assessment:
    assessment = get_assessment(db, user, assessment_id)
    if not access.is_admin(user):
        raise NotFoundError(f"Assessment {assessment_id} not found.")
    return assessment


def unlock_impact(db: Session, user: User, assessment_id: UUID) -> dict[str, int]:
    """Admin only: the calculations and reports an unlock would delete."""
    assessment = _admin_assessment(db, user, assessment_id)
    return workflow.results_impact(db, [assessment.id])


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

    # 5. Optional groups (T2.1): they belong to the question set
    _delete_question_groups(db, assessment_id)

    assessment = db.get(Assessment, assessment_id)
    if assessment is not None:
        from services.class_service import sync_class_strength_from_marks
        sync_class_strength_from_marks(db, assessment.class_id)


def _delete_question_groups(db: Session, assessment_id: UUID) -> None:
    for group in list(db.scalars(select(QuestionGroup).where(QuestionGroup.assessment_id == assessment_id))):
        db.delete(group)
    db.flush()


def delete_questions_for_assessment(db: Session, user: User, assessment_id: UUID) -> None:
    """Explicitly deletes this assessment's questions. Blocked with ConflictError
    if marks or calculations use them."""
    from models import AttainmentCalculation, MarksUpload, StudentMark

    assessment = get_assessment(db, user, assessment_id)
    require_qp_unlocked(assessment)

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
    db.flush()
    _delete_question_groups(db, assessment_id)
    _reset_qp_review(assessment)
    # No question set any more, extracted or entered by hand
    assessment.qp_manual_started_at = None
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
