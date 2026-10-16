"""Assessment persistence.

Matches the frontend's existing default-Mid-Term workflow: `type` is a
plain string (not a database ENUM), so new types can be introduced later
without a migration — the assessment-tag/rule-engine system itself is
explicitly out of scope for this phase.

Deleting an assessment (with everything under it) lives in
services/cascade_delete.py.
"""

from datetime import date as date_type
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, CoursePolicy, User
from modules.cp.assessment_scheme import NO_SCHEME_WARNING, build_assessment_components
from services import access, audit
from services.class_service import get_class
from services.errors import NotFoundError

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
    """Sets the read-only `source`, `scaled_marks` and `source_note` fields
    shown on assessment cards (see AssessmentRead)."""
    policy = _latest_policy(db, class_id)
    info = ((policy.raw_extraction or {}).get(AUTO_ASSESSMENTS_KEY) or {}) if policy else {}
    for assessment in assessments:
        entry = info.get(str(assessment.id))
        assessment.source = "course_policy" if entry else "manual"
        assessment.scaled_marks = entry.get("scaled_marks") if entry else None
        assessment.source_note = entry.get("note") if entry else None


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
    assessment = Assessment(
        class_id=class_id, name=name, type=type, total_marks=total_marks,
        date=date, status="CREATED",
    )
    db.add(assessment)
    db.flush()
    audit.record(
        db, user, "assessment.create", assessment,
        after={"name": name, "type": type, "total_marks": total_marks, "date": date},
        summary=f"Created assessment {name}",
    )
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
    if assessment is None:
        raise NotFoundError(f"Assessment '{slug}' not found in this class.")
    _annotate_source(db, class_id, [assessment])
    return assessment


def list_assessments_for_class(db: Session, user: User, class_id: UUID) -> list[Assessment]:
    get_class(db, user, class_id)
    query = select(Assessment).where(Assessment.class_id == class_id)
    assessments = list(
        db.scalars(
            query.order_by(Assessment.created_at.desc())
        )
    )
    _annotate_source(db, class_id, assessments)
    return assessments


def update_assessment(db: Session, user: User, assessment_id: UUID, **fields) -> Assessment:
    assessment = get_assessment(db, user, assessment_id)
    before, after = audit.changes(assessment, fields)
    for key, value in fields.items():
        setattr(assessment, key, value)
    db.flush()
    if after:
        audit.record(
            db, user, "assessment.update", assessment, before=before, after=after,
            summary=f"Updated assessment {assessment.name}: {', '.join(after)}",
        )
    return assessment
