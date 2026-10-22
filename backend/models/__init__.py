"""SQLAlchemy models for AttainX's persistent database schema.

Importing this package (rather than individual model modules) guarantees
every table is registered on `database.Base.metadata` — this is what
`alembic/env.py` imports so `--autogenerate` and migrations see the full
schema.

No table is created and no query is run by importing this package; it
only declares the ORM mappings.
"""

from models.assessment import Assessment, AssessmentCourseOutcome, Question, QuestionCOMapping, QuestionGroup
from models.audit_log import AuditLog
from models.attainment import AttainmentCalculation, COAttainment, QuestionAttainment
from models.course import Class, Course
from models.course_policy import (
    COPOMapping,
    CourseOutcome,
    CoursePolicy,
    ProgramOutcome,
    ProgramSpecificOutcome,
)
from models.document import Document
from models.job import Job
from models.marks import MarksUpload, StudentMark, StudentMarkSet
from models.report import Report
from models.student import Student
from models.user import DeletedUser, User

# Registers the session hook that assigns URL slugs (UX-04)
from models import slugs as _slugs  # noqa: E402,F401

__all__ = [
    "Assessment",
    "AssessmentCourseOutcome",
    "AttainmentCalculation",
    "AuditLog",
    "Class",
    "COAttainment",
    "COPOMapping",
    "Course",
    "CourseOutcome",
    "CoursePolicy",
    "DeletedUser",
    "Document",
    "Job",
    "MarksUpload",
    "ProgramOutcome",
    "ProgramSpecificOutcome",
    "Question",
    "QuestionAttainment",
    "QuestionCOMapping",
    "QuestionGroup",
    "Report",
    "Student",
    "StudentMark",
    "StudentMarkSet",
    "User",
]
