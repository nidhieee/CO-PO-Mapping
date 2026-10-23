"""Turns a Course Policy's extracted `assessment_scheme` into the list of
assessment cards to create for the class (T0.12 / FEAT-01).

Pure functions only — no database access. Each scheme item is the raw
extraction shape `{"assessment_type", "weightage", "rules"}`; the output is
one component per assessment card:

    {"name", "type", "total_marks", "scaled_marks", "type_flagged", "note"}

`total_marks` is the raw maximum marks. When the scheme scales a component
(e.g. "100 marks scaled down to 50") the scaled value goes in
`scaled_marks`, never in `total_marks`.

Every row makes its card(s) except the term-end exam (TEE / end-term /
Final Exam): it is not part of attainment and never gets a card (T4.1b).
"""

import difflib
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

# Must stay a subset of schemas.assessment.AssessmentType.
QUESTION_PAPER_TYPES = ("Mid-Term", "Quiz", "Final Exam")
MARKS_ONLY_TYPES = (
    "Project", "Assignment", "Lab Exam", "Presentation", "Research",
    "Tutorial", "Practical", "Class Participation",
)
ALLOWED_TYPES = QUESTION_PAPER_TYPES + MARKS_ONLY_TYPES
FALLBACK_TYPE = "Mid-Term"

# The term-end exam (TEE): no card, no marks, never in attainment (T4.1b)
TERM_END_TYPE = "Final Exam"
_TERM_END_NAME_RE = re.compile(
    r"\btee\b|\bese\b|term[\s-]*end|end[\s-]*(?:sem(?:ester)?|term)\b|semester[\s-]*end|"
    r"final\s*(?:exam|examination|assessment)\b|university\s*exam",
    re.IGNORECASE,
)


def is_term_end(name: Optional[str], assessment_type: Optional[str] = None) -> bool:
    """The term-end exam: type Final Exam, or a name such as "TEE",
    "Term End Examination (TEE)", "End Term", "End Sem" or "Final Exam"."""
    return assessment_type == TERM_END_TYPE or bool(_TERM_END_NAME_RE.search(name or ""))


NO_SCHEME_WARNING = (
    "No assessment scheme found in the course policy — add assessments manually"
)

# First match wins, so the more specific rules come first ("Lab Exam + Viva"
# must not fall through to the generic "exam" rule).
_TYPE_RULES: list[tuple[str, str]] = [
    (r"participation|attendance", "Class Participation"),
    (r"quiz", "Quiz"),
    (r"project", "Project"),
    (r"presentation|seminar|case\s*study", "Presentation"),
    (r"viva|lab\s*exam|practical\s*exam", "Lab Exam"),
    (r"\blab|practical|experiment", "Practical"),
    (r"assignment|home\s*work", "Assignment"),
    (r"tutorial", "Tutorial"),
    (r"research|review\s*paper|term\s*paper", "Research"),
    (r"\btee\b|\bese\b|term[\s-]*end|end[\s-]*(?:sem|term)|semester[\s-]*end|final|university\s*exam", "Final Exam"),
    (r"test|mid[\s-]*(?:term|sem)|\bexam|\bct\s*-?\s*\d*\b", "Mid-Term"),
]

# Rows that total up other components rather than being an assessment.
_AGGREGATE_RE = re.compile(
    r"^\s*(?:(?:grand\s+)?total\b|ica\b|internal\s+continuous\s+assessment|"
    r"(?:internal|continuous)\s+assessment\b)",
    re.IGNORECASE,
)

# The aggregate that the card-making components add up to (NEW-15)
_ICA_RE = re.compile(
    r"^\s*(?:ica\b|internal\s+continuous\s+assessment|(?:internal|continuous)\s+assessment\b)",
    re.IGNORECASE,
)


def is_aggregate(name: Optional[str]) -> bool:
    """A row that totals up other components (ICA, Total): it makes no card."""
    return bool(_AGGREGATE_RE.match(name or ""))


