"""Editing a saved Course Policy field by field (T2.1): its details, COs,
POs, PSOs, the CO × PO/PSO mapping grid and the assessment scheme.

Every write here:
  * checks access through course_policy_service.get_course_policy
    (owner or admin; anyone else 404);
  * marks an edited or added CO / PO / PSO / mapping cell as entered by
    hand (services/provenance.py; the first extracted value is kept);
  * is refused (409) while the policy is verified: a verified policy is
    locked until an admin unlocks it (T2.2b, DEC-52);
  * writes one `cp.edit` audit entry with the changed fields;
  * flushes only — the route commits.

Editing the policy's course name, code or abbreviation renames the Course
itself in the same transaction (T2.2b, DEC-54; its slug follows, audited
as course.update); a code this owner already uses on another course is
refused (409, `error.details.field` = "course_code").

There is no edit-clash protection: the last save wins (DEC-47).
Codes are stored upper-case; a code must be unique within its list (409)
and well-formed, e.g. CO1 / PO12 / PSO2 (422). A CO / PO / PSO that is
still used by a mapping cell or a question's CO tag cannot be deleted
(409 naming each use, DEC-46). The assessment scheme stays the JSON list
in `course_policies.assessment_scheme`; editing it does not touch the
assessment cards already created from it.
"""

from datetime import date, datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import (
    Assessment,
    AssessmentCourseOutcome,
    COPOMapping,
    Course,
    CourseOutcome,
    CoursePolicy,
    MarksUpload,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    QuestionCOMapping,
    User,
)
from modules.cp.assessment_co_map import co_number, component_key, rematch
from modules.cp.assessment_scheme import _AGGREGATE_RE, _parse_marks, _tidy_name, is_term_end, map_assessment_type
from services import audit, provenance, review_validation, workflow
from services.question_numbers import question_sort_key
from services.assessment_service import AUTO_ASSESSMENTS_KEY, apply_assessment_co_map, set_default_cos
from services.course_policy_service import get_course_policy, require_unlocked
from services.errors import ConflictError, InvalidInputError, NotFoundError

KIND_CO = "course_outcome"
KIND_PO = "program_outcome"
KIND_PSO = "program_specific_outcome"

_MODELS = {KIND_CO: CourseOutcome, KIND_PO: ProgramOutcome, KIND_PSO: ProgramSpecificOutcome}
_NOUN = {KIND_CO: "CO", KIND_PO: "PO", KIND_PSO: "PSO"}

METADATA_FIELDS = (
    "course_name", "course_code", "department", "program", "semester",
    "credits", "academic_year_from_document", "academic_year",
)
SCHEME_FIELDS = ("assessment_type", "weightage", "rules")
# Course policy field -> the Course column it renames (DEC-54, DEC-58)
COURSE_SYNC_FIELDS = {"course_name": "name", "course_code": "code"}


# ── Shared steps ────────────────────────────────────────────────────────────

def _editable_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    """The policy, if `user` may see it (else 404) and it is not locked (else 409)."""
    policy = get_course_policy(db, user, course_policy_id)
    require_unlocked(policy)
    return policy


def _record_edit(
    db: Session, user: User, policy: CoursePolicy, *, summary: str,
    before: Optional[dict], after: Optional[dict],
) -> None:
    """The steps every successful edit ends with: `updated_at`, one audit entry."""
    policy.updated_at = datetime.now(timezone.utc)
    db.flush()
    audit.record(db, user, "cp.edit", policy, before=before, after=after, summary=summary)


def _normalized_code(kind: str, code: str) -> str:
    code = (code or "").strip().upper()
    if not review_validation.CODE_PATTERNS[kind].match(code):
        example = review_validation.CODE_EXAMPLES[kind]
        raise InvalidInputError(f"\"{code}\" is not a valid {_NOUN[kind]} code; use the form {example}.")
    return code


def _check_code_free(db: Session, kind: str, policy_id: UUID, code: str, *, except_id: Optional[UUID] = None) -> None:
    """Codes are compared by kind + number (T2.4): "CO-1" and "CO1" clash."""
    model = _MODELS[kind]
    key = review_validation.code_key(kind, code)
    for other_id, other_code in db.execute(
        select(model.id, model.code).where(model.course_policy_id == policy_id)
    ):
        if other_id != except_id and review_validation.code_key(kind, other_code) == key:
            raise ConflictError(f"{code} already exists in this course policy.")


