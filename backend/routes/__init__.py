"""Aggregates every domain route module into one router, mounted by
main.py under /api/v1. This is the persistent-domain API — separate
from the original stateless /extract and /attainment endpoints in
main.py, which are left in place unchanged.
"""

from fastapi import APIRouter

from routes import (
    assessments, attainment, classes, course_policies, courses, dashboard, marks, me, questions,
    reports, students,
)

api_router = APIRouter()
api_router.include_router(me.router)
api_router.include_router(courses.router)
api_router.include_router(classes.router)
api_router.include_router(course_policies.router)
api_router.include_router(assessments.router)
api_router.include_router(questions.router)
api_router.include_router(students.router)
api_router.include_router(marks.router)
api_router.include_router(attainment.router)
api_router.include_router(reports.router)
api_router.include_router(dashboard.router)
