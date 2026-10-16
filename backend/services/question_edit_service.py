"""Editing an assessment's question paper question by question (T2.1):
add, edit, delete and reorder questions, set their CO tags, and manage
optional groups ("attempt k of n", table `question_groups`).

Every write here:
  * checks access through assessment_service.get_assessment (owner or
    admin; anyone else 404);
  * marks an edited or added question as entered by hand
    (services/provenance.py; the first extracted value is kept);
  * is refused (409) while the question paper is verified: it is locked
    until an admin unlocks it (T2.3, DEC-63);
  * writes one `qp.edit` audit entry with the changed fields (ids and
    question numbers; never marks of students);
  * flushes only — the route commits.

There is no edit-clash protection: the last save wins (DEC-47). Question
numbers are unique within the paper (compared the way marks columns are
matched, so "Q1" and "1" clash) -> 409. CO tags must be COs of the class's
course policy -> 422. An optional group needs at least two questions and
1 <= choose_count <= members - 1 -> 422 (DEC-48), and is made of top-level
questions only (DEC-68). A question with sub-parts is scored through them
(DEC-67): it takes no CO tag (422), and gaining a sub-part removes its own.

Adding or deleting a question, or changing its marks, is refused (409)
while marks are uploaded for the assessment or a calculation uses its
questions: those rows are tied to the questions as they are.
"""

import re
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from models import (
    Assessment,
    AttainmentCalculation,
    CourseOutcome,
    MarksUpload,
    Question,
    QuestionCOMapping,
    QuestionGroup,
    StudentMark,
    User,
)
from modules.marks.marks_normalizer import normalize_question_id
from services import audit, provenance, review_validation
from services.assessment_service import get_assessment
from services.question_service import require_qp_unlocked
from services.errors import ConflictError, InvalidInputError, NotFoundError

QUESTION_FIELDS = ("question_no", "question_text", "max_marks", "section", "parent_question_id")


# ── Shared steps ────────────────────────────────────────────────────────────

def _editable_assessment(db: Session, user: User, assessment_id: UUID) -> Assessment:
    """The assessment (owner or admin, else 404) whose question paper is not
    verified: a verified one is locked (409)."""
    assessment = get_assessment(db, user, assessment_id)
    require_qp_unlocked(assessment)
    return assessment


def _record_edit(
    db: Session, user: User, assessment: Assessment, *, summary: str,
    before: Optional[dict], after: Optional[dict],
) -> None:
    db.flush()
    audit.record(db, user, "qp.edit", assessment, before=before, after=after, summary=summary)


def _question(db: Session, assessment: Assessment, question_id: UUID) -> Question:
    question = db.scalar(
        select(Question).where(Question.id == question_id)
        .options(selectinload(Question.co_mappings).selectinload(QuestionCOMapping.course_outcome))
    )
    if question is None or question.assessment_id != assessment.id:
        raise NotFoundError(f"Question {question_id} not found in this assessment.")
    return question


def _number_key(question_no: str) -> str:
    return normalize_question_id(question_no) or question_no.strip().lower()


def _check_number_free(db: Session, assessment_id: UUID, question_no: str, *, except_id: Optional[UUID] = None) -> None:
    key = _number_key(question_no)
    for other_id, other_no in db.execute(
        select(Question.id, Question.question_no).where(Question.assessment_id == assessment_id)
    ):
        if other_id != except_id and _number_key(other_no) == key:
            raise ConflictError(f"Question {other_no} already exists in this question paper.")


def _check_no_marks(db: Session, assessment_id: UUID, doing: str) -> None:
    has_marks = db.scalar(
        select(MarksUpload.id).where(MarksUpload.assessment_id == assessment_id).limit(1)
    ) is not None or db.scalar(
        select(StudentMark.id).where(StudentMark.assessment_id == assessment_id).limit(1)
    ) is not None
    if has_marks:
        raise ConflictError(
            f"Marks are uploaded for this assessment, so you cannot {doing}. Delete or replace the marks first."
        )
    if db.scalar(
        select(AttainmentCalculation.id).where(AttainmentCalculation.assessment_id == assessment_id).limit(1)
    ) is not None:
        raise ConflictError(
            f"An attainment calculation uses these questions, so you cannot {doing}. Delete the calculation first."
        )