def _outcome(db: Session, kind: str, policy: CoursePolicy, outcome_id: UUID):
    row = db.get(_MODELS[kind], outcome_id)
    if row is None or row.course_policy_id != policy.id:
        raise NotFoundError(f"{_NOUN[kind]} {outcome_id} not found in this course policy.")
    return row


def _outcome_snapshot(row) -> dict:
    return {"code": row.code, "description": row.description, "display_order": row.display_order}


# ── Details ─────────────────────────────────────────────────────────────────

def update_metadata(db: Session, user: User, course_policy_id: UUID, fields: dict) -> CoursePolicy:
    """PATCH of the policy's own fields (only those sent; null clears)."""
    policy = _editable_policy(db, user, course_policy_id)
    fields = {k: v for k, v in fields.items() if k in METADATA_FIELDS}
    for key in COURSE_SYNC_FIELDS:
        if isinstance(fields.get(key), str):
            fields[key] = fields[key].strip() or None

    # Academic year override (DEC-58): CP academic year wins
    academic_year_changed = False
    academic_year = fields.pop("academic_year", None)
    if not academic_year and "academic_year_from_document" in fields:
        academic_year = fields.get("academic_year_from_document")
    if isinstance(academic_year, str):
        academic_year = academic_year.strip()
    if academic_year and academic_year != policy.class_.academic_year:
        old_year = policy.class_.academic_year
        policy.class_.academic_year = academic_year
        policy.academic_year = academic_year
        policy.academic_year_from_document = academic_year
        db.flush()
        audit.record(
            db, user, "class.update", policy.class_,
            before={"academic_year": old_year},
            after={"academic_year": academic_year},
            class_id=policy.class_id,
            summary=f"Updated academic year from course policy: {academic_year}",
        )
        policy.academic_year_updated = academic_year
        raw = dict(policy.raw_extraction or {})
        raw["academic_year_updated"] = academic_year
        policy.raw_extraction = raw
        academic_year_changed = True

    before, after = audit.changes(policy, fields)
    if not after and not academic_year_changed:
        return policy
    _sync_course(db, user, policy, after)
    for key, value in after.items():
        setattr(policy, key, value)
    _record_edit(
        db, user, policy, before=before, after=after,
        summary=f"Edited the course policy details ({', '.join(after) if after else 'academic_year'})",
    )
    return policy


def _sync_course(db: Session, user: User, policy: CoursePolicy, changed: dict) -> None:
    """Renames the policy's Course to its edited course name / code /
    abbreviation (DEC-54). A cleared field leaves the Course as it is (its
    columns are required). The slug is regenerated on flush (models/slugs.py)."""
    course = policy.class_.course
    fields = {
        COURSE_SYNC_FIELDS[key]: value for key, value in changed.items()
        if key in COURSE_SYNC_FIELDS and value
    }
    if "code" in fields and fields["code"] != course.code:
        taken = db.scalar(
            select(Course.id).where(
                Course.owner_id == course.owner_id, Course.code == fields["code"], Course.id != course.id
            ).limit(1)
        ) if course.owner_id is not None else None
        if taken is not None:
            raise ConflictError(
                f"You already have a course with code '{fields['code']}'.", details={"field": "course_code"}
            )
    before, after = audit.changes(course, fields)
    if not after:
        return
    for key, value in after.items():
        setattr(course, key, value)
    db.flush()
    audit.record(
        db, user, "course.update", course, before=before, after={**after, "slug": course.slug},
        class_id=policy.class_id,
        summary=f"Updated course {course.abbreviation} from its course policy: {', '.join(after)}",
    )


# ── COs, POs, PSOs ──────────────────────────────────────────────────────────

