"""Class persistence.

A Class is one specific academic cohort/offering of a Course — academic
year is part of its identity, so "DS / 2026 / B.Tech CE-A" and
"DS / 2027 / B.Tech CE-A" are always two separate rows with independent
students, Course Policies, assessments, and attainment history. This
module never merges or reuses a Class across academic years.

Deleting a class (with everything under it) lives in
services/cascade_delete.py.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Class, User
from services import access, audit
from services.course_service import get_course
from services.errors import ConflictError, NotFoundError


def derive_year_of_study(semester) -> Optional[int]:
    """Year of study for a semester: 1-2 -> 1, 3-4 -> 2, 5-6 -> 3, 7-8 -> 4.
    None when the semester is missing or not a positive whole number."""
    try:
        number = int(str(semester).strip())
    except (TypeError, ValueError):
        return None
    return (number + 1) // 2 if number >= 1 else None


def apply_class_filters(query, include_drafts: bool = False):
    """Shared query filter for classes list endpoints."""
    if not include_drafts:
        query = query.where(Class.setup_status != "draft")
    return query


def create_class(
    db: Session,
    user: User,
    *,
    course_id: UUID,
    academic_year: str,
    class_name: str,
    abbreviation: str,
    display_name: str = "full",
    division: Optional[str] = None,
    branch: Optional[str] = None,
    semester: Optional[str] = None,
    strength: Optional[int] = None,
    setup_status: str = "active",
) -> Class:
    get_course(db, user, course_id)  # 404s if the Course doesn't exist or isn't the user's
    klass = Class(
        course_id=course_id, academic_year=academic_year, class_name=class_name,
        abbreviation=abbreviation, display_name=display_name,
        division=division, branch=branch, semester=semester,
        year_of_study=derive_year_of_study(semester), strength=strength,
        setup_status=setup_status,
    )
    db.add(klass)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            f"A class '{class_name}' already exists for this course in {academic_year}."
        ) from exc
    audit.record(
        db, user, "class.create", klass,
        after={
            "class_name": class_name, "abbreviation": abbreviation,
            "academic_year": academic_year, "setup_status": setup_status,
        },
        summary=f"Created class {abbreviation} ({class_name})"
        + (" as a draft" if setup_status == "draft" else ""),
    )
    return klass


def get_class(db: Session, user: User, class_id: UUID) -> Class:
    klass = db.get(Class, class_id)
    if klass is None or not access.can_access_class(db, user, class_id):
        raise NotFoundError(f"Class {class_id} not found.")
    return klass


def get_class_by_slug(db: Session, user: User, course_id: UUID, slug: str) -> Class:
    get_course(db, user, course_id)
    klass = db.scalar(select(Class).where(Class.course_id == course_id, Class.slug == slug))
    if klass is None:
        raise NotFoundError(f"Class '{slug}' not found in this course.")
    return klass


def list_classes_for_course(
    db: Session,
    user: User,
    course_id: UUID,
    include_drafts: bool = False,
) -> list[Class]:
    get_course(db, user, course_id)
    query = select(Class).where(Class.course_id == course_id)
    query = apply_class_filters(query, include_drafts=include_drafts)
    return list(
        db.scalars(
            query.order_by(Class.academic_year.desc(), Class.class_name)
        )
    )


def update_class(db: Session, user: User, class_id: UUID, **fields) -> Class:
    klass = get_class(db, user, class_id)
    before, after = audit.changes(klass, fields)
    for key, value in fields.items():
        setattr(klass, key, value)
    if "semester" in fields:
        klass.year_of_study = derive_year_of_study(klass.semester)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Update would violate a uniqueness constraint.") from exc
    if after:
        audit.record(
            db, user, "class.update", klass, before=before, after=after,
            summary=f"Updated class {klass.abbreviation}: {', '.join(after)}",
        )
    return klass
