"""Assessment persistence.

Matches the frontend's existing default-Mid-Term workflow: `type` is a
plain string (not a database ENUM), so new types can be introduced later
without a migration — the assessment-tag/rule-engine system itself is
explicitly out of scope for this phase.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Assessment
from services.class_service import get_class
from services.errors import ConflictError, NotFoundError


def create_assessment(
    db: Session,
    *,
    class_id: UUID,
    name: str,
    type: Optional[str] = "Mid-Term",
    total_marks=None,
    date=None,
) -> Assessment:
    get_class(db, class_id)
    assessment = Assessment(
        class_id=class_id, name=name, type=type, total_marks=total_marks,
        date=date, status="CREATED",
    )
    db.add(assessment)
    db.flush()
    return assessment


def get_assessment(db: Session, assessment_id: UUID) -> Assessment:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise NotFoundError(f"Assessment {assessment_id} not found.")
    return assessment


def list_assessments_for_class(db: Session, class_id: UUID) -> list[Assessment]:
    get_class(db, class_id)
    return list(
        db.scalars(
            select(Assessment)
            .where(Assessment.class_id == class_id)
            .order_by(Assessment.created_at.desc())
        )
    )


def update_assessment(db: Session, assessment_id: UUID, **fields) -> Assessment:
    """`fields` should only contain keys the caller actually intends to
    change (e.g. from `AssessmentUpdate.model_dump(exclude_unset=True)`) —
    every value provided is applied as-is, including an explicit `None`, so
    a client can intentionally clear an optional field."""
    assessment = get_assessment(db, assessment_id)
    for key, value in fields.items():
        setattr(assessment, key, value)
    db.flush()
    return assessment


def delete_assessment(db: Session, assessment_id: UUID) -> None:
    assessment = get_assessment(db, assessment_id)
    db.delete(assessment)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Cannot delete this assessment while it still has Questions, "
            "Marks Uploads, Attainment Calculations, or Reports. Remove "
            "those first."
        ) from exc