def create_outcome(db: Session, user: User, course_policy_id: UUID, kind: str, data: dict):
    policy = _editable_policy(db, user, course_policy_id)
    model = _MODELS[kind]
    code = _normalized_code(kind, data["code"])
    _check_code_free(db, kind, policy.id, code)

    display_order = data.get("display_order")
    if display_order is None:
        last = db.scalar(select(func.max(model.display_order)).where(model.course_policy_id == policy.id))
        display_order = 0 if last is None else last + 1

    extra = {"class_id": policy.class_id} if kind == KIND_CO else {}
    if kind == KIND_CO:
        # Marks-only cards still testing every CO (the default, DEC-93) test this one too
        all_cos = set(db.scalars(select(CourseOutcome.id).where(CourseOutcome.course_policy_id == policy.id)))
        at_default = [
            a for a in db.scalars(select(Assessment).where(Assessment.class_id == policy.class_id))
            if workflow.is_marks_only(a) and set(workflow.tested_co_ids(db, a.id)) == all_cos
        ]
    row = model(
        course_policy_id=policy.id, code=code, description=(data.get("description") or "").strip(),
        display_order=display_order, provenance=provenance.for_new_row(user), **extra,
    )
    db.add(row)
    db.flush()
    if kind == KIND_CO:
        for card in at_default:
            db.add(AssessmentCourseOutcome(assessment_id=card.id, co_id=row.id, class_id=policy.class_id))
        db.flush()
    _record_edit(
        db, user, policy, before=None,
        after={"item": kind, "id": row.id, **_outcome_snapshot(row)},
        summary=f"Added {code}",
    )
    return row


def update_outcome(db: Session, user: User, course_policy_id: UUID, kind: str, outcome_id: UUID, fields: dict):
    policy = _editable_policy(db, user, course_policy_id)
    row = _outcome(db, kind, policy, outcome_id)
    fields = {k: v for k, v in fields.items() if k in ("code", "description", "display_order")}
    if "code" in fields:
        fields["code"] = _normalized_code(kind, fields["code"])
        if fields["code"] != row.code:
            _check_code_free(db, kind, policy.id, fields["code"], except_id=row.id)
    if "description" in fields:
        fields["description"] = (fields["description"] or "").strip()

    before, after = audit.changes(row, fields)
    if not after:
        return row
    original = {"id": row.code, "description": row.description}
    old_code = row.code
    for key, value in after.items():
        setattr(row, key, value)
    if {"code", "description"} & after.keys():
        row.provenance = provenance.after_edit(row.provenance, original, user)
    db.flush()
    _record_edit(
        db, user, policy,
        before={"item": kind, "id": row.id, "code": old_code, **before},
        after={"item": kind, "id": row.id, **after},
        summary=f"Edited {old_code} ({', '.join(after)})",
    )
    return row


def outcome_usage(db: Session, kind: str, policy: CoursePolicy, row) -> dict:
    """Where a CO / PO / PSO is still used: mapping cells and (COs only)
    question CO tags. {"mapping": [{"id", "label"}], "questions": [...]}."""
    usage: dict[str, list] = {"mapping": [], "questions": []}
    if kind == KIND_CO:
        cells = db.execute(
            select(COPOMapping.id, ProgramOutcome.code, ProgramSpecificOutcome.code)
            .outerjoin(ProgramOutcome, ProgramOutcome.id == COPOMapping.po_id)
            .outerjoin(ProgramSpecificOutcome, ProgramSpecificOutcome.id == COPOMapping.pso_id)
            .where(COPOMapping.co_id == row.id)
        ).all()
        labels = [(cell_id, po_code or pso_code) for cell_id, po_code, pso_code in cells]
        tags = db.execute(
            select(Question.id, Question.question_no, Assessment.id, Assessment.name)
            .join(QuestionCOMapping, QuestionCOMapping.question_id == Question.id)
            .join(Assessment, Assessment.id == Question.assessment_id)
            .where(QuestionCOMapping.co_id == row.id)
        ).all()
        # By assessment, then question number (NEW-19)
        tags = sorted(tags, key=lambda t: (t[3] or "", question_sort_key(t[1]), t[1] or ""))
        usage["questions"] = [
            {"id": q_id, "question_no": q_no, "assessment_id": a_id, "assessment_name": a_name}
            for q_id, q_no, a_id, a_name in tags
        ]
    else:
        column = COPOMapping.po_id if kind == KIND_PO else COPOMapping.pso_id
        cells = db.execute(
            select(COPOMapping.id, CourseOutcome.code)
            .join(CourseOutcome, CourseOutcome.id == COPOMapping.co_id)
            .where(column == row.id)
        ).all()
        labels = list(cells)
    usage["mapping"] = [
        {"id": cell_id, "label": label}
        for cell_id, label in sorted(labels, key=lambda item: _code_sort_key(item[1]))
    ]
    return usage


