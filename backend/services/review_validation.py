"""Validation of a Course Policy and of a Question Paper before it can be
verified (T2.1). The rules are the Phase 2 validation table in
docs/PLAN.md.

Both checks return {"errors": [...], "warnings": [...]}, each item
{"code", "message", "ref"}: `code` is a stable UPPER_SNAKE name, `message`
is shown to the teacher, `ref` points at the row it is about —
{"kind", "id", "label"} (kind: course_policy, course_outcome,
program_outcome, program_specific_outcome, mapping, question,
question_group, assessment) — or None.

Errors block verifying (POST …/approve answers 409 with the list);
warnings never do. Nothing here writes to the database.
"""

import re
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from models import (
    Assessment,
    Class,
    Course,
    CourseOutcome,
    CoursePolicy,
    Question,
    QuestionCOMapping,
    QuestionGroup,
)
from modules.cp.assessment_co_map import co_number, entry_for_card
from modules.cp.assessment_scheme import build_assessment_components, is_term_end, scheme_total_check
from modules.qp.qp_sets import compare_sets
from modules.marks.marks_normalizer import normalize_question_id
from services.question_numbers import group_label, sort_questions

# A hyphen or space between the letters and the number is fine ("CO-1",
# "PO 2", T2.4): codes are compared by kind + number (`code_key`)
_SEP = r"[\s\-\u2010-\u2015]*"
CODE_PATTERNS = {
    "course_outcome": re.compile(rf"^CO{_SEP}\d+$"),
    "program_outcome": re.compile(rf"^PO{_SEP}\d+$"),
    "program_specific_outcome": re.compile(rf"^PSO{_SEP}\d+$"),
}
CODE_EXAMPLES = {"course_outcome": "CO1", "program_outcome": "PO1", "program_specific_outcome": "PSO1"}
_KIND_NOUN = {"course_outcome": "CO", "program_outcome": "PO", "program_specific_outcome": "PSO"}

STANDARD_POS = [f"PO{i}" for i in range(1, 13)]


def code_key(kind: str, code: Optional[str]) -> str:
    """The code as kind + number: "CO-1", "co 1", "CO01" -> "CO1". A code that
    is not well formed is returned upper-cased as it is."""
    text = (code or "").strip().upper()
    if CODE_PATTERNS[kind].match(text):
        return _KIND_NOUN[kind] + str(int(re.sub(r"\D", "", text)))
    return text


DOMINANT_CO_SHARE = Decimal("0.6")
HALF = Decimal("0.5")


def _item(code: str, message: str, ref: Optional[dict] = None) -> dict:
    return {"code": code, "message": message, "ref": ref}


def _ref(kind: str, id: Any = None, label: Optional[str] = None) -> dict:
    return {"kind": kind, "id": id, "label": label}


def _marks_text(value) -> str:
    value = Decimal(value)
    return str(value.quantize(Decimal(1))) if value == value.to_integral() else str(value.normalize())


def list_text(labels: list[str]) -> str:
    """"PO2, PO5 and Q4"."""
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]


# ── Course Policy ───────────────────────────────────────────────────────────

