"""Counts shown on the dashboard, course cards and the course page.

These are always computed from the database (T0.14) so the UI never has
to derive them from possibly stale client state. Only ACTIVE classes are
counted; draft classes ("Setup incomplete") are reported separately.
"Students" is the sum of the declared class strength.
"""

from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from models import Assessment, Class, Course, User
from services import access

_IS_ACTIVE = Class.setup_status != "draft"


def course_counts(db: Session, course_ids: list[UUID]) -> dict[UUID, dict[str, int]]:
    """{course_id: {class_count, draft_class_count, student_count}} for the given courses."""
    if not course_ids:
        return {}
    rows = db.execute(
        select(
            Class.course_id,
            func.count(case((_IS_ACTIVE, 1))),
            func.count(case((~_IS_ACTIVE, 1))),
            func.coalesce(func.sum(case((_IS_ACTIVE, Class.strength), else_=0)), 0),
        ).where(Class.course_id.in_(course_ids)).group_by(Class.course_id)
    )
    return {
        course_id: {
            "class_count": active, "draft_class_count": drafts, "student_count": int(students),
        }
        for course_id, active, drafts, students in rows
    }


def annotate_courses(db: Session, courses: list[Course]) -> None:
    """Sets the read-only count fields exposed by CourseRead. `courses` are
    rows the caller already fetched for the acting user."""
    counts = course_counts(db, [course.id for course in courses])
    for course in courses:
        entry = counts.get(course.id, {})
        course.class_count = entry.get("class_count", 0)
        course.draft_class_count = entry.get("draft_class_count", 0)
        course.student_count = entry.get("student_count", 0)


def dashboard_stats(db: Session, user: User) -> dict[str, int]:
    """Totals over the courses `user` may see (all of them for an ADMIN)."""
    course_ids = access.scope_courses(select(Course.id), user)
    in_scope = Class.course_id.in_(course_ids)
    active_class_ids = select(Class.id).where(_IS_ACTIVE, in_scope)
    return {
        "total_courses": db.scalar(
            access.scope_courses(select(func.count(Course.id)), user)
        ) or 0,
        "total_classes": db.scalar(select(func.count(Class.id)).where(_IS_ACTIVE, in_scope)) or 0,
        "total_students": int(
            db.scalar(
                select(func.coalesce(func.sum(Class.strength), 0)).where(_IS_ACTIVE, in_scope)
            ) or 0
        ),
        "total_assessments": db.scalar(
            select(func.count(Assessment.id)).where(Assessment.class_id.in_(active_class_ids))
        ) or 0,
    }
