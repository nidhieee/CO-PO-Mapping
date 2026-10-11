"""Course persistence.

Deleting a course (with everything under it) lives in
services/cascade_delete.py.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Course
from services.errors import ConflictError, NotFoundError


def create_course(
    db: Session,
    *,
    code: str,
    name: str,
    abbreviation: str,
    display_name: str = "full",
    department: Optional[str] = None,
    credits=None,
) -> Course:
    course = Course(
        code=code, name=name, abbreviation=abbreviation, display_name=display_name,
        department=department, credits=credits,
    )
    db.add(course)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(f"A course with code '{code}' already exists.") from exc
    return course


def get_course(db: Session, course_id: UUID) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise NotFoundError(f"Course {course_id} not found.")
    return course


def get_course_by_slug(db: Session, slug: str) -> Course:
    course = db.scalar(select(Course).where(Course.slug == slug))
    if course is None:
        raise NotFoundError(f"Course '{slug}' not found.")
    return course


def list_courses(db: Session) -> list[Course]:
    return list(db.scalars(select(Course).order_by(Course.name)))


def update_course(db: Session, course_id: UUID, **fields) -> Course:
    course = get_course(db, course_id)
    for key, value in fields.items():
        setattr(course, key, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Update would violate a uniqueness constraint.") from exc
    return course