def validate_course_policy(db: Session, policy: CoursePolicy) -> dict:
    """`policy` with its COs, POs, PSOs and mapping cells loaded
    (course_policy_service.get_course_policy does that)."""
    errors: list[dict] = []
    warnings: list[dict] = []

    outcomes = {
        "course_outcome": list(policy.course_outcomes),
        "program_outcome": list(policy.program_outcomes),
        "program_specific_outcome": list(policy.program_specific_outcomes),
    }

    if not outcomes["course_outcome"]:
        errors.append(_item(
            "NO_COURSE_OUTCOMES", "Add at least one course outcome (CO).",
            _ref("course_policy", policy.id),
        ))

    for kind, rows in outcomes.items():
        noun = _KIND_NOUN[kind]
        counts = Counter(code_key(kind, row.code) for row in rows)
        for row in rows:
            code = (row.code or "").strip()
            ref = _ref(kind, row.id, code)
            if not CODE_PATTERNS[kind].match(code.upper()):
                errors.append(_item(
                    "MALFORMED_CODE",
                    f"\"{code}\" is not a valid {noun} code; use the form {CODE_EXAMPLES[kind]}.",
                    ref,
                ))
            if counts[code_key(kind, code)] > 1:
                errors.append(_item("DUPLICATE_CODE", f"{code} is used more than once.", ref))
        if kind == "course_outcome":
            for row in rows:
                if not (row.description or "").strip():
                    errors.append(_item(
                        "CO_DESCRIPTION_MISSING", f"{row.code} has no description.",
                        _ref(kind, row.id, row.code),
                    ))

    co_by_id = {row.id: row for row in outcomes["course_outcome"]}
    po_by_id = {row.id: row for row in outcomes["program_outcome"]}
    pso_by_id = {row.id: row for row in outcomes["program_specific_outcome"]}
    cos_with_po = set()
    for cell in policy.co_po_mappings:
        co = co_by_id.get(cell.co_id)
        target = po_by_id.get(cell.po_id) if cell.po_id else pso_by_id.get(cell.pso_id)
        label = f"{co.code if co else '?'} → {target.code if target else '?'}"
        ref = _ref("mapping", cell.id, label)
        if co is None or target is None:
            errors.append(_item(
                "MAPPING_TARGET_MISSING", f"The mapping {label} points to a CO, PO or PSO that does not exist.", ref,
            ))
        if cell.strength not in (1, 2, 3):
            errors.append(_item(
                "STRENGTH_OUT_OF_RANGE", f"The mapping {label} has strength {cell.strength}; use 1, 2 or 3.", ref,
            ))
        if co is not None and cell.po_id and target is not None:
            cos_with_po.add(co.id)

    for raw in (policy.raw_extraction or {}).get("validation", {}).get("invalid_co_po_strengths", []):
        errors.append(_item(
            "STRENGTH_OUT_OF_RANGE", f"Invalid mapping strength: {raw}; use 1, 2 or 3.",
            _ref("mapping", None, str(raw)),
        ))

    # Duplicate CO / PO / PSO codes in the document: the first kept (M3.6, B-25)
    for dup in (policy.raw_extraction or {}).get("duplicate_outcome_codes") or []:
        kind = dup.get("kind") or "course_outcome"
        step = "COs" if kind == "course_outcome" else "POs & PSOs"
        warnings.append(_item(
            "DUPLICATE_CODE",
            f"{dup.get('code')} appears twice in the course policy; the first one was kept. Check the {step} step.",
            _ref(kind, None, dup.get("code")),
        ))

    # The mapping's legend (M3.5, DEC-114)
    legend = (policy.raw_extraction or {}).get("mapping_legend") or {}
    if legend.get("status") == "reversed":
        warnings.append(_item(
            "MAPPING_LEGEND_REVERSED",
            "This course policy's legend says 1 = High. AttainX uses 3 = High, so the levels were flipped "
            "— check the CO-PO mapping step.",
            _ref("mapping", None, legend.get("text")),
        ))
    elif legend.get("status") == "missing":
        warnings.append(_item(
            "MAPPING_LEGEND_MISSING", "No mapping legend found; levels read as 3 = High.", _ref("mapping"),
        ))

    for co in outcomes["course_outcome"]:
        if co.id not in cos_with_po:
            warnings.append(_item(
                "CO_WITHOUT_PO", f"{co.code} is not mapped to any PO.",
                _ref("course_outcome", co.id, co.code),
            ))

    # Missing parts, e.g. of a course policy entered by hand (T2.5); warnings only
    if not outcomes["program_outcome"]:
        warnings.append(_item(
            "NO_PROGRAM_OUTCOMES", "Add the program outcomes (PO1, PO2 …).", _ref("course_policy", policy.id),
        ))
    if not (policy.assessment_scheme or []):
        warnings.append(_item(
            "NO_ASSESSMENT_SCHEME", "Add the assessment scheme (one row per assessment).",
            _ref("course_policy", policy.id),
        ))
    # The card-making components should add up to the ICA row (NEW-15)
    total_check = scheme_total_check(policy.assessment_scheme)
    if total_check and total_check["components_total"] != total_check["total_marks"]:
        warnings.append(_item(
            "SCHEME_TOTAL_MISMATCH",
            f"The components add up to {_marks_text(total_check['components_total'])} marks but "
            f"{total_check['name']} is {_marks_text(total_check['total_marks'])} marks.",
            _ref("course_policy", policy.id, total_check["name"]),
        ))

    po_codes = sorted(
        {code_key("program_outcome", row.code) for row in outcomes["program_outcome"]},
        key=lambda c: (len(c), c),
    )
    if po_codes != STANDARD_POS:
        warnings.append(_item(
            "NONSTANDARD_PO_LIST",
            "The program outcomes are not exactly PO1–PO12"
            + (f" (found {', '.join(po_codes)})." if po_codes else " (there are none)."),
            _ref("course_policy", policy.id),
        ))

    course_code = db.scalar(
        select(Course.code).join(Class, Class.course_id == Course.id).where(Class.id == policy.class_id)
    )
    if policy.course_code and course_code and _squash(policy.course_code) != _squash(course_code):
        warnings.append(_item(
            "COURSE_CODE_MISMATCH",
            f"The course code in the document ({policy.course_code}) differs from the course's code ({course_code}).",
            _ref("course_policy", policy.id, policy.course_code),
        ))

    if not outcomes["program_specific_outcome"]:
        warnings.append(_item(
            "NO_PSOS", "There are no program-specific outcomes (PSOs).", _ref("course_policy", policy.id),
        ))

    warnings.extend(_co_map_warnings(db, policy))
    return {"errors": errors, "warnings": warnings}