def _code_sort_key(code: Optional[str]):
    code = code or ""
    digits = "".join(ch for ch in code if ch.isdigit())
    return ("".join(ch for ch in code if not ch.isdigit()), int(digits) if digits else 0, code)


def _usage_message(code: str, usage: dict) -> str:
    """"CO3 is used in PO2, PO5 and Q2(a), Q4. Move these first.\""""
    questions = usage["questions"]
    several_assessments = len({q["assessment_id"] for q in questions}) > 1
    parts = [
        ", ".join(cell["label"] for cell in usage["mapping"]),
        ", ".join(
            f"{q['assessment_name']} {q['question_no']}" if several_assessments else q["question_no"]
            for q in questions
        ),
    ]
    return f"{code} is used in {' and '.join(part for part in parts if part)}. Move these first."


def delete_outcome(db: Session, user: User, course_policy_id: UUID, kind: str, outcome_id: UUID) -> None:
    policy = _editable_policy(db, user, course_policy_id)
    row = _outcome(db, kind, policy, outcome_id)
    usage = outcome_usage(db, kind, policy, row)
    if usage["mapping"] or usage["questions"]:
        raise ConflictError(_usage_message(row.code, usage), details={"used_in": usage})
    snapshot = {"item": kind, "id": row.id, **_outcome_snapshot(row)}
    db.delete(row)
    db.flush()
    _record_edit(db, user, policy, before=snapshot, after=None, summary=f"Deleted {snapshot['code']}")


# ── Mapping grid ────────────────────────────────────────────────────────────

def set_mapping_cell(
    db: Session, user: User, course_policy_id: UUID, *,
    co_id: UUID, po_id: Optional[UUID], pso_id: Optional[UUID], strength: Optional[int],
) -> Optional[COPOMapping]:
    """Sets one CO × PO/PSO cell to 1–3, or clears it (strength None).
    Returns the cell, or None when it is (now) empty."""
    policy = _editable_policy(db, user, course_policy_id)
    co = db.get(CourseOutcome, co_id)
    if co is None or co.course_policy_id != policy.id:
        raise InvalidInputError("That CO is not in this course policy.")
    target_kind = KIND_PO if po_id is not None else KIND_PSO
    target = db.get(_MODELS[target_kind], po_id or pso_id)
    if target is None or target.course_policy_id != policy.id:
        raise InvalidInputError(f"That {_NOUN[target_kind]} is not in this course policy.")

    column = COPOMapping.po_id if po_id is not None else COPOMapping.pso_id
    cell = db.scalar(select(COPOMapping).where(COPOMapping.co_id == co.id, column == target.id))
    label = f"{co.code} → {target.code}"
    ids = {"item": "mapping", "co_id": co.id, "po_id": po_id, "pso_id": pso_id}

    if strength is None:
        if cell is None:
            return None
        old = cell.strength
        db.delete(cell)
        db.flush()
        _record_edit(
            db, user, policy, before={**ids, "strength": old}, after={**ids, "strength": None},
            summary=f"Cleared {label}",
        )
        return None

    if cell is None:
        cell = COPOMapping(
            course_policy_id=policy.id, co_id=co.id, po_id=po_id, pso_id=pso_id,
            strength=strength, provenance=provenance.for_new_row(user),
        )
        db.add(cell)
        old = None
    else:
        if cell.strength == strength:
            return cell
        old = cell.strength
        cell.strength = strength
        cell.provenance = provenance.after_edit(cell.provenance, old, user)
    db.flush()
    _record_edit(
        db, user, policy, before={**ids, "strength": old}, after={**ids, "strength": strength},
        summary=f"Set {label} to {strength}",
    )
    return cell


# ── Assessment scheme ───────────────────────────────────────────────────────

def _scheme(policy: CoursePolicy) -> list[dict]:
    return [dict(item) for item in (policy.assessment_scheme or []) if isinstance(item, dict)]


def _scheme_item(item: dict) -> dict:
    res = {key: (item.get(key) or "") for key in SCHEME_FIELDS}
    if item.get("type"):
        res["type"] = item["type"]
    # The scheme table's group heading (M3.4), kept only when there is one
    if (item.get("group") or "").strip():
        res["group"] = item["group"].strip()
    return res


