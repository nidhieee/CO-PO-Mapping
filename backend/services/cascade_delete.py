"""Cascading deletes down the hierarchy (T0.14):

    Course -> Class -> (Course Policy, Assessments -> Questions -> Marks
                        -> Attainment -> Reports)

Deleting anything deletes everything under it. The database foreign keys
are mostly ON DELETE RESTRICT, so the order is spelled out here rather
than left to the database. Every function only flushes — the caller owns
the transaction, so an error at any step rolls the whole delete back.

Report files on disk are removed by the wipe helpers as they go. A file
cannot be rolled back, but that is harmless: a report whose row survives
a rolled-back delete is simply regenerated on its next download.

`*_delete_impact` return the counts shown in the confirmation dialog.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import (
    Assessment,
    AttainmentCalculation,
    Class,
    Course,
    CoursePolicy,
    Document,
    MarksUpload,
    Question,
    Report,
    Student,
    StudentMark,
    User,
)
from services.assessment_service import get_assessment
from services.class_service import get_class
from services.course_policy_service import _wipe_class_dependent_data
from services.course_service import get_course
from services.question_service import _wipe_assessment_questions_and_dependents


# ─── Delete ─────────────────────────────────────────────────────────────────

def _delete_documents(db: Session, document_ids: list[UUID]) -> None:
    for document_id in document_ids:
        document = db.get(Document, document_id)
        if document is not None:
            db.delete(document)
    db.flush()


def delete_assessment_tree(db: Session, user: User, assessment_id: UUID) -> None:
    """Deletes an assessment with its questions (and CO mappings), marks
    uploads, student marks, calculations (and results), reports (rows,
    files and document rows)."""
    assessment = get_assessment(db, user, assessment_id)

    # Document rows are only reachable through the rows deleted below
    document_ids = [
        doc_id
        for doc_id in [
            *db.scalars(select(Report.document_id).where(Report.assessment_id == assessment_id)),
            *db.scalars(select(MarksUpload.document_id).where(MarksUpload.assessment_id == assessment_id)),
        ]
        if doc_id is not None
    ]

    _wipe_assessment_questions_and_dependents(db, assessment_id)  # T0.4 helper
    _delete_documents(db, document_ids)

    db.delete(assessment)
    db.flush()


def delete_class_tree(db: Session, user: User, class_id: UUID) -> None:
    """Deletes a class with its assessments (via delete_assessment_tree),
    students, course policy (COs, POs, PSOs, CO-PO mappings) and every
    document row of the class."""
    klass = get_class(db, user, class_id)

    for assessment_id in list(
        db.scalars(select(Assessment.id).where(Assessment.class_id == class_id))
    ):
        delete_assessment_tree(db, user, assessment_id)

    # T0.13 helper: students, course policies and their documents (its
    # assessment-level steps find nothing left to do)
    _wipe_class_dependent_data(db, class_id)

    _delete_documents(
        db, list(db.scalars(select(Document.id).where(Document.class_id == class_id)))
    )

    db.delete(klass)
    db.flush()


def delete_course_tree(db: Session, user: User, course_id: UUID) -> None:
    """Deletes a course with ALL of its classes — drafts included."""
    course = get_course(db, user, course_id)

    for class_id in list(db.scalars(select(Class.id).where(Class.course_id == course_id))):
        delete_class_tree(db, user, class_id)

    db.delete(course)
    db.flush()


# ─── Impact ─────────────────────────────────────────────────────────────────

def _count(db: Session, column, condition) -> int:
    return db.scalar(select(func.count(column)).where(condition)) or 0


def _assessment_level_counts(db: Session, assessment_ids) -> dict[str, int]:
    """`assessment_ids` is a subquery (or list) of assessment ids."""
    return {
        "questions": _count(db, Question.id, Question.assessment_id.in_(assessment_ids)),
        "marks_uploads": _count(db, MarksUpload.id, MarksUpload.assessment_id.in_(assessment_ids)),
        "student_marks": _count(db, StudentMark.id, StudentMark.assessment_id.in_(assessment_ids)),
        "calculations": _count(
            db, AttainmentCalculation.id, AttainmentCalculation.assessment_id.in_(assessment_ids)
        ),
        "reports": _count(db, Report.id, Report.assessment_id.in_(assessment_ids)),
    }


def _class_level_counts(db: Session, class_ids) -> dict[str, int]:
    """`class_ids` is a subquery (or list) of class ids."""
    assessment_ids = select(Assessment.id).where(Assessment.class_id.in_(class_ids))
    return {
        "course_policies": _count(db, CoursePolicy.id, CoursePolicy.class_id.in_(class_ids)),
        "assessments": _count(db, Assessment.id, Assessment.class_id.in_(class_ids)),
        "students": _count(db, Student.id, Student.class_id.in_(class_ids)),
        **_assessment_level_counts(db, assessment_ids),
    }


_NO_IMPACT = {
    "classes": 0, "course_policies": 0, "assessments": 0, "students": 0, "questions": 0,
    "marks_uploads": 0, "student_marks": 0, "calculations": 0, "reports": 0,
}


def assessment_delete_impact(db: Session, user: User, assessment_id: UUID) -> dict[str, int]:
    get_assessment(db, user, assessment_id)
    return {**_NO_IMPACT, **_assessment_level_counts(db, [assessment_id])}


def class_delete_impact(db: Session, user: User, class_id: UUID) -> dict[str, int]:
    get_class(db, user, class_id)
    return {**_NO_IMPACT, **_class_level_counts(db, [class_id])}


def course_delete_impact(db: Session, user: User, course_id: UUID) -> dict[str, int]:
    get_course(db, user, course_id)
    class_ids = select(Class.id).where(Class.course_id == course_id)
    return {
        **_NO_IMPACT,
        "classes": _count(db, Class.id, Class.course_id == course_id),
        **_class_level_counts(db, class_ids),
    }
