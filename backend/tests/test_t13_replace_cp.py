import io
import os
import sys
import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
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
    Course,
    CourseOutcome,
    CoursePolicy,
    MarksUpload,
    Question,
    QuestionCOMapping,
    Report,
    Student,
    StudentMark,
)
from services import course_policy_service
from services.errors import AIExtractionError
from tests.conftest import (
    finish_cp_upload, finish_job, make_assessment, make_class, make_course, make_questions,
)


def test_get_replace_impact_counts(client: TestClient, db_session: Session):
    """GET /classes/{id}/course-policy/replace-impact returns correct counts."""
    # 1. Setup a class with CP, assessments, questions, students, marks, calculations, reports
    cls = make_class(db_session, class_name="Replace Impact Class")

    # Add CP & CO
    cp = CoursePolicy(
        class_id=cls.id,
        course_name="Impact Subject",
        academic_year=cls.academic_year,
        status="VALID",
    )
    db_session.add(cp)
    db_session.flush()

    co = CourseOutcome(course_policy_id=cp.id, class_id=cls.id, code="CO1", description="Understand stuff")
    db_session.add(co)
    db_session.flush()

    # Add assessment & questions
    assessment = make_assessment(db_session, class_id=cls.id, name="Impact Midterm")
    questions = make_questions(db_session, assessment_id=assessment.id, class_id=cls.id)

    # Add question-CO mapping
    for q in questions:
        q_co = QuestionCOMapping(question_id=q.id, co_id=co.id, class_id=cls.id)
        db_session.add(q_co)

    # Add student
    student = Student(class_id=cls.id, student_identifier="R101", name="Student One")
    db_session.add(student)
    db_session.flush()

    # Add marks upload & student marks
    mu = MarksUpload(assessment_id=assessment.id, class_id=cls.id, status="COMPLETED")
    db_session.add(mu)
    db_session.flush()

    sm = StudentMark(
        marks_upload_id=mu.id,
        student_id=student.id,
        question_id=questions[0].id,
        assessment_id=assessment.id,
        class_id=cls.id,
        marks=Decimal("8.5"),
    )
    db_session.add(sm)

    # Add calculation & results
    calc = AttainmentCalculation(
        assessment_id=assessment.id,
        marks_upload_id=mu.id,
        calculation_version="1.0",
        threshold=Decimal("40.0"),
        status="SUCCESS",
    )
    db_session.add(calc)
    db_session.flush()

    res = COAttainment(
        calculation_id=calc.id,
        co_id=co.id,
        assessment_id=assessment.id,
        class_id=cls.id,
        attainment_percentage=Decimal("75.0"),
    )
    db_session.add(res)

    # Add report
    rep = Report(
        assessment_id=assessment.id,
        calculation_id=calc.id,
        report_type="ATTAINMENT",
        status="COMPLETED",
    )
    db_session.add(rep)
    db_session.flush()

    # Verify endpoint
    response = client.get(f"/api/v1/classes/{cls.id}/course-policy/replace-impact")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["assessments"] == 1
    assert data["questions"] == len(questions)
    assert data["marks_uploads"] == 1
    assert data["student_marks"] == 1
    assert data["students"] == 1
    assert data["calculations"] == 1
    assert data["reports"] == 1