def _check_parent(db: Session, assessment: Assessment, question: Optional[Question], parent_id: Optional[UUID]) -> None:
    """The parent must be another question of the same paper, and not one
    of the question's own sub-parts."""
    if parent_id is None:
        return
    parent = db.get(Question, parent_id)
    if parent is None or parent.assessment_id != assessment.id:
        raise InvalidInputError("The parent question is not in this question paper.")
    if question is None:
        return
    parents = dict(db.execute(
        select(Question.id, Question.parent_question_id).where(Question.assessment_id == assessment.id)
    ).all())
    current: Optional[UUID] = parent_id
    while current is not None:
        if current == question.id:
            raise InvalidInputError("A question cannot be a sub-part of itself or of its own sub-parts.")
        current = parents.get(current)


def _has_subparts(db: Session, question_id: UUID) -> bool:
    return db.scalar(select(Question.id).where(Question.parent_question_id == question_id).limit(1)) is not None


def _clear_parent_tags(db: Session, parent_id: Optional[UUID]) -> list[str]:
    """A question that gets a sub-part is scored through its sub-parts
    (DEC-67): its own CO tags are removed. Returns the removed codes."""
    if parent_id is None:
        return []
    mappings = list(db.scalars(
        select(QuestionCOMapping).where(QuestionCOMapping.question_id == parent_id)
        .options(selectinload(QuestionCOMapping.course_outcome))
    ))
    codes = sorted(m.course_outcome.code for m in mappings if m.course_outcome)
    for mapping in mappings:
        db.delete(mapping)
    if mappings:
        db.flush()
        parent = db.get(Question, parent_id)
        if parent is not None:
            db.expire(parent, ["co_mappings"])
    return codes


def _snapshot(question: Question) -> dict:
    """The question's reviewable values (provenance original_value shape)."""
    return {
        "question_no": question.question_no,
        "text": question.question_text,
        "marks": float(question.max_marks) if question.max_marks is not None else None,
        "co_ids": sorted(m.course_outcome.code for m in question.co_mappings if m.course_outcome),
    }


# ── Questions ───────────────────────────────────────────────────────────────

def create_question(db: Session, user: User, assessment_id: UUID, data: dict) -> Question:
    assessment = _editable_assessment(db, user, assessment_id)
    _check_no_marks(db, assessment.id, "add a question")
    question_no = data["question_no"].strip()
    _check_number_free(db, assessment.id, question_no)
    _check_parent(db, assessment, None, data.get("parent_question_id"))

    display_order = data.get("display_order")
    if display_order is None:
        last = db.scalar(select(func.max(Question.display_order)).where(Question.assessment_id == assessment.id))
        display_order = 0 if last is None else last + 1

    question = Question(
        assessment_id=assessment.id, class_id=assessment.class_id,
        question_no=question_no, question_text=data.get("question_text"),
        max_marks=data["max_marks"], section=data.get("section"),
        parent_question_id=data.get("parent_question_id"), display_order=display_order,
        provenance=provenance.for_new_row(user),
    )
    db.add(question)
    db.flush()
    after = {"question_id": question.id, "question_no": question_no, "max_marks": question.max_marks}
    cleared = _clear_parent_tags(db, question.parent_question_id)
    if cleared:
        after["parent_co_codes_removed"] = cleared
    _record_edit(
        db, user, assessment, before=None, after=after,
        summary=f"Added question {question_no}",
    )
    return question


def update_question(db: Session, user: User, assessment_id: UUID, question_id: UUID, fields: dict) -> Question:
    assessment = _editable_assessment(db, user, assessment_id)
    question = _question(db, assessment, question_id)
    fields = {k: v for k, v in fields.items() if k in QUESTION_FIELDS}
    if "question_no" in fields:
        fields["question_no"] = fields["question_no"].strip()
    if "max_marks" in fields and fields["max_marks"] is not None:
        fields["max_marks"] = Decimal(fields["max_marks"])

    before, after = audit.changes(question, fields)
    if not after:
        return question
    if "max_marks" in after:
        _check_no_marks(db, assessment.id, "change a question's marks")
    if "question_no" in after:
        _check_number_free(db, assessment.id, after["question_no"], except_id=question.id)
    if "parent_question_id" in after:
        _check_parent(db, assessment, question, after["parent_question_id"])

    original = _snapshot(question)
    old_no = question.question_no
    for key, value in after.items():
        setattr(question, key, value)
    question.provenance = provenance.after_edit(question.provenance, original, user)
    db.flush()
    cleared = _clear_parent_tags(db, after.get("parent_question_id"))
    _record_edit(
        db, user, assessment,
        before={"question_id": question.id, "question_no": old_no, **before},
        after={"question_id": question.id, **after, **({"parent_co_codes_removed": cleared} if cleared else {})},
        summary=f"Edited question {old_no} ({', '.join(after)})",
    )
    return question