CO_MAP_TABLE = "the \"Assessments and Mapping to Course Outcomes\" table"


def _co_map_warnings(db: Session, policy: CoursePolicy) -> list[dict]:
    """The CO x assessment table against the scheme and the cards (M2.4)."""
    from services.assessment_service import apply_assessment_co_map

    out: list[dict] = []
    entries = policy.assessment_co_map
    if entries is not None:
        cards, _ = build_assessment_components(policy.assessment_scheme)
        for card in cards:
            if entry_for_card(entries, card["name"], card["scheme_index"]) is None:
                out.append(_item(
                    "ASSESSMENT_NOT_IN_CO_MAP",
                    f"{card['name']} has no row in {CO_MAP_TABLE}; it tests all COs until you tick its COs.",
                    _ref("course_policy", policy.id, card["name"]),
                ))
        for entry in entries:
            if entry.get("scheme_index") is None and not is_term_end(entry.get("component")):
                out.append(_item(
                    "CO_MAP_ROW_UNMATCHED",
                    f"\"{entry.get('component')}\" in {CO_MAP_TABLE} matches no assessment of the scheme.",
                    _ref("course_policy", policy.id, entry.get("component")),
                ))
    for held in apply_assessment_co_map(db, policy, write=False)["held"]:
        out.append(_item(
            "CO_MAP_NOT_APPLIED",
            f"{held['name']} has verified marks or results, so its COs were not changed to "
            f"{', '.join(held['co_codes'])} from {CO_MAP_TABLE}. Change them on the card if needed.",
            _ref("assessment", held["assessment_id"], held["name"]),
        ))
    return out


def _squash(code: str) -> str:
    return re.sub(r"[\s\-_]", "", code).upper()


# ── Question Paper ──────────────────────────────────────────────────────────

def load_question_paper(db: Session, assessment_id: UUID) -> tuple[list[Question], list[QuestionGroup]]:
    # Question-number order, whatever display_order was saved (NEW-19)
    questions = sort_questions(db.scalars(
        select(Question)
        .where(Question.assessment_id == assessment_id)
        .options(selectinload(Question.co_mappings).selectinload(QuestionCOMapping.course_outcome))
    ))
    groups = list(db.scalars(
        select(QuestionGroup).where(QuestionGroup.assessment_id == assessment_id)
        .order_by(QuestionGroup.created_at)
    ))
    return questions, groups


def question_paper_total(questions: list[Question], groups: list[QuestionGroup]) -> Decimal:
    """Marks a student can score on the paper: every compulsory question,
    plus the best `choose_count` members of each optional group. A question
    with sub-parts counts as its sub-parts (its own marks are not added)."""
    return _paper_structure(questions, groups)["total"]


def _paper_structure(questions: list[Question], groups: list[QuestionGroup]) -> dict:
    children: dict[Optional[UUID], list[Question]] = defaultdict(list)
    ids = {q.id for q in questions}
    for q in questions:
        # A parent outside this paper would be a data error; treat as top level
        children[q.parent_question_id if q.parent_question_id in ids else None].append(q)
    group_by_id = {g.id: g for g in groups}
    mixed_groups: set[UUID] = set()

    def level_total(level: list[Question], seen: frozenset) -> Decimal:
        total = Decimal(0)
        by_group: dict[UUID, list[Decimal]] = defaultdict(list)
        for q in level:
            marks = effective(q, seen)
            group = group_by_id.get(q.group_id)
            if group is None:
                total += marks
            else:
                by_group[group.id].append(marks)
        for group_id, member_marks in by_group.items():
            group = group_by_id[group_id]
            all_members = [q for q in questions if q.group_id == group_id]
            if len(all_members) != len(member_marks):
                mixed_groups.add(group_id)
            total += sum(sorted(member_marks, reverse=True)[: group.choose_count], Decimal(0))
        return total

    def effective(q: Question, seen: frozenset) -> Decimal:
        subs = children.get(q.id) or []
        if not subs or q.id in seen:
            return Decimal(q.max_marks or 0)
        return level_total(subs, seen | {q.id})

    total = level_total(children.get(None, []), frozenset())
    return {"total": total, "children": children, "mixed_groups": mixed_groups}


