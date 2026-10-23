"""Live class CO / PO / PSO attainment (T4.1, DEC-87, DEC-88).

Worked out on every read from the stored per-assessment results, so it
follows each Generate, replace and unlock without anything to keep in sync:

  * class CO % = weighted average of the assessment CO % over the
    assessments that have a calculation and test that CO; weight = the
    assessment's marks in the course policy scheme (scaled marks when the
    scheme scales it), else its max marks, else its paper's total;
  * PO % / PSO % = sum(strength x CO %) / sum(strength) over the COs mapped
    to it (from the course policy) that have a value; unmapped -> null.

Every calculated assessment counts except the term-end exam (TEE, DEC-92). "Based on N of
M assessments": M = the class's assessments that count, N = those with a
calculation.
"""

from decimal import Decimal, InvalidOperation
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from services import card_order

from models import (
    Assessment,
    AttainmentCalculation,
    COAttainment,
    COPOMapping,
    CourseOutcome,
    CoursePolicy,
    ProgramOutcome,
    ProgramSpecificOutcome,
    QuestionAttainment,
    User,
)
from modules.attainment import engine
from modules.cp.assessment_scheme import build_assessment_components
from services import workflow
from services.assessment_service import AUTO_ASSESSMENTS_KEY, _latest_policy
from services.class_service import get_class
from services.question_numbers import outcome_sort_key


def _decimal(value) -> Optional[Decimal]:
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number > 0 else None


def _scheme_marks(policy: Optional[CoursePolicy]) -> dict[str, Decimal]:
    """Assessment id -> its marks in the course policy scheme (the scaled
    marks when the scheme scales it), for the cards made from the scheme."""
    if policy is None:
        return {}
    info = (policy.raw_extraction or {}).get(AUTO_ASSESSMENTS_KEY) or {}
    components, _ = build_assessment_components(policy.assessment_scheme)
    by_key = {(c.get("scheme_index"), c["name"].lower()): c for c in components}
    by_index: dict = {}
    for c in components:
        by_index.setdefault(c.get("scheme_index"), []).append(c)
    out: dict[str, Decimal] = {}
    for assessment_id, entry in info.items():
        if not isinstance(entry, dict):
            continue
        marks = _decimal(entry.get("scaled_marks"))
        if marks is None:
            index = entry.get("scheme_index")
            component = by_key.get((index, str(entry.get("name") or "").lower()))
            if component is None and len(by_index.get(index, [])) == 1:
                component = by_index[index][0]
            if component is not None:
                marks = _decimal(component.get("scaled_marks")) or _decimal(component.get("total_marks"))
        if marks is not None:
            out[assessment_id] = marks
    return out


def _paper_total(db: Session, calculation_id: UUID) -> Optional[Decimal]:
    rows = db.execute(
        select(QuestionAttainment.question_id, QuestionAttainment.max_marks)
        .where(QuestionAttainment.calculation_id == calculation_id)
    ).all()
    total = sum({qid: Decimal(mx) for qid, mx in rows}.values(), Decimal(0))
    return total if total > 0 else None


def _code_key(code: str):
    return (len(code or ""), code or "")


def _by_number(item) -> tuple:
    """POs / PSOs by their number: PO1, PO2 … PO10 (NEW-17)."""
    return outcome_sort_key(item.code)