_NUMBER = r"(\d+(?:\.\d+)?)"
_SCALE_TO_RE = re.compile(
    rf"(?:scaled?|converted|reduced|normali[sz]ed|brought)\s*(?:down\s*)?to\s*{_NUMBER}",
    re.IGNORECASE,
)
_ARROW_RE = re.compile(rf"{_NUMBER}\s*(?:marks?\s*)?(?:→|->|=>)\s*{_NUMBER}")
_RAW_THEN_SCALE_RE = re.compile(
    rf"{_NUMBER}\s*marks?[^.;]*?(?:scaled?|converted|reduced|normali[sz]ed|brought)"
    rf"\s*(?:down\s*)?to\s*{_NUMBER}",
    re.IGNORECASE,
)
_EACH_RE = re.compile(rf"{_NUMBER}\s*marks?\s*each", re.IGNORECASE)
_NUMBERED_NAME_RE = re.compile(r"^(.*?\D)\s*(\d+)\s*(?:and|&|,|/)\s*(\d+)\s*$", re.IGNORECASE)
_COUNT_WORDS = {"two": 2, "three": 3, "four": 4, "2": 2, "3": 3, "4": 4}
_COUNT_RE = re.compile(r"\b(two|three|four|[234])\b", re.IGNORECASE)


def _to_decimal(text: Optional[str]) -> Optional[Decimal]:
    if text is None:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _parse_marks(weightage: str, rules: str) -> tuple[Optional[Decimal], Optional[Decimal]]:
    """Returns (raw max marks, scaled marks or None)."""
    raw: Optional[Decimal] = None
    scaled: Optional[Decimal] = None

    arrow = _ARROW_RE.search(weightage)
    if arrow:
        raw, scaled = _to_decimal(arrow.group(1)), _to_decimal(arrow.group(2))
    else:
        first = re.search(rf"{_NUMBER}\s*(%?)", weightage)
        # A bare percentage is a weight, not a number of marks.
        if first and not (first.group(2) and "mark" not in weightage.lower()):
            raw = _to_decimal(first.group(1))
        scale = _SCALE_TO_RE.search(weightage)
        if scale:
            scaled = _to_decimal(scale.group(1))
        else:
            both = _RAW_THEN_SCALE_RE.search(rules)
            if both:
                raw, scaled = _to_decimal(both.group(1)), _to_decimal(both.group(2))

    if scaled is not None and scaled == raw:
        scaled = None
    return raw, scaled


def map_assessment_type(name: str) -> tuple[str, bool]:
    """Maps a scheme component name to an allowed assessment type.
    Returns (type, flagged); flagged means the type was a best guess."""
    lowered = name.lower()
    for pattern, assessment_type in _TYPE_RULES:
        if re.search(pattern, lowered):
            return assessment_type, False
    close = difflib.get_close_matches(
        lowered, [t.lower() for t in ALLOWED_TYPES], n=1, cutoff=0.5
    )
    if close:
        return next(t for t in ALLOWED_TYPES if t.lower() == close[0]), True
    return FALLBACK_TYPE, True


def _tidy_name(name: str) -> str:
    words = [w if any(c.isupper() for c in w) else w.capitalize() for w in name.split()]
    return " ".join(words)[:100]


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _split_names(name: str, raw: Optional[Decimal], rules: str) -> list[str]:
    """"Class test 1 and 2" -> ["Class test 1", "Class test 2"]; also splits
    "Class Test" when the rules say "Two tests ... 10 marks each" and the
    numbers add up to the component's marks."""
    numbered = _NUMBERED_NAME_RE.match(name)
    if numbered:
        base = numbered.group(1).strip()
        return [f"{base} {numbered.group(2)}", f"{base} {numbered.group(3)}"]

    each = _EACH_RE.search(rules)
    count = _COUNT_RE.search(rules)
    if each and count and raw is not None:
        n = _COUNT_WORDS[count.group(1).lower()]
        if _to_decimal(each.group(1)) * n == raw:
            return [f"{name} {i}" for i in range(1, n + 1)]
    return [name]