def _card_has_data(db: Session, card_id: UUID) -> bool:
    has_q = (db.scalar(select(func.count(Question.id)).where(Question.assessment_id == card_id)) or 0) > 0
    has_m = (db.scalar(select(func.count(MarksUpload.id)).where(MarksUpload.assessment_id == card_id)) or 0) > 0
    return bool(has_q or has_m)


def _find_matching_cards(db: Session, policy: CoursePolicy, index: int, item_name: str) -> list[Assessment]:
    raw = dict(policy.raw_extraction or {})
    auto_info = dict(raw.get(AUTO_ASSESSMENTS_KEY) or {})
    if not auto_info:
        return []

    card_ids: list[UUID] = []
    for cid_str, meta in auto_info.items():
        try:
            cid = UUID(cid_str)
        except (ValueError, TypeError):
            continue
        if meta.get("scheme_index") == index:
            card_ids.append(cid)
        elif meta.get("scheme_index") is None:
            name = (meta.get("name") or "").strip().lower()
            clean = item_name.strip().lower()
            if name and (name == clean or name.startswith(clean + " ") or clean.startswith(name + " ")):
                card_ids.append(cid)

    if not card_ids:
        all_auto_ids = []
        for k in auto_info.keys():
            try:
                all_auto_ids.append(UUID(k))
            except (ValueError, TypeError):
                pass
        if all_auto_ids:
            clean = item_name.strip().lower()
            matched = db.scalars(
                select(Assessment).where(
                    Assessment.class_id == policy.class_id,
                    Assessment.id.in_(all_auto_ids),
                    func.lower(Assessment.name).in_([clean, clean + " 1", clean + " 2"]),
                )
            ).all()
            return list(matched)
        return []

    return list(db.scalars(select(Assessment).where(Assessment.class_id == policy.class_id, Assessment.id.in_(card_ids))).all())


def add_scheme_item(db: Session, user: User, course_policy_id: UUID, data: dict) -> list[dict]:
    policy = _editable_policy(db, user, course_policy_id)
    scheme = _scheme(policy)
    item = _scheme_item(data)
    new_index = len(scheme)
    scheme.append(item)
    policy.assessment_scheme = scheme

    # Card creation (DEC-60); none for the TEE (T4.1b, DEC-91)
    item_name = _tidy_name(item.get("assessment_type") or "Assessment")
    item_type = item.get("type") or map_assessment_type(item_name)[0]
    if not is_term_end(item_name, item_type) and not _AGGREGATE_RE.match(item_name):
        raw_marks, _ = _parse_marks(item.get("weightage", ""), item.get("rules", ""))
        extraction_date = (
            policy.created_at.astimezone().date() if policy.created_at else date.today()
        )
        assessment = Assessment(
            class_id=policy.class_id,
            name=item_name,
            type=item_type,
            total_marks=raw_marks,
            date=extraction_date,
            status="CREATED",
        )
        db.add(assessment)
        db.flush()
        set_default_cos(db, assessment, policy)

        raw = dict(policy.raw_extraction or {})
        auto_info = dict(raw.get(AUTO_ASSESSMENTS_KEY) or {})
        auto_info[str(assessment.id)] = {
            "scheme_index": new_index,
            "name": assessment.name,
            "type": assessment.type,
            "scaled_marks": None,
            "note": None,
            "type_flagged": False,
        }
        raw[AUTO_ASSESSMENTS_KEY] = auto_info
        policy.raw_extraction = raw

        audit.record(
            db, user, "assessment.create", assessment,
            after={"name": assessment.name, "type": assessment.type, "total_marks": assessment.total_marks, "source": "course_policy"},
            class_id=policy.class_id,
            summary=f"Created assessment {assessment.name} from course policy",
        )
    _follow_scheme(db, policy)
    _record_edit(
        db, user, policy, before=None, after={"item": "assessment_scheme", "index": new_index, **item},
        summary=f"Added {item['assessment_type'] or 'an item'} to the assessment scheme",
    )
    return scheme


def _scheme_index(scheme: list[dict], index: int) -> None:
    if not 0 <= index < len(scheme):
        raise NotFoundError(f"Assessment scheme item {index} not found.")


