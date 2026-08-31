"""Class persistence.

A Class is one specific academic cohort/offering of a Course — academic
year is part of its identity, so "DS / 2026 / B.Tech CE-A" and
"DS / 2027 / B.Tech CE-A" are always two separate rows with independent
students, Course Policies, assessments, and attainment history. This
module never merges or reuses a Class across academic years.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Class
from services.course_service import get_course
from services.errors import ConflictError, NotFoundError


def create_class(
    db: Session,
    *,
    course_id: UUID,
    academic_year: str,
    class_name: str,
    division: Optional[str] = None,
    branch: Optional[str] = None,
    semester: Optional[str] = None,
    year_of_study: Optional[int] = None,
    strength: Optional[int] = None,
) -> Class:
    get_course(db, course_id)  # 404s if the Course doesn't exist
    klass = Class(
        course_id=course_id, academic_year=academic_year, class_name=class_name,
        division=division, branch=branch, semester=semester,
        year_of_study=year_of_study, strength=strength,
    )
    db.add(klass)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            f"A class '{class_name}' already exists for this course in {academic_year}."
        ) from exc
    return klass


def get_class(db: Session, class_id: UUID) -> Class:
    klass = db.get(Class, class_id)
    if klass is None:
        raise NotFoundError(f"Class {class_id} not found.")
    return klass


def list_classes_for_course(db: Session, course_id: UUID) -> list[Class]:
    get_course(db, course_id)
    return list(
        db.scalars(
            select(Class)
            .where(Class.course_id == course_id)
            .order_by(Class.academic_year.desc(), Class.class_name)
        )
    )


def update_class(db: Session, class_id: UUID, **fields) -> Class:
    klass = get_class(db, class_id)
    for key, value in fields.items():
        if value is not None:
            setattr(klass, key, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Update would violate a uniqueness constraint.") from exc
    return klass


def delete_class(db: Session, class_id: UUID) -> None:
    klass = get_class(db, class_id)
    db.delete(klass)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Cannot delete this class while it still has Students, Course "
            "Policies, or Assessments. Remove those first."
        ) from exc
