"""T0.12 / FEAT-01 — assessment cards are created from the Course Policy's
assessment scheme, in the same transaction as the CP save."""

import io
import os
import sys
from typing import get_args
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, CoursePolicy
from modules.cp.assessment_scheme import (
    ALLOWED_TYPES,
    MARKS_ONLY_TYPES,
    NO_SCHEME_WARNING,
    QUESTION_PAPER_TYPES,
    build_assessment_components,
    map_assessment_type,
)
from schemas.assessment import AssessmentType
from tests.conftest import finish_cp_upload, make_assessment, make_class

# Cards the synthetic CP fixture's scheme should produce: name -> (type, raw marks).
# Its TEE row and ICA aggregate make no card (T4.3).
EXPECTED_CARDS = {
    "Class Test 1": ("Mid-Term", 10),
    "Class Test 2": ("Mid-Term", 10),
    "Mini Project": ("Project", 15),
    "Lab Exam + Viva": ("Lab Exam", 5),
}


def _upload_cp(client: TestClient, class_id) -> dict:
    """Uploads a CP through the real pipeline: only PDF text extraction is
    stubbed, parsing goes through the fake LLM (conftest.fake_llm)."""
    extracted = {"raw_text": "Synthetic course policy text", "pages": [], "tables": []}
    with patch("modules.cp.cp_service.extract_cp", return_value=extracted):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        response = client.post(f"/api/v1/classes/{class_id}/course-policy", files=files)
        # The upload only queues a job (T1.3); the worker extracts and saves
        return finish_cp_upload(client, response)


def _class_assessments(db: Session, class_id) -> list[Assessment]:
    return db.query(Assessment).filter(Assessment.class_id == class_id).all()


def test_cards_created_on_cp_save(client: TestClient, db_session: Session):
    cls = make_class(db_session, class_name="T12 First Upload", setup_status="draft")

    body = _upload_cp(client, cls.id)

    assert body["assessment_warning"] is None
    created = {a["name"]: a for a in body["created_assessments"]}
    assert set(created) == set(EXPECTED_CARDS)
    for name, (expected_type, expected_marks) in EXPECTED_CARDS.items():
        card = created[name]
        assert card["type"] == expected_type
        assert card["total_marks"] == expected_marks
        assert card["status"] == "CREATED"
        assert card["source"] == "course_policy"

    # No card for the TEE (T4.1b, DEC-91)
    assert "TEE" not in created
    assert created["Class Test 1"]["scaled_marks"] is None

    # Persisted, and the list endpoint reports the source flag
    assert len(_class_assessments(db_session, cls.id)) == len(EXPECTED_CARDS)
    listed = client.get(f"/api/v1/classes/{cls.id}/assessments").json()
    assert {a["name"] for a in listed} == set(EXPECTED_CARDS)
    assert all(a["source"] == "course_policy" for a in listed)

    # A manually added assessment is not CP-sourced
    manual = client.post(
        f"/api/v1/classes/{cls.id}/assessments", json={"name": "Surprise Quiz", "type": "Quiz"}
    ).json()
    assert manual["source"] == "manual"


def test_replace_recreates_cards(client: TestClient, db_session: Session):
    cls = make_class(db_session, class_name="T12 Replace")

    first = _upload_cp(client, cls.id)
    first_ids = {a["id"] for a in first["created_assessments"]}
    make_assessment(db_session, class_id=cls.id, name="Manual Extra")

    second = _upload_cp(client, cls.id)
    second_ids = {a["id"] for a in second["created_assessments"]}

    assert {a["name"] for a in second["created_assessments"]} == set(EXPECTED_CARDS)
    assert first_ids.isdisjoint(second_ids)

    # Old cards (and the manual one) were wiped with the old CP; only the new set remains
    remaining = _class_assessments(db_session, cls.id)
    assert {str(a.id) for a in remaining} == second_ids
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 1


def test_empty_scheme_returns_warning_and_creates_nothing(
    client: TestClient, db_session: Session, fake_llm
):
    fake_llm.cp_fixture = {**fake_llm.cp_fixture, "assessment_scheme": []}
    cls = make_class(db_session, class_name="T12 No Scheme")

    body = _upload_cp(client, cls.id)

    assert body["created_assessments"] == []
    assert body["assessment_warning"] == NO_SCHEME_WARNING
    assert _class_assessments(db_session, cls.id) == []

    # The endpoint reports the same warning and still creates nothing
    response = client.post(f"/api/v1/classes/{cls.id}/assessments/from-course-policy")
    assert response.status_code == 201, response.text
    assert response.json() == {
        "created": [], "skipped_existing": [], "warning": NO_SCHEME_WARNING,
    }
    assert _class_assessments(db_session, cls.id) == []