def validate_question_paper(db: Session, assessment: Assessment) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []
    questions, groups = load_question_paper(db, assessment.id)

    if not questions:
        errors.append(_item(
            "NO_QUESTIONS", "Add at least one question.", _ref("assessment", assessment.id, assessment.name),
        ))
        return {"errors": errors, "warnings": warnings}

    def qref(q: Question) -> dict:
        return _ref("question", q.id, q.question_no)

    numbers = Counter(normalize_question_id(q.question_no) or q.question_no.strip() for q in questions)
    for q in questions:
        if numbers[normalize_question_id(q.question_no) or q.question_no.strip()] > 1:
            errors.append(_item("DUPLICATE_QUESTION_NO", f"Question number {q.question_no} is used more than once.", qref(q)))

    for q in questions:
        if q.max_marks is None or Decimal(q.max_marks) <= 0:
            errors.append(_item("MARKS_NOT_POSITIVE", f"{q.question_no} must have marks above 0.", qref(q)))

    structure = _paper_structure(questions, groups)
    children = structure["children"]
    # A question with sub-parts is scored through them (DEC-67): it needs no CO,
    # and any CO it still has is ignored; only the leaves need one
    for q in questions:
        tagged = [m for m in q.co_mappings if m.course_outcome is not None]
        if not children.get(q.id) and not tagged:
            errors.append(_item("QUESTION_WITHOUT_CO", f"{q.question_no} has no CO.", qref(q)))

    members: dict[UUID, list[Question]] = defaultdict(list)
    for q in questions:
        if q.group_id is not None:
            members[q.group_id].append(q)
    for group in groups:
        count = len(members.get(group.id, []))
        label = group_label([q.question_no for q in members.get(group.id, [])]) or group.label
        ref = _ref("question_group", group.id, label)
        if count < 2 or not 1 <= group.choose_count <= count - 1:
            errors.append(_item(
                "INVALID_GROUP_RULE",
                f"Optional group {label} asks for {group.choose_count} of {count} question"
                f"{'' if count == 1 else 's'}; it needs at least 2 questions and a number from 1 to one less than that.",
                ref,
            ))
        if group.id in structure["mixed_groups"]:
            errors.append(_item(
                "GROUP_MIXED_LEVELS",
                f"Optional group {label} mixes questions with sub-parts of other questions; "
                "its questions must sit at the same level.",
                ref,
            ))

    # ── warnings ──
    total = structure["total"]
    if assessment.total_marks is not None and total != Decimal(assessment.total_marks):
        warnings.append(_item(
            "TOTAL_MARKS_MISMATCH",
            f"The questions add up to {_marks_text(total)} marks (compulsory questions plus the best of each "
            f"optional group) but the assessment is out of {_marks_text(assessment.total_marks)}."
            # A paper over its max with no optional group usually has optional questions not marked as such
            + (" If some questions are optional, add a group in this step."
               if total > Decimal(assessment.total_marks) and not groups else ""),
            _ref("assessment", assessment.id, assessment.name),
        ))

    for q in questions:
        if q.max_marks is not None and Decimal(q.max_marks) > 0 and Decimal(q.max_marks) % HALF != 0:
            warnings.append(_item(
                "MARKS_NOT_HALF_STEPS", f"{q.question_no} has {_marks_text(q.max_marks)} marks, not a step of 0.5.", qref(q),
            ))

    # Set A / B (M2.5): the other sets must share the primary's structure.
    # Their CO tags may differ — each student is scored with their own set's
    # COs (M2.5b, DEC-112) — so a CO difference is an info note in the
    # Compare panel, not a warning
    for comparison in question_set_comparisons(assessment, questions, groups, children):
        label = comparison["label"]
        for message in comparison["errors"]:
            errors.append(_item("QP_SET_STRUCTURE", message, _ref("question_set", label, f"Set {label}")))

    # A CO the course policy's CO x assessment table does not tick for this card (M2.4)
    entry = _co_map_entry_of(db, assessment)
    if entry is not None and entry.get("co_codes"):
        allowed = {co_number(c) for c in entry["co_codes"]}
        allowed_text = ", ".join(entry["co_codes"])
        for q in questions:
            if children.get(q.id):
                continue
            outside = sorted(
                {m.course_outcome.code for m in q.co_mappings
                 if m.course_outcome is not None and co_number(m.course_outcome.code) not in allowed},
                key=lambda c: (co_number(c) or 0, c),
            )
            if outside:
                warnings.append(_item(
                    "CO_NOT_IN_ASSESSMENT_MAP",
                    f"{q.question_no} is tagged {', '.join(outside)}, but the course policy maps "
                    f"{entry.get('component')} to {allowed_text} only.",
                    qref(q),
                ))

    second_co = db.scalar(
        select(CourseOutcome.id).where(CourseOutcome.class_id == assessment.class_id).offset(1).limit(1)
    )
    if second_co is not None:  # with a single CO, it holds all marks by definition
        per_co: dict[str, Decimal] = defaultdict(Decimal)
        co_ids: dict[str, UUID] = {}
        for q in questions:
            tagged = [m.course_outcome for m in q.co_mappings if m.course_outcome is not None]
            if children.get(q.id) or not tagged or q.max_marks is None:
                continue
            # A question tagged with several COs splits its marks between them
            share = Decimal(q.max_marks) / len(tagged)
            for co in tagged:
                per_co[co.code] += share
                co_ids[co.code] = co.id
        tagged_total = sum(per_co.values(), Decimal(0))
        if tagged_total > 0:
            for code, marks in sorted(per_co.items()):
                if marks / tagged_total > DOMINANT_CO_SHARE:
                    warnings.append(_item(
                        "CO_DOMINATES",
                        f"{code} carries {round(marks / tagged_total * 100)}% of the marks (more than 60%).",
                        _ref("course_outcome", co_ids[code], code),
                    ))

    return {"errors": errors, "warnings": warnings}