def build_assessment_components(scheme: Any) -> tuple[list[dict], list[str]]:
    """Returns (components, skipped) for a CP's assessment_scheme.

    The term-end exam (TEE) rows make no card; their names are in `skipped`.
    An empty or unreadable scheme yields ([], []). `skipped` lists scheme
    rows deliberately not turned into cards (totals such as "ICA")."""
    if not isinstance(scheme, list):
        return [], []

    components: list[dict] = []
    skipped: list[str] = []
    seen: set[str] = set()

    for index, item in enumerate(scheme):
        if not isinstance(item, dict):
            continue
        name = str(item.get("assessment_type") or item.get("tool") or item.get("name") or "").strip()
        if not name:
            continue
        if is_aggregate(name):
            skipped.append(name)
            continue
        weightage = str(item.get("weightage") or item.get("marks") or "")
        rules = str(item.get("rules") or "")
        raw, scaled = _parse_marks(weightage, rules)
        explicit_type = item.get("type") if isinstance(item, dict) else None
        if explicit_type and explicit_type in ALLOWED_TYPES:
            assessment_type, flagged = explicit_type, False
        else:
            assessment_type, flagged = map_assessment_type(name)

        if is_term_end(name, assessment_type):
            skipped.append(name)
            continue

        names = _split_names(name, raw, rules)
        split = len(names) > 1
        if split:
            each = _EACH_RE.search(rules)
            per_raw = _to_decimal(each.group(1)) if each else (raw / len(names) if raw is not None else None)
            per_scaled = scaled / len(names) if scaled is not None else None
        else:
            per_raw, per_scaled = raw, scaled

        for part in names:
            tidy = _tidy_name(part)
            if tidy.lower() in seen:
                continue
            seen.add(tidy.lower())

            notes: list[str] = []
            if per_scaled is not None and per_raw is not None:
                notes.append(f"Scaled from {_fmt(per_raw)} to {_fmt(per_scaled)} marks")
            if split:
                notes.append(f"Split from \"{name}\" ({weightage.strip() or 'no marks given'})")
            if per_raw is None:
                notes.append(
                    f"Marks not found in the course policy ({weightage.strip()})" if weightage.strip()
                    else "Marks not found in the course policy"
                )
            if flagged:
                notes.append("Type guessed from the name — please check")

            components.append({
                "scheme_index": index,
                "name": tidy,
                "type": assessment_type,
                "total_marks": per_raw,
                "scaled_marks": per_scaled,
                "type_flagged": flagged,
                "note": "; ".join(notes) or None,
            })

    return components, skipped


def scheme_total_check(scheme: Any) -> Optional[dict]:
    """The ICA row against the components that make cards (NEW-15):
    {"name", "total_marks", "components_total"}, a component counting its
    scaled marks when it has them. None when there is no ICA row with
    numeric marks, no component, or a component whose marks are unknown
    (nothing to compare)."""
    if not isinstance(scheme, list):
        return None
    ica = None
    for item in scheme:
        if not isinstance(item, dict):
            continue
        name = str(item.get("assessment_type") or item.get("tool") or item.get("name") or "").strip()
        if _ICA_RE.match(name):
            raw, scaled = _parse_marks(str(item.get("weightage") or item.get("marks") or ""), str(item.get("rules") or ""))
            marks = scaled if scaled is not None else raw
            if marks is not None:
                ica = {"name": name, "total_marks": marks}
                break
    if ica is None:
        return None
    components, _ = build_assessment_components(scheme)
    if not components:
        return None
    counted = [c["scaled_marks"] if c["scaled_marks"] is not None else c["total_marks"] for c in components]
    if any(marks is None for marks in counted):
        return None
    return {**ica, "components_total": sum(counted, Decimal(0))}
