"""Who may see and change what (T1.1).

The one rule: a FACULTY user works only with the courses they own and
everything under them — classes, course policies, assessments, questions,
marks, calculations, reports. An ADMIN works with everything, including
courses that have no owner yet.

Anything outside a user's scope is reported exactly like something that
does not exist (NotFoundError -> 404, never 403), so ids and slugs cannot
be probed. Every lookup in the service layer goes through the checks here.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, Class, Course, User
from models.user import ROLE_ADMIN


def is_admin(user: User) -> bool:
    return user.role == ROLE_ADMIN


def can_access_course(user: User, course: Course) -> bool:
    return is_admin(user) or (course.owner_id is not None and course.owner_id == user.id)


def can_access_class(db: Session, user: User, class_id: UUID) -> bool:
    if is_admin(user):
        return True
    owner_id = db.scalar(
        select(Course.owner_id).join(Class, Class.course_id == Course.id).where(Class.id == class_id)
    )
    return owner_id is not None and owner_id == user.id


def can_access_assessment(db: Session, user: User, assessment_id: UUID) -> bool:
    if is_admin(user):
        return True
    owner_id = db.scalar(
        select(Course.owner_id)
        .join(Class, Class.course_id == Course.id)
        .join(Assessment, Assessment.class_id == Class.id)
        .where(Assessment.id == assessment_id)
    )
    return owner_id is not None and owner_id == user.id


def scope_courses(query, user: User):
    """Narrows a query that selects from `courses` to what `user` may see."""
    return query if is_admin(user) else query.where(Course.owner_id == user.id)