def test_endpoint_creates_cards_for_existing_class_and_skips_existing_names(
    client: TestClient, db_session: Session, fake_llm
):
    # An "existing" class: it has a CP but its cards were never created
    cls = make_class(db_session, class_name="T12 Existing Class")
    db_session.add(CoursePolicy(
        class_id=cls.id, academic_year=cls.academic_year, status="VALID",
        course_name="Existing Course", assessment_scheme=fake_llm.cp_fixture["assessment_scheme"],
    ))
    make_assessment(db_session, class_id=cls.id, name="class test 1", type="Mid-Term")
    db_session.flush()

    response = client.post(f"/api/v1/classes/{cls.id}/assessments/from-course-policy")
    assert response.status_code == 201, response.text
    body = response.json()

    assert body["warning"] is None
    assert body["skipped_existing"] == ["Class Test 1"]
    assert {a["name"] for a in body["created"]} == set(EXPECTED_CARDS) - {"Class Test 1"}
    assert all(a["source"] == "course_policy" for a in body["created"])

    # The pre-existing card is untouched and stays manual
    listed = {a["name"]: a for a in client.get(f"/api/v1/classes/{cls.id}/assessments").json()}
    assert len(listed) == len(EXPECTED_CARDS)
    assert listed["class test 1"]["source"] == "manual"

    # Calling it again creates nothing new
    again = client.post(f"/api/v1/classes/{cls.id}/assessments/from-course-policy").json()
    assert again["created"] == []
    assert set(again["skipped_existing"]) == set(EXPECTED_CARDS)
    assert len(_class_assessments(db_session, cls.id)) == len(EXPECTED_CARDS)


def test_endpoint_404_when_class_has_no_course_policy(client: TestClient, db_session: Session):
    cls = make_class(db_session, class_name="T12 No CP")
    response = client.post(f"/api/v1/classes/{cls.id}/assessments/from-course-policy")
    assert response.status_code == 404, response.text


def test_type_mapping_uses_allowed_types_and_flags_unknown():
    assert set(ALLOWED_TYPES) <= set(get_args(AssessmentType))

    for name in ("Class Test 1", "Mid-Term Exam", "TEE (Term End Examination)", "Quiz"):
        assessment_type, flagged = map_assessment_type(name)
        assert assessment_type in QUESTION_PAPER_TYPES and not flagged, name

    for name in ("Mini Project", "Lab performance evaluation", "Assignments",
                 "Lab Exam + Viva", "Class Participation"):
        assessment_type, flagged = map_assessment_type(name)
        assert assessment_type in MARKS_ONLY_TYPES and not flagged, name

    assessment_type, flagged = map_assessment_type("Zorblax")
    assert assessment_type in ALLOWED_TYPES and flagged


def test_scheme_totals_and_ica_are_skipped():
    components, skipped = build_assessment_components([
        {"assessment_type": "Class test 1 and 2", "weightage": "20 Marks", "rules": ""},
        {"assessment_type": "ICA (Internal Continuous Assessment)", "weightage": "50 Marks", "rules": ""},
        {"assessment_type": "Total", "weightage": "150", "rules": ""},
        {"assessment_type": "Term End Examination (TEE)", "weightage": "50 Marks", "rules": ""},
    ])
    assert [(c["name"], c["type"], int(c["total_marks"])) for c in components] == [
        ("Class Test 1", "Mid-Term", 10),
        ("Class Test 2", "Mid-Term", 10),
    ]
    assert skipped == [
        "ICA (Internal Continuous Assessment)",
        "Total",
        "Term End Examination (TEE)",
    ]
    assert build_assessment_components({}) == ([], [])


def test_mad_like_fixture_creates_correct_cards():
    mad_scheme = [
        {"assessment_type": "Class Test-1", "weightage": "10 Marks", "rules": ""},
        {"assessment_type": "Class Test-2", "weightage": "10 Marks", "rules": ""},
        {"assessment_type": "Lab Submissions/Performance", "weightage": "20 Marks", "rules": ""},
        {"assessment_type": "Assignments", "weightage": "10 Marks", "rules": ""},
        {"assessment_type": "Viva", "weightage": "10 Marks", "rules": ""},
        {"assessment_type": "Mini Project", "weightage": "30 Marks", "rules": ""},
        {"assessment_type": "Class Performance", "weightage": "10 Marks", "rules": ""},
        {"assessment_type": "Term End Examination (TEE)", "weightage": "50 Marks", "rules": ""},
        {"assessment_type": "Total", "weightage": "150 Marks", "rules": ""},
    ]
    components, skipped = build_assessment_components(mad_scheme)
    names_and_marks = [(c["name"], int(c["total_marks"])) for c in components]
    assert names_and_marks == [
        ("Class Test-1", 10),
        ("Class Test-2", 10),
        ("Lab Submissions/Performance", 20),
        ("Assignments", 10),
        ("Viva", 10),
        ("Mini Project", 30),
        ("Class Performance", 10),
    ]
    assert "Term End Examination (TEE)" in skipped
    assert "Total" in skipped
    assert not any("TEE" in c["name"] or "Term End" in c["name"] for c in components)
    assert not any(c["type"] == "ICA" for c in components)


def test_dm_like_fixture_creates_correct_cards():
    dm_scheme = [
        {"assessment_type": "Class Test-1", "weightage": "10", "rules": ""},
        {"assessment_type": "Class Test-2", "weightage": "10", "rules": ""},
        {"assessment_type": "Tutorial Class Participation", "weightage": "10", "rules": ""},
        {"assessment_type": "Presentation based on Application", "weightage": "10", "rules": ""},
        {"assessment_type": "Class Participation", "weightage": "10", "rules": ""},
        {"assessment_type": "Term End Examination (TEE)", "weightage": "50", "rules": ""},
    ]
    components, skipped = build_assessment_components(dm_scheme)
    names = [c["name"] for c in components]
    assert names == [
        "Class Test-1",
        "Class Test-2",
        "Tutorial Class Participation",
        "Presentation Based On Application",
        "Class Participation",
    ]
    assert "Term End Examination (TEE)" in skipped
    assert not any("TEE" in c["name"] for c in components)
    assert not any(c["type"] == "ICA" for c in components)
