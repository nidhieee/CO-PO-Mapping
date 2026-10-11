"""T0.14 — deletes cascade down the hierarchy in one transaction:

    Course -> Class -> (Course Policy, Assessments -> Questions -> Marks
                        -> Attainment -> Reports)
"""

import os
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import (
    Assessment,
    AttainmentCalculation,
    Class,
    COAttainment,
    COPOMapping,
    Course,
    CourseOutcome,
    CoursePolicy,
    Document,
    MarksUpload,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    QuestionAttainment,
    QuestionCOMapping,
    Report,
    Student,
    StudentMark,
)
from services.report_service import _report_path
from tests.conftest import make_assessment, make_class, make_course, make_questions


def _add(db: Session, row):
    db.add(row)
    db.flush()
    return row


def _build_assessment(db: Session, cls: Class, co: CourseOutcome, student: Student, name: str):
    """One assessment with a row in every table below it."""
    assessment = make_assessment(db, class_id=cls.id, name=name)
    questions = make_questions(db, assessment_id=assessment.id, class_id=cls.id)
    for q in questions:
        _add(db, QuestionCOMapping(question_id=q.id, co_id=co.id, class_id=cls.id))

    marks_document = _add(db, Document(class_id=cls.id, document_type="MARKS", file_name="marks.xlsx"))
    upload = _add(db, MarksUpload(
        assessment_id=assessment.id, class_id=cls.id, document_id=marks_document.id, status="COMPLETED",
    ))
    for q in questions:
        _add(db, StudentMark(
            marks_upload_id=upload.id, student_id=student.id, question_id=q.id,
            assessment_id=assessment.id, class_id=cls.id, marks=Decimal("7.5"),
        ))

    calc = _add(db, AttainmentCalculation(
        assessment_id=assessment.id, marks_upload_id=upload.id, calculation_version="1.0",
        threshold=Decimal("40.0"), status="SUCCESS",
    ))
    _add(db, QuestionAttainment(
        calculation_id=calc.id, question_id=questions[0].id, co_id=co.id, assessment_id=assessment.id,
        max_marks=Decimal("10"), threshold_marks=Decimal("4"), valid_student_count=1,
        students_above_threshold=1, attainment_percentage=Decimal("100"),
    ))
    _add(db, COAttainment(
        calculation_id=calc.id, co_id=co.id, assessment_id=assessment.id, class_id=cls.id,
        attainment_percentage=Decimal("100"),
    ))

    report_document = _add(db, Document(class_id=cls.id, document_type="REPORT", file_name="report.xlsx"))
    report = _add(db, Report(
        assessment_id=assessment.id, calculation_id=calc.id, document_id=report_document.id,
        report_type="ATTAINMENT", status="COMPLETED",
    ))
    report_file = Path(_report_path(report.id))
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_bytes(b"fake report")

    return SimpleNamespace(
        assessment=assessment, questions=questions, upload=upload, calc=calc, report=report,
        report_file=report_file, document_ids=[marks_document.id, report_document.id],
    )


def _build_class(db: Session, course: Course, name: str, **kwargs):
    """One class with a course policy, a student and two full assessments."""
    cls = make_class(db, course_id=course.id, class_name=name, strength=60, **kwargs)
    cp_document = _add(db, Document(class_id=cls.id, document_type="COURSE_POLICY", file_name="cp.pdf"))
    policy = _add(db, CoursePolicy(
        class_id=cls.id, document_id=cp_document.id, academic_year=cls.academic_year,
        course_name="Cascade Course", status="VALID",
    ))
    co = _add(db, CourseOutcome(course_policy_id=policy.id, class_id=cls.id, code="CO1", description="Outcome"))
    po = _add(db, ProgramOutcome(course_policy_id=policy.id, code="PO1", description="Program outcome"))
    pso = _add(db, ProgramSpecificOutcome(course_policy_id=policy.id, code="PSO1", description="Specific"))
    _add(db, COPOMapping(course_policy_id=policy.id, co_id=co.id, po_id=po.id, pso_id=None, strength=3))
    _add(db, COPOMapping(course_policy_id=policy.id, co_id=co.id, po_id=None, pso_id=pso.id, strength=2))
    student = _add(db, Student(class_id=cls.id, student_identifier="R001", name="Student One"))

    first = _build_assessment(db, cls, co, student, "Class Test 1")
    second = _build_assessment(db, cls, co, student, "Class Test 2")
    return SimpleNamespace(cls=cls, policy=policy, student=student, cp_document=cp_document,
                           first=first, second=second)


@pytest.fixture
def tree(db_session: Session):
    """A course with one active class (full tree) and one draft class (full tree)."""
    course = make_course(db_session, name="Cascade Course")
    active = _build_class(db_session, course, "Active Class")
    draft = _build_class(db_session, course, "Draft Class", setup_status="draft")
    built = SimpleNamespace(course=course, active=active, draft=draft)
    try:
        yield built
    finally:
        for cls in (active, draft):
            for part in (cls.first, cls.second):
                part.report_file.unlink(missing_ok=True)


