"""Assessment persistence.

Matches the frontend's existing default-Mid-Term workflow: `type` is a
plain string (not a database ENUM), so new types can be introduced later
without a migration — the assessment-tag/rule-engine system itself is
explicitly out of scope for this phase.

Deleting an assessment (with everything under it) lives in
services/cascade_delete.py.
"""

from datetime import date as date_type
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import (
    Assessment,
    AssessmentCourseOutcome,
    COAttainment,
    CourseOutcome,
    CoursePolicy,
    StudentMark,
    User,
)
from models.course_policy import REVIEW_APPROVED
from modules.cp.assessment_co_map import co_number, entry_for_card
from modules.cp.assessment_scheme import NO_SCHEME_WARNING, build_assessment_components
from services import access, audit, workflow
from services.class_service import get_class
from services.errors import InvalidInputError, NotFoundError

TERM_END_CARD_MESSAGE = workflow.TERM_END_MESSAGE

# Key inside CoursePolicy.raw_extraction recording which assessments were
# created from that policy's assessment scheme: {assessment_id: {...}}.
# Kept on the policy (not on `assessments`) so no new column is needed; a
# CP replace wipes both sides together.
AUTO_ASSESSMENTS_KEY = "auto_assessments"


def _latest_policy(db: Session, class_id: UUID) -> Optional[CoursePolicy]:
    return db.scalar(
        select(CoursePolicy)
        .where(CoursePolicy.class_id == class_id)
        .order_by(CoursePolicy.created_at.desc())
        .limit(1)
    )


def _annotate_source(db: Session, class_id: UUID, assessments: list[Assessment]) -> None:
    """Sets the read-only `source`, `scaled_marks`, `source_note`,
    `co_ids` / `co_codes`, `student_count` and `co_percentage` fields shown on assessment cards (see AssessmentRead)."""
    policy = _latest_policy(db, class_id)
    info = ((policy.raw_extraction or {}).get(AUTO_ASSESSMENTS_KEY) or {}) if policy else {}
    tested: dict = {}
    student_counts: dict[UUID, int] = {}
    co_percentages: dict[UUID, Decimal] = {}
    if assessments:
        a_ids = [a.id for a in assessments]
        for assessment_id, co_id, code in db.execute(
            select(AssessmentCourseOutcome.assessment_id, AssessmentCourseOutcome.co_id, CourseOutcome.code)
            .join(CourseOutcome, CourseOutcome.id == AssessmentCourseOutcome.co_id)
            .where(AssessmentCourseOutcome.assessment_id.in_(a_ids))
        ):
            tested.setdefault(assessment_id, []).append((co_id, code))

        for aid, cnt in db.execute(
            select(StudentMark.assessment_id, func.count(func.distinct(StudentMark.student_id)))
            .where(StudentMark.assessment_id.in_(a_ids))
            .group_by(StudentMark.assessment_id)
        ).all():
            student_counts[aid] = cnt

        for aid, avg_pct in db.execute(
            select(COAttainment.assessment_id, func.avg(COAttainment.attainment_percentage))
            .where(COAttainment.assessment_id.in_(a_ids))
            .group_by(COAttainment.assessment_id)
        ).all():
            if avg_pct is not None:
                co_percentages[aid] = round(Decimal(str(avg_pct)), 2)

    for rows in tested.values():
        rows.sort(key=lambda row: (len(row[1]), row[1]))
    all_numbers = {
        co_number(code) for code in db.scalars(select(CourseOutcome.code).where(CourseOutcome.course_policy_id == policy.id))
    } if policy else set()
    for assessment in assessments:
        entry = info.get(str(assessment.id))
        assessment.source = "course_policy" if entry else "manual"
        assessment.scaled_marks = entry.get("scaled_marks") if entry else None
        assessment.source_note = entry.get("note") if entry else None
        assessment.co_ids = [co_id for co_id, _ in tested.get(assessment.id, [])]
        assessment.co_codes = [code for _, code in tested.get(assessment.id, [])]
        assessment.co_source = _co_source(policy, assessment, all_numbers)
        assessment.student_count = student_counts.get(assessment.id, 0)
        assessment.co_percentage = co_percentages.get(assessment.id)