def update_scheme_item(db: Session, user: User, course_policy_id: UUID, index: int, fields: dict) -> list[dict]:
    policy = _editable_policy(db, user, course_policy_id)
    scheme = _scheme(policy)
    _scheme_index(scheme, index)
    current = scheme[index]
    before, after = {}, {}
    for key in (*SCHEME_FIELDS, "type", "group"):
        if key in fields and (fields[key] or "") != (current.get(key) or ""):
            before[key] = current.get(key)
            after[key] = fields[key] or ""
    if not after:
        return scheme
    updated_item = {**current, **after}
    if not (updated_item.get("group") or "").strip():
        updated_item.pop("group", None)          # a cleared group is no group (M3.4)
    scheme[index] = updated_item
    policy.assessment_scheme = scheme

    # Card sync (DEC-60): updates matching auto-created cards when no QP or marks yet
    old_name = current.get("assessment_type") or f"item {index + 1}"
    matching_cards = _find_matching_cards(db, policy, index, old_name)
    warnings: list[str] = []
    new_raw_marks, _ = _parse_marks(updated_item.get("weightage", ""), updated_item.get("rules", ""))
    new_name = _tidy_name(updated_item.get("assessment_type") or "")
    new_type = updated_item.get("type") or (map_assessment_type(new_name)[0] if new_name else None)

    raw = dict(policy.raw_extraction or {})
    auto_info = dict(raw.get(AUTO_ASSESSMENTS_KEY) or {})

    for card in matching_cards:
        if _card_has_data(db, card.id):
            warnings.append(f"Assessment card '{card.name}' has existing data and was not changed.")
        else:
            card_before = {"name": card.name, "type": card.type, "total_marks": card.total_marks}
            if new_name:
                card.name = new_name
            if new_type:
                card.type = new_type
            if new_raw_marks is not None:
                card.total_marks = new_raw_marks
            db.flush()
            if str(card.id) in auto_info:
                auto_info[str(card.id)]["name"] = card.name
                auto_info[str(card.id)]["type"] = card.type
                auto_info[str(card.id)]["scheme_index"] = index
            audit.record(
                db, user, "assessment.update", card,
                before=card_before,
                after={"name": card.name, "type": card.type, "total_marks": card.total_marks},
                class_id=policy.class_id,
                summary=f"Updated assessment {card.name} from course policy scheme edit",
            )

    warning_text = "; ".join(warnings) if warnings else None
    if warning_text:
        policy.assessment_warning = warning_text
        raw["assessment_warning"] = warning_text
    else:
        policy.assessment_warning = None
        raw.pop("assessment_warning", None)
    raw[AUTO_ASSESSMENTS_KEY] = auto_info
    policy.raw_extraction = raw

    _follow_scheme(db, policy)
    _record_edit(
        db, user, policy,
        before={"item": "assessment_scheme", "index": index, **before},
        after={"item": "assessment_scheme", "index": index, **after},
        summary=f"Edited {old_name} in the assessment scheme ({', '.join(after)})",
    )
    return scheme


def delete_scheme_item(db: Session, user: User, course_policy_id: UUID, index: int) -> list[dict]:
    policy = _editable_policy(db, user, course_policy_id)
    scheme = _scheme(policy)
    _scheme_index(scheme, index)
    removed = scheme.pop(index)
    policy.assessment_scheme = scheme

    # Card sync (DEC-60): deletes matching auto-created cards when no QP or marks yet
    removed_name = removed.get("assessment_type") or f"item {index + 1}"
    matching_cards = _find_matching_cards(db, policy, index, removed_name)
    warnings: list[str] = []

    raw = dict(policy.raw_extraction or {})
    auto_info = dict(raw.get(AUTO_ASSESSMENTS_KEY) or {})

    for card in matching_cards:
        if _card_has_data(db, card.id):
            warnings.append(f"Assessment card '{card.name}' has existing data and was not deleted.")
        else:
            card_name = card.name
            auto_info.pop(str(card.id), None)
            db.delete(card)
            db.flush()
            audit.record(
                db, user, "assessment.delete", card,
                before={"name": card_name},
                class_id=policy.class_id,
                summary=f"Deleted assessment {card_name} from course policy scheme edit",
            )

    # Shift indices of remaining auto_info entries
    for cid_str, meta in auto_info.items():
        s_idx = meta.get("scheme_index")
        if s_idx is not None and s_idx > index:
            meta["scheme_index"] = s_idx - 1

    warning_text = "; ".join(warnings) if warnings else None
    if warning_text:
        policy.assessment_warning = warning_text
        raw["assessment_warning"] = warning_text
    else:
        policy.assessment_warning = None
        raw.pop("assessment_warning", None)
    raw[AUTO_ASSESSMENTS_KEY] = auto_info
    policy.raw_extraction = raw

    _follow_scheme(db, policy)
    _record_edit(
        db, user, policy, before={"item": "assessment_scheme", "index": index, **_scheme_item(removed)}, after=None,
        summary=f"Removed {removed.get('assessment_type') or 'an item'} from the assessment scheme",
    )
    return scheme


