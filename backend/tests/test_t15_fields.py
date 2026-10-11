"""T0.15 — abbreviations + display choice, courses.program removed,
year_of_study derived from semester, CP-created assessments dated."""

import io
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, Class, Course, CoursePolicy
from schemas.class_ import ClassCreate, ClassUpdate
from schemas.course import CourseCreate, CourseRead, CourseUpdate
from services.class_service import derive_year_of_study
from services.report_service import build_report_context_from_db
from tests.conftest import make_class, make_course


# ─── Pure rules (no database) ───────────────────────────────────────────────

@pytest.mark.parametrize(
    "semester, expected",
    [("1", 1), ("2", 1), ("3", 2), ("4", 2), ("5", 3), ("6", 3), ("7", 4), ("8", 4),
     (5, 3), (" 6 ", 3), (None, None), ("", None), ("III", None), ("0", None)],
)
def test_year_of_study_is_derived_from_semester(semester, expected):
    assert derive_year_of_study(semester) == expected


def test_abbreviation_is_required_and_limited_on_create():
    with pytest.raises(ValidationError):
        CourseCreate(code="CS1", name="Discrete Mathematics")
    with pytest.raises(ValidationError):
        CourseCreate(code="CS1", name="Discrete Mathematics", abbreviation="   ")
    with pytest.raises(ValidationError):
        CourseCreate(code="CS1", name="Discrete Mathematics", abbreviation="X" * 16)
    with pytest.raises(ValidationError):
        ClassCreate(academic_year="2026-27", class_name="B.Tech CE Division A")

    course = CourseCreate(code="CS1", name="Discrete Mathematics", abbreviation=" DM ")
    assert (course.abbreviation, course.display_name) == ("DM", "full")
    klass = ClassCreate(
        academic_year="2026-27", class_name="B.Tech CE Division A",
        abbreviation="A-S3", display_name="abbreviation",
    )
    assert klass.display_name == "abbreviation"


def test_display_name_and_abbreviation_validation_on_update():
    with pytest.raises(ValidationError):
        CourseCreate(code="CS1", name="DM", abbreviation="DM", display_name="short")
    # May be omitted on PATCH, but never cleared
    assert CourseUpdate().model_dump(exclude_unset=True) == {}
    with pytest.raises(ValidationError):
        CourseUpdate(abbreviation=None)
    with pytest.raises(ValidationError):
        ClassUpdate(display_name=None)


def test_program_and_year_of_study_are_not_form_fields():
    assert "program" not in CourseCreate.model_fields
    assert "program" not in CourseRead.model_fields
    assert not hasattr(Course, "program")
    assert "year_of_study" not in ClassCreate.model_fields
    assert "year_of_study" not in ClassUpdate.model_fields


def _fake_policy(*, program, department, metadata=None):
    course = SimpleNamespace(name="Discrete Mathematics", code="CS1", department=department)
    klass = SimpleNamespace(course=course, semester="3", academic_year="2026-27")
    return SimpleNamespace(
        class_=klass, program=program, raw_extraction={"metadata": metadata or {}},
        course_name=None, course_code=None, semester=None, academic_year=None,
        course_outcomes=[], program_outcomes=[], program_specific_outcomes=[],
        co_po_mappings=[], assessment_scheme=[],
    )


def test_report_program_name_falls_back_to_department():
    # The course policy's own program wins
    context = build_report_context_from_db(
        None, course_policy=_fake_policy(program="B.Tech CE", department="Computer Engineering")
    )
    assert context.program_name == "B.Tech CE"

    # Otherwise the course's department is used (courses.program no longer exists)
    context = build_report_context_from_db(
        None, course_policy=_fake_policy(program=None, department="Computer Engineering")
    )
    assert context.program_name == "Computer Engineering"

    context = build_report_context_from_db(
        None, course_policy=_fake_policy(program=None, department=None)
    )
    assert context.program_name == ""