def _co_source(policy: Optional[CoursePolicy], assessment: Assessment, all_numbers: set) -> Optional[str]:
    """Where a no-paper card's COs come from (NEW-21): "table" (the course
    policy's assessment–CO table), "all" (every CO: no table row for it) or
    "card" (changed on the card). None for a card with a question paper."""
    if not workflow.is_marks_only(assessment):
        return None
    current = {co_number(code) for code in assessment.co_codes}
    entry = co_map_entry(policy, assessment)
    if entry and entry.get("co_codes") and current == {co_number(c) for c in entry["co_codes"]}:
        return "table"
    if current and current == all_numbers:
        return "all"
    return "card"


def create_assessments_from_course_policy(
    db: Session, user: User, class_id: UUID, policy: Optional[CoursePolicy] = None
) -> dict:
    """Creates one assessment per component of the class's Course Policy
    assessment scheme, skipping names the class already has.

    Returns {"created": [Assessment], "skipped_existing": [str], "warning": str | None}.
    Flushes only — the caller owns the transaction.
    """
    get_class(db, user, class_id)
    # Called on its own (the "create from course policy" button), each card
    # is an audit entry. Called while a course policy is being saved, the
    # cards are part of that one cp.upload / cp.replace entry instead.
    standalone = policy is None
    if policy is None:
        policy = _latest_policy(db, class_id)
    if policy is None:
        raise NotFoundError("This class has no course policy yet.")

    # Every scheme row makes its card(s) except the TEE (T4.1b, DEC-91)
    components, _ = build_assessment_components(policy.assessment_scheme)
    if not components:
        return {"created": [], "skipped_existing": [], "warning": NO_SCHEME_WARNING}

    existing_names = {
        name.strip().lower()
        for name in db.scalars(select(Assessment.name).where(Assessment.class_id == class_id))
    }

    # Dated with the day the course policy's extraction finished (local date)
    extraction_date = (
        policy.created_at.astimezone().date() if policy.created_at else date_type.today()
    )

    created: list[Assessment] = []
    skipped_existing: list[str] = []
    info: dict[str, dict] = {}
    for component in components:
        if component["name"].lower() in existing_names:
            skipped_existing.append(component["name"])
            continue
        assessment = Assessment(
            class_id=class_id, name=component["name"], type=component["type"],
            total_marks=component["total_marks"], date=extraction_date, status="CREATED",
        )
        db.add(assessment)
        db.flush()
        set_default_cos(db, assessment, policy, scheme_index=component.get("scheme_index"))
        scaled = component["scaled_marks"]
        info[str(assessment.id)] = {
            "scheme_index": component.get("scheme_index"),
            "name": assessment.name,
            "type": assessment.type,
            "scaled_marks": str(scaled) if scaled is not None else None,
            "note": component["note"],
            "type_flagged": component["type_flagged"],
        }
        created.append(assessment)

    if created:
        raw = dict(policy.raw_extraction or {})
        raw[AUTO_ASSESSMENTS_KEY] = {**(raw.get(AUTO_ASSESSMENTS_KEY) or {}), **info}
        policy.raw_extraction = raw
        db.flush()
        _annotate_source(db, class_id, created)

    if standalone:
        for assessment in created:
            audit.record(
                db, user, "assessment.create", assessment,
                after={
                    "name": assessment.name, "type": assessment.type,
                    "total_marks": assessment.total_marks, "source": "course_policy",
                },
                summary=f"Created assessment {assessment.name} from the course policy",
            )

    return {"created": created, "skipped_existing": skipped_existing, "warning": None}


def create_assessment(
    db: Session,
    user: User,
    *,
    class_id: UUID,
    name: str,
    type: Optional[str] = "Mid-Term",
    total_marks=None,
    date=None,
) -> Assessment:
    get_class(db, user, class_id)
    _refuse_term_end(name, type)
    assessment = Assessment(
        class_id=class_id, name=name, type=type, total_marks=total_marks,
        date=date, status="CREATED",
    )
    db.add(assessment)
    db.flush()
    set_default_cos(db, assessment)
    audit.record(
        db, user, "assessment.create", assessment,
        after={"name": name, "type": type, "total_marks": total_marks, "date": date},
        summary=f"Created assessment {name}",
    )
    _annotate_source(db, class_id, [assessment])
    return assessment


def get_assessment(db: Session, user: User, assessment_id: UUID) -> Assessment:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None or not access.can_access_class(db, user, assessment.class_id):
        raise NotFoundError(f"Assessment {assessment_id} not found.")
    _annotate_source(db, assessment.class_id, [assessment])
    return assessment


