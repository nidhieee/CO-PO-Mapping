import io
import os
import sys
from decimal import Decimal
from unittest.mock import patch

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import UniqueConstraint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from conftest import finish_job, make_assessment, make_class, make_course, make_questions, set_review
from models import (
    Assessment,
    AttainmentCalculation,
    COAttainment,
    CourseOutcome,
    CoursePolicy,
    MarksUpload,
    Question,
    QuestionCOMapping,
    Report,
    Student,
    StudentMark,
)
from services import question_service
from services.attainment_calc_service import run_and_persist_attainment
from services.errors import AIExtractionError, ConflictError, ParsingFailureError
from services.marks_upload_service import process_and_persist_marks_upload
from services.question_service import process_and_persist_questions


def make_excel_bytes(rows: list[list], sheet_name: str = "Sheet1") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _setup_full_assessment_chain(db_session: Session):
    """Sets up Class -> CP -> Assessment -> Questions -> Student -> Marks -> Calc -> Report."""
    cls = make_class(db_session, class_name="Replace Chain Class")
    cp = CoursePolicy(
        class_id=cls.id,
        course_name="Replace Course",
        academic_year=cls.academic_year,
        status="VALID",
        review_status="APPROVED",  # T2.4 gate: QP extraction needs a verified CP
    )
    db_session.add(cp)
    db_session.flush()

    co1 = CourseOutcome(course_policy_id=cp.id, class_id=cls.id, code="CO1", description="Outcome 1")
    co2 = CourseOutcome(course_policy_id=cp.id, class_id=cls.id, code="CO2", description="Outcome 2")
    db_session.add_all([co1, co2])
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, name="Midterm Exam 1")
    q1 = Question(
        assessment_id=assessment.id,
        class_id=cls.id,
        question_no="Q1",
        question_text="First question",
        max_marks=Decimal("10.0"),
        display_order=0,
    )
    q2 = Question(
        assessment_id=assessment.id,
        class_id=cls.id,
        question_no="Q2",
        question_text="Second question",
        max_marks=Decimal("10.0"),
        display_order=1,
    )
    db_session.add_all([q1, q2])
    db_session.flush()

    m1 = QuestionCOMapping(question_id=q1.id, co_id=co1.id, class_id=cls.id)
    m2 = QuestionCOMapping(question_id=q2.id, co_id=co2.id, class_id=cls.id)
    db_session.add_all([m1, m2])
    db_session.flush()

    student = Student(class_id=cls.id, student_identifier="STU-001", name="Alice")
    db_session.add(student)
    db_session.flush()

    mu = MarksUpload(
        assessment_id=assessment.id,
        class_id=cls.id,
        status="VALIDATED",
    )
    db_session.add(mu)
    db_session.flush()

    sm1 = StudentMark(
        marks_upload_id=mu.id,
        student_id=student.id,
        question_id=q1.id,
        assessment_id=assessment.id,
        class_id=cls.id,
        marks=Decimal("8.0"),
    )
    sm2 = StudentMark(
        marks_upload_id=mu.id,
        student_id=student.id,
        question_id=q2.id,
        assessment_id=assessment.id,
        class_id=cls.id,
        marks=Decimal("7.0"),
    )
    db_session.add_all([sm1, sm2])
    db_session.flush()

    calc = AttainmentCalculation(
        assessment_id=assessment.id,
        marks_upload_id=mu.id,
        calculation_version="v1-threshold40",
        threshold=Decimal("40.0"),
        status="COMPLETED",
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

    return cls, cp, [co1, co2], assessment, [q1, q2], student, mu, calc, rep


# ══════════════════════════════════════════════════════════════════════════════
# 1. Plain uploads return 409 Conflict when data already exists
# ══════════════════════════════════════════════════════════════════════════════

def test_qp_second_plain_upload_returns_409(client: TestClient, db_session: Session):
    """If questions exist, a plain upload -> 409 'This assessment already has a question paper. Replace it instead.'"""
    cls, cp, cos, assessment, questions, student, mu, calc, rep = _setup_full_assessment_chain(db_session)

    fake_pdf = io.BytesIO(b"%PDF-1.4 fake qp")
    files = {"file": ("new_qp.pdf", fake_pdf, "application/pdf")}
    params = {"course_policy_id": str(cp.id)}

    response = client.post(f"/api/v1/assessments/{assessment.id}/questions", files=files, params=params)
    assert response.status_code == 409, response.text
    data = response.json()
    err_msg = data.get("error", {}).get("message") or data.get("detail", "")
    assert "This assessment already has a question paper. Replace it instead." in err_msg


def test_marks_second_plain_upload_returns_409(client: TestClient, db_session: Session):
    """If a marks upload exists, a plain upload -> 409 'This assessment already has a marks upload. Replace it instead.'"""
    cls, cp, cos, assessment, questions, student, mu, calc, rep = _setup_full_assessment_chain(db_session)
    set_review(db_session, assessment_id=assessment.id, qp=True)  # T2.4 gates

    excel_data = make_excel_bytes([
        ["Roll No", "Student Name", "Q1", "Q2"],
        ["STU-001", "Alice", 9, 8],
    ])
    files = {"file": ("new_marks.xlsx", io.BytesIO(excel_data), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}

    response = client.post(f"/api/v1/assessments/{assessment.id}/marks-uploads", files=files)
    assert response.status_code == 409, response.text
    data = response.json()
    err_msg = data.get("error", {}).get("message") or data.get("detail", "")
    assert "This assessment already has a marks upload. Replace it instead." in err_msg


# ══════════════════════════════════════════════════════════════════════════════
# 2. QP Replace deletes questions, marks, calculations, reports
# ══════════════════════════════════════════════════════════════════════════════

def test_qp_replace_wipes_questions_marks_calc_reports(client: TestClient, db_session: Session):
    """QP replace (?replace=true): extract first; on success delete questions, marks, calc, reports; save new questions."""
    cls, cp, cos, assessment, questions, student, mu, calc, rep = _setup_full_assessment_chain(db_session)

    # Check replace-impact endpoint first
    impact_res = client.get(f"/api/v1/assessments/{assessment.id}/questions/replace-impact")
    assert impact_res.status_code == 200
    impact_data = impact_res.json()
    assert impact_data["questions"] == 2
    assert impact_data["marks_uploads"] == 1
    assert impact_data["calculations"] == 1
    assert impact_data["reports"] == 1

    new_parsed = {
        "parsed_data": {
            "questions": [
                {"question_no": "Q1", "text": "New Q1", "marks": 15.0, "co_ids": ["CO1"]},
                {"question_no": "Q2", "text": "New Q2", "marks": 15.0, "co_ids": ["CO2"]},
                {"question_no": "Q3", "text": "New Q3", "marks": 10.0, "co_ids": ["CO1"]},
            ]
        },
        "validation": {"is_valid": True, "errors": []},
    }

    with patch("services.question_service.process_qp", return_value=new_parsed):
        fake_pdf = io.BytesIO(b"%PDF-1.4 new qp")
        files = {"file": ("new_qp.pdf", fake_pdf, "application/pdf")}
        params = {"course_policy_id": str(cp.id), "replace": "true"}
        response = client.post(f"/api/v1/assessments/{assessment.id}/questions", files=files, params=params)
        # The upload only queues a job (T1.3); the worker extracts and replaces
        job = finish_job(client, response)

    assert job["status"] == "succeeded", job
    assert job["result"]["question_count"] == 3

    # Verify old dependent rows are wiped
    assert db_session.query(Question).filter(Question.assessment_id == assessment.id).count() == 3
    assert db_session.query(MarksUpload).filter(MarksUpload.assessment_id == assessment.id).count() == 0
    assert db_session.query(StudentMark).filter(StudentMark.assessment_id == assessment.id).count() == 0
    assert db_session.query(AttainmentCalculation).filter(AttainmentCalculation.assessment_id == assessment.id).count() == 0
    assert db_session.query(Report).filter(Report.assessment_id == assessment.id).count() == 0

    # Students of the class are NOT wiped
    assert db_session.query(Student).filter(Student.class_id == cls.id).count() == 1


# ══════════════════════════════════════════════════════════════════════════════
# 3. Marks Replace deletes marks, calculations, reports; keeps questions & students; no auto-calc
# ══════════════════════════════════════════════════════════════════════════════

def test_marks_replace_wipes_marks_calc_reports_keeps_questions_students(client: TestClient, db_session: Session):
    """Marks replace (?replace=true): validate first; deletes marks, calc, reports; keeps students and questions; does NOT calculate."""
    cls, cp, cos, assessment, questions, student, mu, calc, rep = _setup_full_assessment_chain(db_session)
    set_review(db_session, assessment_id=assessment.id, qp=True)  # T2.4 gates

    # Check replace-impact endpoint first
    impact_res = client.get(f"/api/v1/assessments/{assessment.id}/marks/replace-impact")
    assert impact_res.status_code == 200
    impact_data = impact_res.json()
    assert impact_data["marks_uploads"] == 1
    assert impact_data["calculations"] == 1
    assert impact_data["reports"] == 1

    excel_data = make_excel_bytes([
        ["Roll No", "Student Name", "Q1", "Q2"],
        ["STU-001", "Alice", 9.5, 8.5],
        ["STU-002", "Bob", 7.0, 6.0],
    ])
    files = {"file": ("new_marks.xlsx", io.BytesIO(excel_data), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}

    response = client.post(f"/api/v1/assessments/{assessment.id}/marks-uploads?replace=true", files=files)
    assert response.status_code == 201, response.text
    res_json = response.json()
    assert res_json["marks_upload"]["student_count"] == 2

    # Marks upload is replaced (exactly 1 now)
    assert db_session.query(MarksUpload).filter(MarksUpload.assessment_id == assessment.id).count() == 1
    new_mu = db_session.query(MarksUpload).filter(MarksUpload.assessment_id == assessment.id).first()
    assert new_mu.id != mu.id

    # Calculations and reports were wiped and NOT auto-calculated
    assert db_session.query(AttainmentCalculation).filter(AttainmentCalculation.assessment_id == assessment.id).count() == 0
    assert db_session.query(Report).filter(Report.assessment_id == assessment.id).count() == 0

    # Questions and students are PRESERVED
    assert db_session.query(Question).filter(Question.assessment_id == assessment.id).count() == 2
    assert db_session.query(Student).filter(Student.class_id == cls.id).count() == 2  # Alice + Bob


# ══════════════════════════════════════════════════════════════════════════════
# 4. Generate replaces an existing calculation and reports in ONE transaction
# ══════════════════════════════════════════════════════════════════════════════

def test_generate_replaces_existing_calculation(client: TestClient, db_session: Session):
    """If a calculation already exists, running Generate replaces it and its reports atomically."""
    cls, cp, cos, assessment, questions, student, mu, calc, rep = _setup_full_assessment_chain(db_session)
    set_review(db_session, assessment_id=assessment.id, qp=True, marks=True)  # T2.4 gates

    # Initial state: 1 calculation and 1 report
    assert db_session.query(AttainmentCalculation).filter(AttainmentCalculation.assessment_id == assessment.id).count() == 1
    assert db_session.query(Report).filter(Report.assessment_id == assessment.id).count() == 1

    payload = {"marks_upload_id": str(mu.id)}
    response = client.post(f"/api/v1/assessments/{assessment.id}/attainment-calculations", json=payload)
    assert response.status_code == 201, response.text

    # One calculation remains, with old calculation and old report deleted
    new_calcs = list(db_session.query(AttainmentCalculation).filter(AttainmentCalculation.assessment_id == assessment.id).all())
    assert len(new_calcs) == 1
    assert new_calcs[0].id != calc.id
    assert db_session.query(Report).filter(Report.assessment_id == assessment.id).count() == 0


# ══════════════════════════════════════════════════════════════════════════════
# 5. Failed replace changes nothing (one-transaction atomic guarantee)
# ══════════════════════════════════════════════════════════════════════════════

def test_failed_qp_replace_changes_nothing(client: TestClient, db_session: Session):
    """Failed QP extraction during replace: error returned and old data preserved."""
    cls, cp, cos, assessment, questions, student, mu, calc, rep = _setup_full_assessment_chain(db_session)

    with patch("services.question_service.process_qp", side_effect=AIExtractionError("LLM failed")):
        fake_pdf = io.BytesIO(b"%PDF-1.4 corrupt pdf")
        files = {"file": ("corrupt.pdf", fake_pdf, "application/pdf")}
        params = {"course_policy_id": str(cp.id), "replace": "true"}
        response = client.post(f"/api/v1/assessments/{assessment.id}/questions", files=files, params=params)
        job = finish_job(client, response)

    assert job["status"] == "failed"
    assert job["error"] == "LLM failed"
    # Verify everything was preserved
    assert db_session.query(Question).filter(Question.assessment_id == assessment.id).count() == 2
    assert db_session.query(MarksUpload).filter(MarksUpload.assessment_id == assessment.id).count() == 1
    assert db_session.query(AttainmentCalculation).filter(AttainmentCalculation.assessment_id == assessment.id).count() == 1
    assert db_session.query(Report).filter(Report.assessment_id == assessment.id).count() == 1


def test_failed_marks_replace_changes_nothing(client: TestClient, db_session: Session):
    """Failed marks validation during replace: error returned and old data preserved."""
    cls, cp, cos, assessment, questions, student, mu, calc, rep = _setup_full_assessment_chain(db_session)
    set_review(db_session, assessment_id=assessment.id, qp=True)  # T2.4 gates

    # Q1 max_marks is 10.0, passing mark 99.0 should fail validation
    excel_data = make_excel_bytes([
        ["Roll No", "Student Name", "Q1", "Q2"],
        ["STU-001", "Alice", 99.0, 8.0],
    ])
    files = {"file": ("bad_marks.xlsx", io.BytesIO(excel_data), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    response = client.post(f"/api/v1/assessments/{assessment.id}/marks-uploads?replace=true", files=files)

    assert response.status_code == 422
    # Verify existing data was untouched
    assert db_session.query(MarksUpload).filter(MarksUpload.assessment_id == assessment.id).count() == 1
    assert db_session.query(StudentMark).filter(StudentMark.assessment_id == assessment.id).count() == 2
    assert db_session.query(AttainmentCalculation).filter(AttainmentCalculation.assessment_id == assessment.id).count() == 1


# ══════════════════════════════════════════════════════════════════════════════
# 6. UNIQUE(assessment_id, question_no) constraint holds
# ══════════════════════════════════════════════════════════════════════════════

def test_unique_constraint_assessment_question_no():
    """Verify that Question model defines UNIQUE(assessment_id, question_no)."""
    constraints = [c for c in Question.__table__.constraints if isinstance(c, UniqueConstraint)]
    uq = next((c for c in constraints if c.name == "uq_questions_assessment_question_no"), None)
    assert uq is not None, "uq_questions_assessment_question_no constraint missing from Question model"
    col_names = {col.name for col in uq.columns}
    assert col_names == {"assessment_id", "question_no"}


# ══════════════════════════════════════════════════════════════════════════════
# 7. Check T0.5's B-06: Parent question does not break UNIQUE or double-count
# ══════════════════════════════════════════════════════════════════════════════

def test_b06_parent_question_does_not_break_unique_constraint_or_double_count(
    db_session: Session, default_user
):
    """B-06 parent question created for whole-question marks column does not break UNIQUE or double count."""
    cls = make_class(db_session, class_name="B06 Check Class")
    cp = CoursePolicy(
        class_id=cls.id,
        course_name="B06 Course",
        academic_year=cls.academic_year,
        status="VALID",
        review_status="APPROVED",  # T2.4 gate: QP extraction needs a verified CP
    )
    db_session.add(cp)
    db_session.flush()

    co1 = CourseOutcome(course_policy_id=cp.id, class_id=cls.id, code="CO1", description="Understand")
    db_session.add(co1)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, name="B06 Exam", qp_review_status="APPROVED")
    # QP has sub-questions Q1(a) and Q1(b)
    q1a = Question(
        assessment_id=assessment.id,
        class_id=cls.id,
        question_no="Q1(a)",
        max_marks=Decimal("5.0"),
        display_order=0,
    )
    q1b = Question(
        assessment_id=assessment.id,
        class_id=cls.id,
        question_no="Q1(b)",
        max_marks=Decimal("5.0"),
        display_order=1,
    )
    db_session.add_all([q1a, q1b])
    db_session.flush()

    db_session.add(QuestionCOMapping(question_id=q1a.id, co_id=co1.id, class_id=cls.id))
    db_session.add(QuestionCOMapping(question_id=q1b.id, co_id=co1.id, class_id=cls.id))
    db_session.flush()

    # Sheet has whole question total column "Q1" (max 10)
    excel_bytes = make_excel_bytes([
        ["Roll No", "Student Name", "Q1"],
        ["101", "Student One", 8.0],
    ])

    # 1. Upload marks with whole-question column -> creates parent Question Q1
    mu, val = process_and_persist_marks_upload(
        db_session,
        default_user,
        assessment_id=assessment.id,
        content=excel_bytes,
        filename="b06_marks.xlsx",
        replace=False,
    )
    db_session.flush()

    # Verify parent question was created with is_parent_total
    all_qs = db_session.query(Question).filter(Question.assessment_id == assessment.id).all()
    assert len(all_qs) == 3
    q_nos = [q.question_no for q in all_qs]
    assert "Q1(a)" in q_nos and "Q1(b)" in q_nos and ("Q1" in q_nos or "1" in q_nos)

    # 2. Replacing marks with the same whole-question column must NOT violate UNIQUE(assessment_id, question_no)
    mu2, val2 = process_and_persist_marks_upload(
        db_session,
        default_user,
        assessment_id=assessment.id,
        content=excel_bytes,
        filename="b06_marks_replaced.xlsx",
        replace=True,
    )
    db_session.flush()

    # 3. Calculate attainment -> must succeed and NOT double count marks
    assessment.marks_review_status = "APPROVED"  # T2.4 gate: Generate needs verified marks
    calc = run_and_persist_attainment(
        db_session, default_user, assessment_id=assessment.id, marks_upload_id=mu2.id
    )
    db_session.flush()

    assert calc.status == "COMPLETED"
    # The question attainments should collapse to 1 entry (not 2 or 3)
    assert len(calc.question_attainments) == 1
    qa = calc.question_attainments[0]
    assert qa.max_marks == Decimal("10.0")
