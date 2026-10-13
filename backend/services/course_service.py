"""Course persistence.

Deleting a course (with everything under it) lives in
services/cascade_delete.py.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Course, User
from services import access, audit
from services.errors import ConflictError, NotFoundError


def create_course(
    db: Session,
    user: User,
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
        department=department, credits=credits, owner_id=user.id,
    )
    db.add(course)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(f"You already have a course with code '{code}'.") from exc
    audit.record(
        db, user, "course.create", course,
        after={"code": code, "name": name, "abbreviation": abbreviation},
        summary=f"Created course {abbreviation} ({name})",
    )
    return course


def get_course(db: Session, user: User, course_id: UUID) -> Course:
    course = db.get(Course, course_id)
    # Someone else's course looks exactly like a missing one
    if course is None or not access.can_access_course(user, course):
        raise NotFoundError(f"Course {course_id} not found.")
    return course


def get_course_by_slug(db: Session, user: User, slug: str) -> Course:
    # Slugs are unique per owner. An ADMIN sees every owner's courses, so a
    # slug may match several: their own course wins, then the oldest.
    course = db.scalars(
        access.scope_courses(select(Course).where(Course.slug == slug), user)
        .order_by((Course.owner_id == user.id).desc().nulls_last(), Course.created_at, Course.id)
        .limit(1)
    ).first()
    if course is None:
        raise NotFoundError(f"Course '{slug}' not found.")
    return course


def list_courses(db: Session, user: User) -> list[Course]:
    return list(db.scalars(access.scope_courses(select(Course), user).order_by(Course.name)))


def update_course(db: Session, user: User, course_id: UUID, **fields) -> Course:
    course = get_course(db, user, course_id)
    before, after = audit.changes(course, fields)
    for key, value in fields.items():
        setattr(course, key, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Update would violate a uniqueness constraint.") from exc
    if after:
        audit.record(
            db, user, "course.update", course, before=before, after=after,
            summary=f"Updated course {course.abbreviation}: {', '.join(after)}",
        )
    return course
