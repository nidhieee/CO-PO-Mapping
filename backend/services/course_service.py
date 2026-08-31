"""Course persistence."""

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
    abbreviation: Optional[str] = None,
    department: Optional[str] = None,
    program: Optional[str] = None,
    credits=None,
) -> Course:
    course = Course(
        code=code, name=name, abbreviation=abbreviation,
        department=department, program=program, credits=credits,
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


def list_courses(db: Session) -> list[Course]:
    return list(db.scalars(select(Course).order_by(Course.name)))


def update_course(db: Session, course_id: UUID, **fields) -> Course:
    course = get_course(db, course_id)
    for key, value in fields.items():
        if value is not None:
            setattr(course, key, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Update would violate a uniqueness constraint.") from exc
    return course


def delete_course(db: Session, course_id: UUID) -> None:
    course = get_course(db, course_id)
    db.delete(course)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Cannot delete this course while it still has Classes. "
            "Delete or reassign its Classes first."
        ) from exc
