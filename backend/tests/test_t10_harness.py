import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from conftest import FakeLLMProvider, make_assessment, make_class, make_course, make_questions
from models import Assessment, Class, Course, Question
from modules.cp.llm_client import generate_json as cp_generate_json
from modules.qp.llm_client import generate_json as qp_generate_json


# Unique marker code to verify transactional isolation
ISOLATION_COURSE_CODE = f"ISOL_{uuid.uuid4().hex[:8].upper()}"


def test_transactional_rollback_creates_row(db_session):
    """Creates a row inside db_session transaction. Should roll back at teardown."""
    course = make_course(db_session, code=ISOLATION_COURSE_CODE, name="Isolation Test Course")
    assert course.id is not None

    found = db_session.execute(
        select(Course).where(Course.code == ISOLATION_COURSE_CODE)
    ).scalar_one_or_none()
    assert found is not None
    assert found.code == ISOLATION_COURSE_CODE


def test_transactional_rollback_leaves_no_rows(db_session):
    """Verifies that the row from the previous test was rolled back and is NOT present."""
    found = db_session.execute(
        select(Course).where(Course.code == ISOLATION_COURSE_CODE)
    ).scalar_one_or_none()
    assert found is None, "Row from previous test was not rolled back!"


import modules.cp.llm_client as cp_client
import modules.qp.llm_client as qp_client


def test_fake_llm_provider_cp_fixtures(fake_llm):
    """Verifies FakeLLMProvider intercepts CP generation without Ollama."""
    result = cp_client.generate_json("Extract metadata", schema={"properties": {"metadata": {}}})
    assert "metadata" in result
    assert result["metadata"]["course_name"] == "Test Engineering"
    assert result["metadata"]["course_code"] == "CS101"

    outcomes = cp_client.generate_json("Extract COs", schema={"properties": {"course_outcomes": {}}})
    assert "course_outcomes" in outcomes
    assert len(outcomes["course_outcomes"]) == 2
    assert outcomes["course_outcomes"][0]["id"] == "CO1"


def test_fake_llm_provider_qp_fixtures(fake_llm):
    """Verifies FakeLLMProvider intercepts QP generation without Ollama."""
    result = qp_client.generate_json("Extract questions")
    assert "questions" in result
    assert len(result["questions"]) == 2
    assert result["questions"][0]["question_no"] == "Q1"
    assert result["questions"][0]["co_ids"] == ["CO1"]


def test_data_factories(db_session):
    """Verifies make_course, make_class, make_assessment, and make_questions."""
    course = make_course(db_session, name="Software Testing", credits=3.0)
    assert course.id is not None
    assert course.credits == Decimal("3.0")

    cls = make_class(db_session, course_id=course.id, class_name="IT-B")
    assert cls.id is not None
    assert cls.course_id == course.id

    assessment = make_assessment(db_session, class_id=cls.id, name="Unit Test 1", total_marks=15.0)
    assert assessment.id is not None
    assert assessment.class_id == cls.id
    assert assessment.total_marks == Decimal("15.0")

    questions = make_questions(
        db_session,
        assessment_id=assessment.id,
        class_id=cls.id,
        questions_data=[
            {"question_no": "Q1", "max_marks": 5.0, "display_order": 0},
            {"question_no": "Q2", "max_marks": 10.0, "display_order": 1},
        ],
    )
    assert len(questions) == 2
    assert questions[0].question_no == "Q1"
    assert questions[1].question_no == "Q2"


def test_app_client_db_override(client, db_session):
    """Verifies client uses db_session and runs without Ollama."""
    resp = client.get("/health/db")
    assert resp.status_code == 200
    assert resp.json()["database"] == "ok"