def delete_question(db: Session, user: User, assessment_id: UUID, question_id: UUID) -> None:
    """Deletes one question (with its CO tags). Its sub-parts become top-level
    questions; a group it leaves may become invalid, which validation reports."""
    assessment = _editable_assessment(db, user, assessment_id)
    question = _question(db, assessment, question_id)
    _check_no_marks(db, assessment.id, "delete a question")
    snapshot = {"question_id": question.id, "question_no": question.question_no, "max_marks": question.max_marks}
    # The tags are loaded: delete them outright, else the ORM would try to
    # null their question_id instead of leaving them to the FK cascade
    for mapping in list(question.co_mappings):
        db.delete(mapping)
    db.delete(question)
    db.flush()
    _record_edit(db, user, assessment, before=snapshot, after=None, summary=f"Deleted question {snapshot['question_no']}")


def reorder_questions(db: Session, user: User, assessment_id: UUID, question_ids: list[UUID]) -> list[Question]:
    """Sets display_order from the position in `question_ids`, which must
    list every question of the paper exactly once."""
    assessment = _editable_assessment(db, user, assessment_id)
    questions = {q.id: q for q in db.scalars(select(Question).where(Question.assessment_id == assessment.id))}
    if len(question_ids) != len(set(question_ids)) or set(question_ids) != set(questions):
        raise InvalidInputError("Send every question of this question paper exactly once, in the new order.")
    changed = [qid for position, qid in enumerate(question_ids) if questions[qid].display_order != position]
    if not changed:
        return [questions[qid] for qid in question_ids]
    before_order = [q.id for q in sorted(questions.values(), key=lambda q: (q.display_order is None, q.display_order or 0))]
    for position, qid in enumerate(question_ids):
        questions[qid].display_order = position
    db.flush()
    _record_edit(
        db, user, assessment, before={"order": before_order}, after={"order": list(question_ids)},
        summary=f"Reordered the questions ({len(changed)} moved)",
    )
    return [questions[qid] for qid in question_ids]


def set_co_tags(db: Session, user: User, assessment_id: UUID, question_id: UUID, co_ids: list[UUID]) -> Question:
    """Replaces the question's CO tags. Each must be a CO of the class's
    course policy; an empty list removes them all."""
    assessment = _editable_assessment(db, user, assessment_id)
    question = _question(db, assessment, question_id)
    wanted = list(dict.fromkeys(co_ids))
    if wanted and _has_subparts(db, question.id):
        raise InvalidInputError(
            f"{question.question_no} is scored through its sub-parts, so it takes no CO. Tag its sub-parts instead."
        )
    cos = {co.id: co for co in db.scalars(select(CourseOutcome).where(CourseOutcome.id.in_(wanted)))} if wanted else {}
    if any(cos.get(co_id) is None or cos[co_id].class_id != assessment.class_id for co_id in wanted):
        raise InvalidInputError("Every CO must come from this class's course policy.")

    current = {m.co_id: m for m in question.co_mappings}
    if set(current) == set(wanted):
        return question
    original = _snapshot(question)
    old_codes = original["co_ids"]
    for co_id, mapping in current.items():
        if co_id not in cos:
            db.delete(mapping)
    for co_id in wanted:
        if co_id not in current:
            db.add(QuestionCOMapping(question_id=question.id, co_id=co_id, class_id=assessment.class_id))
    question.provenance = provenance.after_edit(question.provenance, original, user)
    db.flush()
    db.expire(question, ["co_mappings"])
    new_codes = sorted(cos[co_id].code for co_id in wanted)
    _record_edit(
        db, user, assessment,
        before={"question_id": question.id, "question_no": question.question_no, "co_codes": old_codes},
        after={"question_id": question.id, "co_codes": new_codes},
        summary=f"Set the COs of question {question.question_no} to {', '.join(new_codes) or 'none'}",
    )
    return _question(db, assessment, question_id)


