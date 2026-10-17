"""Attainment engine v2 (T4.1): the DLD template method, as pure functions.

No database, no I/O: the service (services/attainment_calc_service.py and
services/class_attainment_service.py) loads the rows and stores what these
return. Every value is a Decimal at full precision; rounding is for display
only.

  * Question % — only leaf questions count. A student attained a question
    when their mark >= ATTAINMENT_THRESHOLD x its max. Attempted = a number
    was entered: blank (not attempted) and AB (absent) are left out.
    % = attained / attempted x 100; no attempts -> no value (None).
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

ENGINE_VERSION = "v2-dld"
# A student attained a question with at least 40% of its max marks
ATTAINMENT_THRESHOLD = Decimal("0.40")

HUNDRED = Decimal(100)


@dataclass(frozen=True)
class EngineQuestion:
    id: Hashable
    max_marks: Decimal
    co_ids: tuple = ()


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
    """`marks`: one entry per student; None = blank or AB (not counted)."""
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