def test_abbreviation_required_by_the_api(client: TestClient):
    response = client.post("/api/v1/courses", json={"code": "T15-NOABBR", "name": "No Abbreviation"})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["type"] == "ValidationError"


# ─── Persisted behaviour (needs the T0.15 migration applied) ────────────────

def test_course_and_class_store_abbreviation_and_display_choice(client: TestClient, db_session: Session):
    response = client.post("/api/v1/courses", json={
        "code": "T15-DM", "name": "Discrete Mathematics", "abbreviation": "DM",
        "display_name": "abbreviation", "department": "Computer Engineering",
    })
    assert response.status_code == 201, response.text
    course = response.json()
    assert (course["abbreviation"], course["display_name"]) == ("DM", "abbreviation")
    assert "program" not in course

    # Class: abbreviation is required
    missing = client.post(f"/api/v1/courses/{course['id']}/classes", json={
        "academic_year": "2026-27", "class_name": "B.Tech CE Division A",
    })
    assert missing.status_code == 422, missing.text

    response = client.post(f"/api/v1/courses/{course['id']}/classes", json={
        "academic_year": "2026-27", "class_name": "B.Tech CE Division A",
        "abbreviation": "A-S3", "division": "A", "semester": "3",
    })
    assert response.status_code == 201, response.text
    klass = response.json()
    assert (klass["abbreviation"], klass["display_name"]) == ("A-S3", "full")

    patched = client.patch(f"/api/v1/classes/{klass['id']}", json={"display_name": "abbreviation"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["display_name"] == "abbreviation"
    assert client.patch(f"/api/v1/classes/{klass['id']}", json={"abbreviation": None}).status_code == 422


def test_year_of_study_set_on_create_and_update(client: TestClient, db_session: Session):
    course = make_course(db_session)

    # A client-supplied year_of_study is ignored; semester decides
    response = client.post(f"/api/v1/courses/{course.id}/classes", json={
        "academic_year": "2026-27", "class_name": "T15 Year Class", "abbreviation": "A-S5",
        "semester": "5", "year_of_study": 1,
    })
    assert response.status_code == 201, response.text
    klass = response.json()
    assert klass["year_of_study"] == 3

    updated = client.patch(f"/api/v1/classes/{klass['id']}", json={"semester": "8"})
    assert updated.json()["year_of_study"] == 4

    # Updating something else leaves it alone
    renamed = client.patch(f"/api/v1/classes/{klass['id']}", json={"class_name": "T15 Renamed"})
    assert renamed.json()["year_of_study"] == 4

    cleared = client.patch(f"/api/v1/classes/{klass['id']}", json={"semester": None})
    assert cleared.json()["year_of_study"] is None
    assert db_session.get(Class, klass["id"]).year_of_study is None


def test_cp_created_assessments_are_dated_with_the_extraction_date(
    client: TestClient, db_session: Session, fake_llm
):
    cls = make_class(db_session, class_name="T15 Dated Cards")

    extracted = {"raw_text": "Synthetic course policy text", "pages": [], "tables": []}
    with patch("modules.cp.cp_service.extract_cp", return_value=extracted):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        response = client.post(f"/api/v1/classes/{cls.id}/course-policy", files=files)
    assert response.status_code == 201, response.text
    created = response.json()["created_assessments"]
    assert created

    policy = db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).one()
    extraction_date = policy.created_at.astimezone().date()
    assert {a["date"] for a in created} == {extraction_date.isoformat()}

    # The endpoint for existing classes uses the same date
    db_session.query(Assessment).filter(Assessment.class_id == cls.id).delete()
    db_session.flush()
    again = client.post(f"/api/v1/classes/{cls.id}/assessments/from-course-policy").json()
    assert again["created"]
    assert {a["date"] for a in again["created"]} == {extraction_date.isoformat()}

    # A manually added assessment keeps whatever date the teacher gives (none here)
    manual = client.post(f"/api/v1/classes/{cls.id}/assessments", json={"name": "Manual Quiz"}).json()
    assert manual["date"] is None