def _class_counts(db: Session, class_id) -> dict[str, int]:
    """Rows left in every table of a class's tree."""
    db.expire_all()
    assessment_ids = select(Assessment.id).where(Assessment.class_id == class_id)
    policy_ids = select(CoursePolicy.id).where(CoursePolicy.class_id == class_id)

    def count(column, condition):
        return db.scalar(select(func.count(column)).where(condition))

    return {
        "classes": count(Class.id, Class.id == class_id),
        "course_policies": count(CoursePolicy.id, CoursePolicy.class_id == class_id),
        "course_outcomes": count(CourseOutcome.id, CourseOutcome.class_id == class_id),
        "program_outcomes": count(ProgramOutcome.id, ProgramOutcome.course_policy_id.in_(policy_ids)),
        "program_specific_outcomes": count(
            ProgramSpecificOutcome.id, ProgramSpecificOutcome.course_policy_id.in_(policy_ids)
        ),
        "co_po_mappings": count(COPOMapping.id, COPOMapping.course_policy_id.in_(policy_ids)),
        "documents": count(Document.id, Document.class_id == class_id),
        "students": count(Student.id, Student.class_id == class_id),
        "assessments": count(Assessment.id, Assessment.class_id == class_id),
        "questions": count(Question.id, Question.class_id == class_id),
        "question_co_mappings": count(QuestionCOMapping.id, QuestionCOMapping.class_id == class_id),
        "marks_uploads": count(MarksUpload.id, MarksUpload.class_id == class_id),
        "student_marks": count(StudentMark.id, StudentMark.class_id == class_id),
        "attainment_calculations": count(
            AttainmentCalculation.id, AttainmentCalculation.assessment_id.in_(assessment_ids)
        ),
        "question_attainment": count(QuestionAttainment.id, QuestionAttainment.assessment_id.in_(assessment_ids)),
        "co_attainment": count(COAttainment.id, COAttainment.class_id == class_id),
        "reports": count(Report.id, Report.assessment_id.in_(assessment_ids)),
    }


# What _build_class creates
FULL_CLASS = {
    "classes": 1, "course_policies": 1, "course_outcomes": 1, "program_outcomes": 1,
    "program_specific_outcomes": 1, "co_po_mappings": 2, "documents": 5, "students": 1,
    "assessments": 2, "questions": 4, "question_co_mappings": 4, "marks_uploads": 2,
    "student_marks": 4, "attainment_calculations": 2, "question_attainment": 2,
    "co_attainment": 2, "reports": 2,
}
EMPTY = {table: 0 for table in FULL_CLASS}


def _assessment_rows_left(db: Session, part) -> dict[str, int]:
    db.expire_all()
    assessment_id = part.assessment.id

    def count(column, condition):
        return db.scalar(select(func.count(column)).where(condition))

    return {
        "assessments": count(Assessment.id, Assessment.id == assessment_id),
        "questions": count(Question.id, Question.assessment_id == assessment_id),
        "question_co_mappings": count(
            QuestionCOMapping.id, QuestionCOMapping.question_id.in_([q.id for q in part.questions])
        ),
        "marks_uploads": count(MarksUpload.id, MarksUpload.assessment_id == assessment_id),
        "student_marks": count(StudentMark.id, StudentMark.assessment_id == assessment_id),
        "attainment_calculations": count(
            AttainmentCalculation.id, AttainmentCalculation.assessment_id == assessment_id
        ),
        "question_attainment": count(QuestionAttainment.id, QuestionAttainment.assessment_id == assessment_id),
        "co_attainment": count(COAttainment.id, COAttainment.assessment_id == assessment_id),
        "reports": count(Report.id, Report.assessment_id == assessment_id),
        "documents": count(Document.id, Document.id.in_(part.document_ids)),
    }


def test_fixture_builds_the_full_tree(db_session: Session, tree):
    assert _class_counts(db_session, tree.active.cls.id) == FULL_CLASS
    assert _class_counts(db_session, tree.draft.cls.id) == FULL_CLASS


def test_delete_assessment_removes_every_descendant(client: TestClient, db_session: Session, tree):
    target, sibling = tree.active.first, tree.active.second
    class_id = tree.active.cls.id

    response = client.delete(f"/api/v1/assessments/{target.assessment.id}")
    assert response.status_code == 204, response.text

    assert set(_assessment_rows_left(db_session, target).values()) == {0}
    assert not target.report_file.exists()

    # Everything else in the class is untouched
    left = _class_counts(db_session, class_id)
    assert left == {
        **FULL_CLASS, "documents": 3, "assessments": 1, "questions": 2, "question_co_mappings": 2,
        "marks_uploads": 1, "student_marks": 2, "attainment_calculations": 1,
        "question_attainment": 1, "co_attainment": 1, "reports": 1,
    }
    assert sibling.report_file.exists()


