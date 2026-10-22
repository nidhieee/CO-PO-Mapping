"""Attainment engine v2 (T4.1): the DLD template method, as pure functions.

No database, no I/O: the service (services/attainment_calc_service.py and
services/class_attainment_service.py) loads the rows and stores what these
return. Every value is a Decimal at full precision; rounding is for display
only.

  * Attempts (v3, M2.3c, `attempt_marks`) — decided per student and per
    TOP-LEVEL question (Q1, Q2 …), not per leaf. A student with AB and
    no number anywhere (every cell AB, or AB and blanks) is absent and left
    out of everything. Otherwise, for each
    top-level question: any leaf has a number -> attempted, its blank (or
    AB) leaves count as 0; all leaves blank / AB and the question is
    compulsory -> attempted, every leaf 0; all blank / AB and the question
    is in an optional group -> not attempted, its leaves left out. The
    leaves of one top-level question therefore share one attempting count.
  * Several sets (A / B) of one paper (v4, M2.5b, DEC-112) — the sets share
    numbers, marks and groups; only CO tags may differ. For question q and
    CO c the students counted are those whose OWN set tags q with c:
    question-CO % = attained / attempted among them (the attempt rule above
    unchanged). The card's CO % for c = the simple average of those
    question-CO % over the questions some set tags with c (and someone
    attempted). With one set this is exactly the per-question rule below.
  * Question % — only leaf questions count. A student attained a question
    when their mark >= ATTAINMENT_THRESHOLD x its max (a blank counted as 0
    never does). % = attained / attempted x 100; no attempts -> no value.
  * Assessment CO % — the simple average of the question % of every
    question tagged with that CO (a question with two COs counts for both);
    questions without a value are left out; no value at all -> no CO %.
  * Class CO % — the weighted average of the assessment CO % over the
    assessments that have a value for that CO; weight = the assessment's
    marks in the course policy scheme (fallback: its max marks).
  * PO % / PSO % — sum(strength x CO %) / sum(strength) over the COs mapped
    to it that have a value; unmapped (or no mapped CO with a value) -> None.

% only, no levels (DEC-84–DEC-90, decided by Nidhi).
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Hashable, Iterable, Mapping, Optional, Sequence

ENGINE_VERSION = "v4-dld"
# A student attained a question with at least 40% of its max marks
ATTAINMENT_THRESHOLD = Decimal("0.40")

HUNDRED = Decimal(100)
ZERO = Decimal(0)
# A cell of `attempt_marks`' input marked absent (AB); None = blank
ABSENT = "AB"


@dataclass(frozen=True)
class EngineQuestion:
    id: Hashable
    max_marks: Decimal
    co_ids: tuple = ()
    # The top-level question this leaf belongs to (None: the leaf itself)
    # and whether that question is in an optional group
    unit: Hashable = None
    optional: bool = False


@dataclass(frozen=True)
class QuestionResult:
    question_id: Hashable
    max_marks: Decimal
    threshold_marks: Decimal
    attempted: int
    attained: int
    # None when nobody attempted it (left out of every average)
    percentage: Optional[Decimal]


@dataclass(frozen=True)
class Contribution:
    """One assessment's share of a class CO %."""
    key: Hashable
    percentage: Decimal
    weight: Decimal


@dataclass(frozen=True)
class WeightedResult:
    percentage: Optional[Decimal]
    contributions: list = field(default_factory=list)


def _dec(value) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def threshold_marks(max_marks) -> Decimal:
    return _dec(max_marks) * ATTAINMENT_THRESHOLD


def question_result(question: EngineQuestion, marks: Iterable[Optional[Decimal]]) -> QuestionResult:
    """`marks`: one entry per student, from `attempt_marks`; None = not
    attempted (not counted)."""
    limit = threshold_marks(question.max_marks)
    attempted = attained = 0
    for mark in marks:
        if mark is None:
            continue
        attempted += 1
        if _dec(mark) >= limit:
            attained += 1
    percentage = Decimal(attained) * HUNDRED / Decimal(attempted) if attempted else None
    return QuestionResult(
        question_id=question.id, max_marks=_dec(question.max_marks), threshold_marks=limit,
        attempted=attempted, attained=attained, percentage=percentage,
    )


def _is_number(cell) -> bool:
    return cell is not None and cell != ABSENT


def is_absent(cells: Iterable) -> bool:
    """AB and no number in any cell (every cell AB, or AB and blanks): the
    student was absent."""
    cells = list(cells)
    return any(c == ABSENT for c in cells) and not any(_is_number(c) for c in cells)


def partly_absent(cells: Iterable) -> bool:
    """AB in some cells of a student with numbers elsewhere: worth a warning
    (those AB cells then count as blank)."""
    cells = list(cells)
    return any(c == ABSENT for c in cells) and any(_is_number(c) for c in cells)