def test_replace_course_policy_wipes_all_dependent_data(client: TestClient, db_session: Session):
    """POST /classes/{id}/course-policy on an existing CP successfully extracts new CP,
    wipes old CP and all dependent rows in one transaction, and persists new CP."""
    cls = make_class(db_session, class_name="Wipe Test Class")

    # Seed old CP
    old_cp = CoursePolicy(
        class_id=cls.id,
        course_name="Old Course",
        academic_year=cls.academic_year,
        status="VALID",
    )
    db_session.add(old_cp)
    db_session.flush()

    old_co = CourseOutcome(course_policy_id=old_cp.id, class_id=cls.id, code="CO1", description="Old Outcome")
    db_session.add(old_co)
    db_session.flush()

    # Seed dependent rows
    assessment = make_assessment(db_session, class_id=cls.id, name="Old Midterm")
    questions = make_questions(db_session, assessment_id=assessment.id, class_id=cls.id)
    student = Student(class_id=cls.id, student_identifier="R201", name="Old Student")
    db_session.add(student)
    db_session.flush()

    mu = MarksUpload(assessment_id=assessment.id, class_id=cls.id, status="COMPLETED")
    db_session.add(mu)
    db_session.flush()

    sm = StudentMark(
        marks_upload_id=mu.id,
        student_id=student.id,
        question_id=questions[0].id,
        assessment_id=assessment.id,
        class_id=cls.id,
        marks=Decimal("9.0"),
    )
    db_session.add(sm)

    calc = AttainmentCalculation(
        assessment_id=assessment.id,
        marks_upload_id=mu.id,
        calculation_version="1.0",
        threshold=Decimal("40.0"),
        status="SUCCESS",
    )
    db_session.add(calc)
    db_session.flush()

    rep = Report(
        assessment_id=assessment.id,
        calculation_id=calc.id,
        report_type="ATTAINMENT",
        status="COMPLETED",
    )
    db_session.add(rep)
    db_session.flush()

    # Mock extraction to return a new course policy
    new_extracted_data = {
        "parsed_data": {
            "metadata": {"course_name": "New Replacement Course"},
            "course_outcomes": [{"id": "CO1", "description": "New Outcome 1"}],
            "program_outcomes": [],
            "program_specific_outcomes": [],
            "co_po_mapping": {},
            "assessment_scheme": {},
        },
        "raw_text": "New CP text",
        "validation": {"is_valid": True, "errors": []},
    }

    with patch("services.course_policy_service.process_cp", return_value=new_extracted_data):
        fake_pdf = io.BytesIO(b"%PDF-1.4 fake pdf content")
        files = {"file": ("new_course_policy.pdf", fake_pdf, "application/pdf")}
        response = client.post(f"/api/v1/classes/{cls.id}/course-policy", files=files)
        # The upload only queues a job (T1.3); the worker extracts and replaces
        res_json = finish_cp_upload(client, response)

    assert res_json["course_policy"]["course_name"] == "New Replacement Course"
    assert res_json["course_policy"]["version"] == 1
    assert res_json["course_policy"]["is_active"] is True

    # Verify old dependent rows are wiped
    assert db_session.query(Assessment).filter(Assessment.class_id == cls.id).count() == 0
    assert db_session.query(Question).filter(Question.class_id == cls.id).count() == 0
    assert db_session.query(Student).filter(Student.class_id == cls.id).count() == 0
    assert db_session.query(MarksUpload).filter(MarksUpload.assessment_id == assessment.id).count() == 0
    assert db_session.query(StudentMark).filter(StudentMark.marks_upload_id == mu.id).count() == 0
    assert db_session.query(AttainmentCalculation).filter(AttainmentCalculation.assessment_id == assessment.id).count() == 0
    assert db_session.query(Report).filter(Report.assessment_id == assessment.id).count() == 0

    # Old CP deleted, exactly one new CP exists
    cps = db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).all()
    assert len(cps) == 1
    assert cps[0].id != old_cp.id
    assert cps[0].course_name == "New Replacement Course"


def test_failed_extraction_leaves_all_data_intact(client: TestClient, db_session: Session):
    """When extraction of the new file fails, nothing is deleted and an error is returned."""
    cls = make_class(db_session, class_name="Fail Test Class")

    # Seed existing CP and dependent data
    cp = CoursePolicy(
        class_id=cls.id,
        course_name="Preserved Course",
        academic_year=cls.academic_year,
        status="VALID",
    )
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, name="Preserved Assessment")
    questions = make_questions(db_session, assessment_id=assessment.id, class_id=cls.id)
    student = Student(class_id=cls.id, student_identifier="R301", name="Preserved Student")
    db_session.add(student)
    db_session.flush()

    # Mock extraction to throw an error
    with patch("services.course_policy_service.process_cp", side_effect=AIExtractionError("Failed to parse PDF")):
        fake_pdf = io.BytesIO(b"%PDF-1.4 corrupt pdf content")
        files = {"file": ("corrupt.pdf", fake_pdf, "application/pdf")}
        response = client.post(f"/api/v1/classes/{cls.id}/course-policy", files=files)
        job = finish_job(client, response)

    assert job["status"] == "failed"
    assert "Failed to parse PDF" in job["error"]

    # Verify EVERYTHING remains intact
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 1
    preserved_cp = db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).first()
    assert preserved_cp.course_name == "Preserved Course"

    assert db_session.query(Assessment).filter(Assessment.class_id == cls.id).count() == 1
    assert db_session.query(Question).filter(Question.class_id == cls.id).count() == len(questions)
    assert db_session.query(Student).filter(Student.class_id == cls.id).count() == 1