def test_delete_class_removes_every_descendant(client: TestClient, db_session: Session, tree):
    class_id = tree.active.cls.id

    response = client.delete(f"/api/v1/classes/{class_id}")
    assert response.status_code == 204, response.text

    assert _class_counts(db_session, class_id) == EMPTY
    assert not tree.active.first.report_file.exists()
    assert not tree.active.second.report_file.exists()

    # The course and its other class are untouched
    assert db_session.get(Course, tree.course.id) is not None
    assert _class_counts(db_session, tree.draft.cls.id) == FULL_CLASS


def test_delete_course_removes_every_class_including_drafts(
    client: TestClient, db_session: Session, tree
):
    course_id = tree.course.id

    response = client.delete(f"/api/v1/courses/{course_id}")
    assert response.status_code == 204, response.text

    db_session.expire_all()
    assert db_session.get(Course, course_id) is None
    assert db_session.scalar(select(func.count(Class.id)).where(Class.course_id == course_id)) == 0
    assert _class_counts(db_session, tree.active.cls.id) == EMPTY
    assert _class_counts(db_session, tree.draft.cls.id) == EMPTY
    for cls in (tree.active, tree.draft):
        assert not cls.first.report_file.exists()
        assert not cls.second.report_file.exists()


def test_delete_impact_counts(client: TestClient, db_session: Session, tree):
    assessment_impact = client.get(
        f"/api/v1/assessments/{tree.active.first.assessment.id}/delete-impact"
    ).json()
    assert assessment_impact == {
        "classes": 0, "course_policies": 0, "assessments": 0, "students": 0, "questions": 2,
        "marks_uploads": 1, "student_marks": 2, "calculations": 1, "reports": 1,
    }

    class_impact = client.get(f"/api/v1/classes/{tree.active.cls.id}/delete-impact").json()
    assert class_impact == {
        "classes": 0, "course_policies": 1, "assessments": 2, "students": 1, "questions": 4,
        "marks_uploads": 2, "student_marks": 4, "calculations": 2, "reports": 2,
    }

    # Course impact covers the draft class too
    course_impact = client.get(f"/api/v1/courses/{tree.course.id}/delete-impact").json()
    assert course_impact == {
        "classes": 2, "course_policies": 2, "assessments": 4, "students": 2, "questions": 8,
        "marks_uploads": 4, "student_marks": 8, "calculations": 4, "reports": 4,
    }

    # Asking for the impact deletes nothing
    assert _class_counts(db_session, tree.active.cls.id) == FULL_CLASS

    assert client.get(f"/api/v1/courses/{tree.active.cls.id}/delete-impact").status_code == 404


def test_failure_midway_rolls_everything_back(client: TestClient, db_session: Session, tree):
    # Commit the fixture into the test's outer transaction so the endpoint's
    # rollback only undoes the delete itself.
    db_session.commit()
    course_id, active_id, draft_id = tree.course.id, tree.active.cls.id, tree.draft.cls.id

    # Assessment trees are already deleted when the class-level wipe blows up
    with patch(
        "services.cascade_delete._wipe_class_dependent_data",
        side_effect=RuntimeError("boom"),
    ):
        response = client.delete(f"/api/v1/courses/{course_id}")
    assert response.status_code == 500, response.text

    assert db_session.get(Course, course_id) is not None
    assert _class_counts(db_session, active_id) == FULL_CLASS
    assert _class_counts(db_session, draft_id) == FULL_CLASS


def test_counts_come_from_the_database(client: TestClient, db_session: Session, tree):
    """Course cards and the dashboard count active classes only; drafts separately."""
    course = next(
        c for c in client.get("/api/v1/courses").json() if c["id"] == str(tree.course.id)
    )
    assert (course["class_count"], course["draft_class_count"], course["student_count"]) == (1, 1, 60)

    before = client.get("/api/v1/dashboard/stats").json()
    assert client.delete(f"/api/v1/classes/{tree.active.cls.id}").status_code == 204
    after = client.get("/api/v1/dashboard/stats").json()

    assert after["total_classes"] == before["total_classes"] - 1
    assert after["total_students"] == before["total_students"] - 60
    assert after["total_assessments"] == before["total_assessments"] - 2
    assert after["total_courses"] == before["total_courses"]

    course = client.get(f"/api/v1/courses/{tree.course.id}").json()
    assert (course["class_count"], course["draft_class_count"], course["student_count"]) == (0, 1, 0)


def test_archive_endpoints_are_gone(client: TestClient, db_session: Session, tree):
    assert client.post(f"/api/v1/classes/{tree.active.cls.id}/archive").status_code in (404, 405)
    assert client.post(
        f"/api/v1/assessments/{tree.active.first.assessment.id}/archive"
    ).status_code in (404, 405)
    assert "archived_at" not in client.get(f"/api/v1/classes/{tree.active.cls.id}").json()