def list_questions(db: Session, user: User, assessment_id: UUID) -> list[Question]:
    get_assessment(db, user, assessment_id)
    return review_validation.load_question_paper(db, assessment_id)[0]


# ── Optional groups ─────────────────────────────────────────────────────────

def _group(db: Session, assessment: Assessment, group_id: UUID) -> QuestionGroup:
    group = db.get(QuestionGroup, group_id)
    if group is None or group.assessment_id != assessment.id:
        raise NotFoundError(f"Optional group {group_id} not found in this assessment.")
    return group


def _members(db: Session, group_id: UUID) -> list[Question]:
    return list(db.scalars(
        select(Question).where(Question.group_id == group_id).order_by(Question.display_order)
    ))


def _check_rule(choose_count: int, member_count: int) -> None:
    if member_count < 2:
        raise InvalidInputError("An optional group needs at least 2 questions.")
    if not 1 <= choose_count <= member_count - 1:
        raise InvalidInputError(
            f"With {member_count} questions, choose_count must be from 1 to {member_count - 1}."
        )


def _questions_for_group(
    db: Session, assessment: Assessment, question_ids: list[UUID], group_id: Optional[UUID]
) -> list[Question]:
    ids = list(dict.fromkeys(question_ids))
    questions = list(db.scalars(select(Question).where(Question.id.in_(ids)))) if ids else []
    if len(questions) != len(ids) or any(q.assessment_id != assessment.id for q in questions):
        raise InvalidInputError("Every question of a group must be in this question paper.")
    sub_parts = [q.question_no for q in questions if q.parent_question_id is not None]
    if sub_parts:
        raise InvalidInputError(
            "Optional groups are made of whole questions (Q1, Q2 …), not sub-parts: "
            f"{review_validation.list_text(sub_parts)}."
        )
    taken = [q for q in questions if q.group_id is not None and q.group_id != group_id]
    if taken:
        raise ConflictError(
            f"{review_validation.list_text([q.question_no for q in taken])} "
            f"{'is' if len(taken) == 1 else 'are'} already in another optional group."
        )
    return questions


def group_read(db: Session, group: QuestionGroup) -> dict:
    members = _members(db, group.id)
    return {
        "id": group.id, "assessment_id": group.assessment_id, "label": group.label,
        "choose_count": group.choose_count, "question_ids": [q.id for q in members],
        "question_nos": [q.question_no for q in members],
    }


def list_groups(db: Session, user: User, assessment_id: UUID) -> list[dict]:
    assessment = get_assessment(db, user, assessment_id)
    groups = db.scalars(
        select(QuestionGroup).where(QuestionGroup.assessment_id == assessment.id).order_by(QuestionGroup.created_at)
    )
    return [group_read(db, g) for g in groups]


def create_group(db: Session, user: User, assessment_id: UUID, data: dict) -> dict:
    assessment = _editable_assessment(db, user, assessment_id)
    questions = _questions_for_group(db, assessment, data["question_ids"], None)
    _check_rule(data["choose_count"], len(questions))
    group = QuestionGroup(assessment_id=assessment.id, label=data["label"].strip(), choose_count=data["choose_count"])
    db.add(group)
    db.flush()
    for q in questions:
        q.group_id = group.id
    db.flush()
    _record_edit(
        db, user, assessment, before=None,
        after={"group_id": group.id, "label": group.label, "choose_count": group.choose_count,
               "question_ids": [q.id for q in questions]},
        summary=f"Added optional group {group.label} (any {group.choose_count} of {len(questions)})",
    )
    return group_read(db, group)