def question_set_comparisons(
    assessment: Assessment, questions: list[Question], groups: list[QuestionGroup], children: Optional[dict] = None,
) -> list[dict]:
    """Each non-primary set of the paper against the primary (the questions
    rows): [{"label", "primary_label", "errors", "warnings", "rows"}] (M2.5)."""
    sets = assessment.qp_sets or []
    others = [s for s in sets if not s.get("primary")]
    if not others:
        return []
    primary_label = next((s.get("label") for s in sets if s.get("primary")), "A")
    if children is None:
        children = _paper_structure(questions, groups)["children"]
    leaves = [
        {
            "question_no": q.question_no,
            "marks": q.max_marks,
            "co_codes": sorted(
                (m.course_outcome.code for m in q.co_mappings if m.course_outcome is not None),
                key=lambda c: (len(c), c),
            ),
        }
        for q in questions
        if not children.get(q.id) and not (q.raw_data or {}).get("is_parent_total")
    ]
    by_id = {q.id: q for q in questions}
    primary_groups = [
        {"members": [by_id[qid].question_no for qid in by_id if by_id[qid].group_id == g.id], "choose_count": g.choose_count}
        for g in groups
    ]
    primary = {"label": primary_label, "questions": leaves, "groups": primary_groups}
    out = []
    for other in others:
        result = compare_sets(primary, {"label": other.get("label"), "questions": other.get("questions") or []})
        out.append({"label": other.get("label"), "primary_label": primary_label, **result})
    return out


def _co_map_entry_of(db: Session, assessment: Assessment) -> Optional[dict]:
    """The CO x assessment table's row for this card (M2.4), or None."""
    from services.assessment_service import co_map_entry

    policy = db.scalar(
        select(CoursePolicy).where(CoursePolicy.class_id == assessment.class_id)
        .order_by(CoursePolicy.created_at.desc()).limit(1)
    )
    return co_map_entry(policy, assessment)


def blocking_message(errors: list[dict], what: str) -> str:
    """"Fix 2 problems before verifying the course policy: CO3 has no description; …"."""
    count = len(errors)
    shown = "; ".join(e["message"].rstrip(".") for e in errors[:3])
    more = f"; and {count - 3} more" if count > 3 else ""
    return f"Fix {count} problem{'' if count == 1 else 's'} before verifying the {what}: {shown}{more}."