def get_assessment_by_slug(db: Session, user: User, class_id: UUID, slug: str) -> Assessment:
    get_class(db, user, class_id)
    assessment = db.scalar(
        select(Assessment).where(Assessment.class_id == class_id, Assessment.slug == slug)
    )
    # A kept TEE card (it had data, T4.1b) is hidden from the class
    if assessment is None or workflow.is_term_end_assessment(assessment):
        raise NotFoundError(f"Assessment '{slug}' not found in this class.")
    _annotate_source(db, class_id, [assessment])
    return assessment


def list_assessments_for_class(db: Session, user: User, class_id: UUID) -> list[Assessment]:
    get_class(db, user, class_id)
    query = select(Assessment).where(Assessment.class_id == class_id)
    assessments = [
        a for a in db.scalars(query.order_by(Assessment.created_at.desc()))
        # A kept TEE card (it had data, T4.1b) is hidden from the class
        if not workflow.is_term_end_assessment(a)
    ]
    _annotate_source(db, class_id, assessments)
    return assessments


def update_assessment(db: Session, user: User, assessment_id: UUID, **fields) -> Assessment:
    assessment = get_assessment(db, user, assessment_id)
    co_ids = fields.pop("co_ids", None)
    if "name" in fields or "type" in fields:
        _refuse_term_end(fields.get("name", assessment.name), fields.get("type", assessment.type))
    was_marks_only = workflow.is_marks_only(assessment)
    before, after = audit.changes(assessment, fields)
    for key, value in fields.items():
        setattr(assessment, key, value)
    db.flush()
    if after:
        audit.record(
            db, user, "assessment.update", assessment, before=before, after=after,
            summary=f"Updated assessment {assessment.name}: {', '.join(after)}",
        )
    if co_ids is not None:
        set_tested_cos(db, user, assessment, co_ids)
    elif not was_marks_only:
        # Became marks-only: it tests all the course policy's COs by default
        set_default_cos(db, assessment)
    _annotate_source(db, assessment.class_id, [assessment])
    return assessment


def _refuse_term_end(name, type) -> None:
    from modules.cp.assessment_scheme import is_term_end

    if is_term_end(name, type):
        raise InvalidInputError(TERM_END_CARD_MESSAGE, details={"field": "type"})


def co_map_entry(policy: Optional[CoursePolicy], assessment: Assessment, scheme_index: Optional[int] = None) -> Optional[dict]:
    """The course policy's "Assessments and Mapping to Course Outcomes" row
    for this card (M2.4), or None: no table, or no row matches the card."""
    if policy is None or not policy.assessment_co_map:
        return None
    info = ((policy.raw_extraction or {}).get(AUTO_ASSESSMENTS_KEY) or {}).get(str(assessment.id)) or {}
    if scheme_index is None:
        scheme_index = info.get("scheme_index")
    return entry_for_card(policy.assessment_co_map, info.get("name") or assessment.name, scheme_index)


def mapped_co_ids(
    db: Session, policy: CoursePolicy, assessment: Assessment, scheme_index: Optional[int] = None,
) -> list[UUID]:
    """The COs a no-paper card tests by default (M2.4, DEC-108): the ones the
    course policy's table ticks for its row; all the course policy's COs
    when there is no table, no row for the card or no CO ticked (DEC-93)."""
    cos = list(db.scalars(select(CourseOutcome).where(CourseOutcome.course_policy_id == policy.id)))
    entry = co_map_entry(policy, assessment, scheme_index)
    if entry and entry.get("co_codes"):
        wanted = {co_number(code) for code in entry["co_codes"]}
        ids = [co.id for co in cos if co_number(co.code) in wanted]
        if ids:
            return ids
    return [co.id for co in cos]


def set_default_cos(
    db: Session, assessment: Assessment, policy: Optional[CoursePolicy] = None, scheme_index: Optional[int] = None,
) -> list[UUID]:
    """A marks-only assessment with no COs tested gets the COs the course
    policy's table maps to it, else all the course policy's COs (T4.1b,
    DEC-93, M2.4). Returns the COs it tests. Flushes only."""
    if not workflow.is_marks_only(assessment):
        return []
    current = workflow.tested_co_ids(db, assessment.id)
    if current:
        return current
    policy = policy or _latest_policy(db, assessment.class_id)
    if policy is None:
        return []
    co_ids = mapped_co_ids(db, policy, assessment, scheme_index)
    for co_id in co_ids:
        db.add(AssessmentCourseOutcome(assessment_id=assessment.id, co_id=co_id, class_id=assessment.class_id))
    db.flush()
    return co_ids