# ── COs tested by each assessment (the CO x assessment table, M2.4) ─────────

def _follow_scheme(db: Session, policy: CoursePolicy) -> None:
    """After a scheme edit (rows added, renamed, removed): the table's rows
    are matched to the scheme as it is now, and the no-paper cards follow."""
    if policy.assessment_co_map is not None:
        policy.assessment_co_map = rematch(policy.assessment_co_map, policy.assessment_scheme)
        db.flush()
    apply_assessment_co_map(db, policy)


def set_assessment_co_map(db: Session, user: User, course_policy_id: UUID, entries: list[dict]) -> CoursePolicy:
    """Replaces the whole CO x assessment table (M2.4). Each entry: the
    component as written, its scheme row and card, the COs it tests (codes
    of this course policy's COs, else 422). A changed row becomes 'manual'
    (provenance keeps the extracted value); a new one is 'manual' too.
    Locked when verified (409); owner or admin (else 404). One cp.edit
    entry with the CO codes only; the no-paper cards follow."""
    policy = _editable_policy(db, user, course_policy_id)
    by_number = {}
    for co in policy.course_outcomes:
        n = co_number(co.code)
        if n is not None:
            by_number.setdefault(n, co.code)
    old_entries = list(policy.assessment_co_map or [])
    old_by_key = {(component_key(e.get("component")), e.get("card")): e for e in old_entries}

    new_entries: list[dict] = []
    for raw_entry in entries:
        component = (raw_entry.get("component") or "").strip()
        if not component:
            raise InvalidInputError("Every row needs the assessment's name.", details={"field": "component"})
        codes: list[str] = []
        for code in raw_entry.get("co_codes") or []:
            n = co_number(code)
            if n is None or n not in by_number:
                raise InvalidInputError(f"{code} is not a CO of this course policy.", details={"field": "co_codes"})
            if by_number[n] not in codes:
                codes.append(by_number[n])
        codes.sort(key=lambda c: (co_number(c) or 0, c))
        old = old_by_key.get((component_key(component), raw_entry.get("card")))
        if old is not None and sorted(old.get("co_codes") or []) == sorted(codes):
            prov = old.get("provenance")
        elif old is not None:
            prov = provenance.after_edit(old.get("provenance"), list(old.get("co_codes") or []), user)
        else:
            prov = provenance.for_new_row(user)
        new_entries.append({
            "component": component, "scheme_index": raw_entry.get("scheme_index"), "card": raw_entry.get("card"),
            "co_codes": codes, "provenance": prov,
        })
    new_entries = rematch(new_entries, policy.assessment_scheme) or []

    summary_of = lambda items: {(e.get("card") or e.get("component")): list(e.get("co_codes") or []) for e in items}  # noqa: E731
    before, after = summary_of(old_entries), summary_of(new_entries)
    if policy.assessment_co_map is not None and before == after:
        return policy
    policy.assessment_co_map = new_entries
    db.flush()
    applied = apply_assessment_co_map(db, policy)
    _record_edit(
        db, user, policy,
        before={"item": "assessment_co_map", "co_codes": before if old_entries else None},
        after={
            "item": "assessment_co_map", "co_codes": after,
            **({"cards_cos_updated": applied["changed"]} if applied["changed"] else {}),
        },
        summary=f"Set the COs tested by each assessment ({len(new_entries)} row{'' if len(new_entries) == 1 else 's'})",
    )
    return get_course_policy(db, user, course_policy_id)


# ── Validation ──────────────────────────────────────────────────────────────

def validate(db: Session, user: User, course_policy_id: UUID) -> dict:
    policy = get_course_policy(db, user, course_policy_id)
    return review_validation.validate_course_policy(db, policy)