def attempt_marks(
    questions: Sequence[EngineQuestion], students: Iterable[Mapping[Hashable, object]]
) -> dict[Hashable, list[Optional[Decimal]]]:
    """The attempt rule (v3). `students`: per student, {question id: a
    number, None (blank) or ABSENT}; a missing cell is blank. Returns
    question id -> one entry per student for `question_results`: the mark
    counted (a blank in an attempted question is 0), or None when the
    student did not attempt it (absent, or a fully blank optional question)."""
    units: dict[Hashable, list[EngineQuestion]] = {}
    for q in questions:
        units.setdefault(q.id if q.unit is None else q.unit, []).append(q)
    out: dict[Hashable, list[Optional[Decimal]]] = {q.id: [] for q in questions}
    for cells in students:
        row = {q.id: cells.get(q.id) for q in questions}
        if is_absent(row.values()):
            for q in questions:
                out[q.id].append(None)
            continue
        for leaves in units.values():
            numbers = {q.id: row[q.id] for q in leaves if _is_number(row[q.id])}
            attempted = bool(numbers) or not any(q.optional for q in leaves)
            for q in leaves:
                out[q.id].append(_dec(numbers.get(q.id, ZERO)) if attempted else None)
    return out


def set_co_results(
    questions: Sequence[EngineQuestion],
    counted: Mapping[Hashable, Sequence[Optional[Decimal]]],
    student_tags: Sequence[Mapping[Hashable, Iterable[Hashable]]],
) -> dict[tuple[Hashable, Hashable], QuestionResult]:
    """Per (question, CO): the result over the students whose own set tags
    the question with that CO (v4, DEC-112). `counted`: attempt_marks'
    output (one entry per student, in order); `student_tags[i]`: student
    i's set's CO tags, {question id: COs}."""
    out: dict[tuple[Hashable, Hashable], QuestionResult] = {}
    for q in questions:
        marks = counted.get(q.id, ())
        cos: list = []
        for tags in student_tags:
            for co in tags.get(q.id, ()):
                if co not in cos:
                    cos.append(co)
        for co in cos:
            mine = [m for m, tags in zip(marks, student_tags) if co in tags.get(q.id, ())]
            out[(q.id, co)] = question_result(q, mine)
    return out


def set_co_percentages(
    questions: Sequence[EngineQuestion], results: Mapping[tuple[Hashable, Hashable], QuestionResult]
) -> dict[Hashable, Decimal]:
    """CO -> the simple average of its question-CO % (those with a value),
    in the order the COs first appear."""
    values: dict[Hashable, list[Decimal]] = {}
    for q in questions:
        for (qid, co), result in results.items():
            if qid != q.id:
                continue
            values.setdefault(co, [])
            if result.percentage is not None:
                values[co].append(result.percentage)
    return {co: sum(v) / Decimal(len(v)) for co, v in values.items() if v}


def question_results(
    questions: Sequence[EngineQuestion], marks_by_question: Mapping[Hashable, Iterable[Optional[Decimal]]]
) -> list[QuestionResult]:
    """Every (leaf) question in order; a question without marks has no value."""
    return [question_result(q, marks_by_question.get(q.id, ())) for q in questions]


def assessment_co_percentages(
    questions: Sequence[EngineQuestion], results: Sequence[QuestionResult]
) -> dict[Hashable, Decimal]:
    """CO -> simple average of the question % of its questions (with a value)."""
    by_id = {r.question_id: r for r in results}
    values: dict[Hashable, list[Decimal]] = {}
    order: list[Hashable] = []
    for q in questions:
        result = by_id.get(q.id)
        for co in q.co_ids:
            if co not in values:
                values[co] = []
                order.append(co)
            if result is not None and result.percentage is not None:
                values[co].append(result.percentage)
    return {co: sum(values[co]) / Decimal(len(values[co])) for co in order if values[co]}


def weighted_average(items: Iterable[tuple[Hashable, Optional[Decimal], Decimal]]) -> WeightedResult:
    """(key, % or None, weight) -> weighted average of the ones with a value
    and a positive weight."""
    contributions = [
        Contribution(key=key, percentage=_dec(pct), weight=_dec(weight))
        for key, pct, weight in items
        if pct is not None and weight is not None and _dec(weight) > 0
    ]
    if not contributions:
        return WeightedResult(percentage=None, contributions=[])
    total = sum(c.weight for c in contributions)
    value = sum(c.percentage * c.weight for c in contributions) / total
    return WeightedResult(percentage=value, contributions=contributions)


def class_co_percentages(
    co_ids: Sequence[Hashable],
    assessments: Sequence[tuple[Hashable, Decimal, Mapping[Hashable, Decimal]]],
) -> dict[Hashable, WeightedResult]:
    """`assessments`: (key, weight, {co: assessment CO %}). Every CO in
    `co_ids` gets a result (percentage None when no assessment tests it)."""
    return {
        co: weighted_average((key, values.get(co), weight) for key, weight, values in assessments)
        for co in co_ids
    }


def outcome_percentages(
    co_percentages: Mapping[Hashable, Optional[Decimal]],
    mappings: Iterable[tuple[Hashable, Hashable, int]],
    outcomes: Sequence[Hashable],
) -> dict[Hashable, Optional[Decimal]]:
    """PO / PSO % = sum(strength x CO %) / sum(strength) over the COs mapped
    to it that have a value. `mappings`: (co, outcome, strength 1–3)."""
    num: dict[Hashable, Decimal] = {}
    den: dict[Hashable, Decimal] = {}
    for co, outcome, strength in mappings:
        pct = co_percentages.get(co)
        if pct is None or not strength:
            continue
        s = Decimal(int(strength))
        num[outcome] = num.get(outcome, Decimal(0)) + s * _dec(pct)
        den[outcome] = den.get(outcome, Decimal(0)) + s
    return {o: (num[o] / den[o] if den.get(o) else None) for o in outcomes}