def class_attainment(db: Session, user: User, class_id: UUID) -> dict:
    get_class(db, user, class_id)
    policy = _latest_policy(db, class_id)

    # The one card order (NEW-27): scheme order, then added by hand, then name, then id
    assessments = card_order.order_cards(
        db.scalars(select(Assessment).where(Assessment.class_id == class_id)), policy,
    )
    counted = [a for a in assessments if workflow.counts_in_attainment(a)]
    calculations: dict[UUID, AttainmentCalculation] = {}
    if counted:
        for calc in db.scalars(
            select(AttainmentCalculation)
            .where(AttainmentCalculation.assessment_id.in_([a.id for a in counted]))
            .order_by(AttainmentCalculation.created_at)
        ):
            calculations[calc.assessment_id] = calc  # the latest wins (there is one)
    co_values: dict[UUID, dict[UUID, Decimal]] = {}
    if calculations:
        for row in db.scalars(
            select(COAttainment).where(COAttainment.calculation_id.in_([c.id for c in calculations.values()]))
        ):
            co_values.setdefault(row.assessment_id, {})[row.co_id] = Decimal(row.attainment_percentage)

    scheme = _scheme_marks(policy)
    rows = []
    for a in counted:
        calc = calculations.get(a.id)
        weight, source = scheme.get(str(a.id)), "course_policy"
        if weight is None:
            weight, source = _decimal(a.total_marks), "max_marks"
        if weight is None and calc is not None:
            weight, source = _paper_total(db, calc.id), "paper_total"
        rows.append({
            "assessment": a, "calculation": calc, "weight": weight,
            "weight_source": source if weight is not None else None,
            "values": co_values.get(a.id, {}),
        })
    generated = [r for r in rows if r["calculation"] is not None]

    cos = list(db.scalars(
        select(CourseOutcome).where(CourseOutcome.course_policy_id == policy.id)
    )) if policy else []
    cos.sort(key=lambda co: (co.display_order if co.display_order is not None else 1_000_000, *_code_key(co.code)))
    results = engine.class_co_percentages(
        [co.id for co in cos],
        [(r["assessment"].id, r["weight"] or Decimal(0), r["values"]) for r in generated],
    )
    by_id = {r["assessment"].id: r for r in rows}
    co_out = []
    for co in cos:
        result = results[co.id]
        co_out.append({
            "co_id": co.id, "code": co.code, "description": co.description,
            "percentage": result.percentage,
            "assessment_count": len(result.contributions),
            "contributions": [
                {
                    "assessment_id": c.key, "name": by_id[c.key]["assessment"].name,
                    "type": by_id[c.key]["assessment"].type,
                    "percentage": c.percentage, "weight": c.weight,
                    "weight_source": by_id[c.key]["weight_source"],
                }
                for c in result.contributions
            ],
        })

    co_pct = {co.id: results[co.id].percentage for co in cos}
    pos = list(db.scalars(select(ProgramOutcome).where(ProgramOutcome.course_policy_id == policy.id))) if policy else []
    psos = list(db.scalars(
        select(ProgramSpecificOutcome).where(ProgramSpecificOutcome.course_policy_id == policy.id)
    )) if policy else []
    mappings = list(db.scalars(select(COPOMapping).where(COPOMapping.course_policy_id == policy.id))) if policy else []
    po_pct = engine.outcome_percentages(
        co_pct, [(m.co_id, m.po_id, m.strength) for m in mappings if m.po_id], [p.id for p in pos],
    )
    pso_pct = engine.outcome_percentages(
        co_pct, [(m.co_id, m.pso_id, m.strength) for m in mappings if m.pso_id], [p.id for p in psos],
    )

    def outcomes(items, values) -> list[dict]:
        items = sorted(items, key=_by_number)
        return [{"id": o.id, "code": o.code, "description": o.description, "percentage": values[o.id]} for o in items]

    return {
        "class_id": class_id,
        "threshold": engine.ATTAINMENT_THRESHOLD * 100,
        "assessments_total": len(counted),
        "assessments_counted": len(generated),
        "assessments": [
            {
                "assessment_id": r["assessment"].id, "name": r["assessment"].name, "type": r["assessment"].type,
                "slug": r["assessment"].slug, "generated": r["calculation"] is not None,
                "weight": r["weight"], "weight_source": r["weight_source"],
            }
            for r in rows
        ],
        "course_outcomes": co_out,
        "program_outcomes": outcomes(pos, po_pct),
        "program_specific_outcomes": outcomes(psos, pso_pct),
    }