def _has_results(db: Session, assessment: Assessment) -> bool:
    from models import AttainmentCalculation

    return assessment.marks_review_status == REVIEW_APPROVED or db.scalar(
        select(AttainmentCalculation.id).where(AttainmentCalculation.assessment_id == assessment.id).limit(1)
    ) is not None


def apply_assessment_co_map(db: Session, policy: CoursePolicy, *, write: bool = True) -> dict:
    """Puts the class's no-paper cards on the COs the course policy's table
    maps to them (M2.4): when the table is extracted, edited in the review,
    or the course policy is verified. A card with verified marks or a
    calculation is left as it is (its results were worked out for its
    current COs) and listed in "held". `write=False` only works out the
    lists (the review's warning). Returns {"changed": [name], "held":
    [{"assessment_id", "name", "co_codes"}]}. Flushes only."""
    cos = {co.id: co.code for co in db.scalars(select(CourseOutcome).where(CourseOutcome.course_policy_id == policy.id))}
    changed: list[str] = []
    held: list[dict] = []
    for assessment in db.scalars(
        select(Assessment).where(Assessment.class_id == policy.class_id).order_by(Assessment.created_at)
    ):
        if not workflow.is_marks_only(assessment) or workflow.is_term_end_assessment(assessment):
            continue
        wanted = mapped_co_ids(db, policy, assessment)
        current = workflow.tested_co_ids(db, assessment.id)
        if set(wanted) == set(current):
            continue
        codes = sorted((cos[i] for i in wanted if i in cos), key=lambda c: (co_number(c) or 0, c))
        if _has_results(db, assessment):
            held.append({"assessment_id": assessment.id, "name": assessment.name, "co_codes": codes})
            continue
        if write:
            for row in db.scalars(
                select(AssessmentCourseOutcome).where(AssessmentCourseOutcome.assessment_id == assessment.id)
            ):
                if row.co_id not in wanted:
                    db.delete(row)
            for co_id in wanted:
                if co_id not in current:
                    db.add(AssessmentCourseOutcome(assessment_id=assessment.id, co_id=co_id, class_id=assessment.class_id))
            db.flush()
        changed.append(assessment.name)
    return {"changed": changed, "held": held}


NOT_MARKS_ONLY_COS_MESSAGE = (
    "Only a marks-only assessment takes its COs here; a question paper's COs are on its questions."
)


def set_tested_cos(db: Session, user: User, assessment: Assessment, co_ids: list[UUID]) -> None:
    """The card's "COs tested" (T4.1): marks-only assessments only, COs of
    the class's course policy, at least one (all of them by default,
    DEC-93). A change deletes the assessment's attainment results (they were
    worked out for the old COs)."""
    if not workflow.is_marks_only(assessment):
        raise InvalidInputError(NOT_MARKS_ONLY_COS_MESSAGE, details={"field": "co_ids"})
    policy = _latest_policy(db, assessment.class_id)
    cos = {
        co.id: co for co in db.scalars(select(CourseOutcome).where(CourseOutcome.course_policy_id == policy.id))
    } if policy else {}
    wanted = list(dict.fromkeys(co_ids))
    if not wanted:
        raise InvalidInputError("Choose at least one CO.", details={"field": "co_ids"})
    if any(co_id not in cos for co_id in wanted):
        raise InvalidInputError("Choose COs of this class's course policy.", details={"field": "co_ids"})
    current = set(workflow.tested_co_ids(db, assessment.id))
    if set(wanted) == current:
        return
    for row in db.scalars(select(AssessmentCourseOutcome).where(AssessmentCourseOutcome.assessment_id == assessment.id)):
        if row.co_id not in wanted:
            db.delete(row)
    for co_id in wanted:
        if co_id not in current:
            db.add(AssessmentCourseOutcome(assessment_id=assessment.id, co_id=co_id, class_id=assessment.class_id))
    db.flush()
    deleted = workflow.delete_results(db, [assessment.id])
    codes = lambda ids: sorted((cos[i].code for i in ids if i in cos), key=lambda c: (len(c), c))  # noqa: E731
    audit.record(
        db, user, "assessment.update", assessment,
        before={"co_ids": sorted(str(i) for i in current), "course_outcomes": codes(current)},
        after={"co_ids": sorted(str(i) for i in wanted), "course_outcomes": codes(wanted),
               **({"deleted": deleted} if any(deleted.values()) else {})},
        summary=f"Set the COs tested by {assessment.name}: {', '.join(codes(wanted)) or 'none'}",
    )