def update_group(db: Session, user: User, assessment_id: UUID, group_id: UUID, fields: dict) -> dict:
    assessment = _editable_assessment(db, user, assessment_id)
    group = _group(db, assessment, group_id)
    current = _members(db, group.id)
    members = current
    if fields.get("question_ids") is not None:
        members = _questions_for_group(db, assessment, fields["question_ids"], group.id)
    choose_count = fields.get("choose_count") if fields.get("choose_count") is not None else group.choose_count
    label = fields["label"].strip() if fields.get("label") is not None else group.label
    _check_rule(choose_count, len(members))

    before, after = {}, {}
    if label != group.label:
        before["label"], after["label"] = group.label, label
    if choose_count != group.choose_count:
        before["choose_count"], after["choose_count"] = group.choose_count, choose_count
    if {q.id for q in members} != {q.id for q in current}:
        before["question_ids"], after["question_ids"] = [q.id for q in current], [q.id for q in members]
    if not after:
        return group_read(db, group)

    old_label = group.label
    group.label, group.choose_count = label, choose_count
    keep = {q.id for q in members}
    for q in current:
        if q.id not in keep:
            q.group_id = None
    for q in members:
        q.group_id = group.id
    db.flush()
    _record_edit(
        db, user, assessment,
        before={"group_id": group.id, **before}, after={"group_id": group.id, **after},
        summary=f"Edited optional group {old_label} ({', '.join(after)})",
    )
    return group_read(db, group)


def delete_group(db: Session, user: User, assessment_id: UUID, group_id: UUID) -> None:
    """Deletes the group; its questions become compulsory."""
    assessment = _editable_assessment(db, user, assessment_id)
    group = _group(db, assessment, group_id)
    members = _members(db, group.id)
    for q in members:
        q.group_id = None
    db.flush()
    snapshot = {"group_id": group.id, "label": group.label, "choose_count": group.choose_count,
                "question_ids": [q.id for q in members]}
    db.delete(group)
    db.flush()
    _record_edit(db, user, assessment, before=snapshot, after=None, summary=f"Deleted optional group {snapshot['label']}")


def _choice_key(label: Optional[str]) -> Optional[str]:
    """The extracted choice label compared loosely: case, spaces and punctuation ignored."""
    if not label:
        return None
    key = re.sub(r"[^a-z0-9]+", " ", label.lower()).strip()
    return key or None


def suggest_groups(db: Session, user: User, assessment_id: UUID) -> list[dict]:
    """Optional groups the extraction hints at (T2.3b, DEC-65, DEC-68), for
    the teacher to confirm with "any k".

    Only top-level questions (Q1, Q2 …) are considered — never sub-parts,
    even on a paper saved before parents were linked (a number like "Q2(a)"
    counts as a sub-part). A question's choice label is its own extracted
    `choice_group`, else the one all its scorable sub-parts share; a question
    without one (or marked compulsory) is a compulsory unit. Questions with
    the same label make one suggestion when there are at least two; a set of
    questions is suggested once, and not while any of them is in a group.
    """
    from services.question_service import question_path

    get_assessment(db, user, assessment_id)
    questions, _ = review_validation.load_question_paper(db, assessment_id)
    children: dict[UUID, list[Question]] = {}
    for q in questions:
        if q.parent_question_id is not None:
            children.setdefault(q.parent_question_id, []).append(q)

    def leaves(q: Question, seen: frozenset = frozenset()) -> list[Question]:
        subs = children.get(q.id) or []
        if not subs or q.id in seen:
            return [q]
        return [leaf for sub in subs for leaf in leaves(sub, seen | {q.id})]

    by_label: dict[str, list[Question]] = {}
    labels: dict[str, str] = {}
    for q in questions:
        if q.parent_question_id is not None or len(question_path(q.question_no) or [None]) > 1:
            continue
        if q.group_id is not None or q.is_compulsory is True:
            continue
        own = _choice_key(q.choice_group)
        if own is None:
            keys = {_choice_key(leaf.choice_group) for leaf in leaves(q) if leaf is not q}
            own = keys.pop() if len(keys) == 1 else None
        if own is None:
            continue
        by_label.setdefault(own, []).append(q)
        labels.setdefault(own, q.choice_group or next(
            (leaf.choice_group for leaf in leaves(q) if leaf.choice_group), own
        ))

    suggestions, seen_sets = [], set()
    for key, members in by_label.items():
        ids = frozenset(q.id for q in members)
        if len(members) < 2 or ids in seen_sets:
            continue
        seen_sets.add(ids)
        suggestions.append({
            "choice_group": labels[key],
            "question_ids": [q.id for q in members],
            "question_nos": [q.question_no for q in members],
        })
    return suggestions


# ── Validation ──────────────────────────────────────────────────────────────

def validate(db: Session, user: User, assessment_id: UUID) -> dict:
    assessment = get_assessment(db, user, assessment_id)
    return review_validation.validate_question_paper(db, assessment)
