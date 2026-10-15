"""UX-04 — readable URL slugs for courses, classes and assessments."""

import os
import sys
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, Class, Course
from models.slugs import RESERVED_ASSESSMENT_SLUGS, RESERVED_COURSE_SLUGS, slugify, unique_slug
from tests.conftest import make_assessment, make_class, make_course


# ─── Pure rules (no database) ───────────────────────────────────────────────

@pytest.mark.parametrize(
    "text, expected",
    [
        ("DM", "dm"),
        ("BTech AIDS A", "btech-aids-a"),
        ("MT-1", "mt-1"),
        ("  B.Tech  CE — Div A  ", "b-tech-ce-div-a"),
        ("Class Test 1 & 2", "class-test-1-2"),
        ("Électronique", "electronique"),
        ("A_S3", "a-s3"),
        ("---", "item"),
        ("", "item"),
        (None, "item"),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_slugify_fallback_and_length():
    assert slugify("!!!", "course") == "course"
    long_slug = slugify("word " * 40)
    assert len(long_slug) <= 60 and not long_slug.endswith("-")


def test_unique_slug_adds_numeric_suffixes():
    assert unique_slug("dm", set()) == "dm"
    assert unique_slug("dm", {"dm"}) == "dm-2"
    assert unique_slug("dm", {"dm", "dm-2", "dm-3"}) == "dm-4"
    assert unique_slug("dm", {"dm-2"}) == "dm"


# ─── Persisted behaviour (needs the UX-04 migration applied) ────────────────

def _tag() -> str:
    """Keeps this test's course slugs clear of real rows in the shared database."""
    return "ux" + uuid.uuid4().hex[:8]


def test_slug_comes_from_abbreviation_with_name_as_fallback(db_session: Session):
    tag = _tag()
    course = make_course(db_session, name="Discrete Mathematics", abbreviation=f"{tag} DM")
    assert course.slug == f"{tag}-dm"

    klass = make_class(db_session, course_id=course.id, class_name="B.Tech AIDS Division A",
                       abbreviation="BTech AIDS A")
    assert klass.slug == "btech-aids-a"

    # Assessments have no abbreviation: the name is used
    assessment = make_assessment(db_session, class_id=klass.id, name="MT-1")
    assert assessment.slug == "mt-1"


def test_clashes_get_suffixes_and_uniqueness_is_per_parent(db_session: Session):
    tag = _tag()
    first = make_course(db_session, abbreviation=tag)
    second = make_course(db_session, abbreviation=tag.upper())
    third = make_course(db_session, abbreviation=f" {tag} ")
    assert [first.slug, second.slug, third.slug] == [tag, f"{tag}-2", f"{tag}-3"]

    # Class slugs only have to be unique within their course
    class_a = make_class(db_session, course_id=first.id, class_name="Class A", abbreviation="A-S3")
    class_b = make_class(db_session, course_id=first.id, class_name="Class B", abbreviation="A S3")
    other_course_class = make_class(db_session, course_id=second.id, class_name="Class A",
                                    abbreviation="A-S3")
    assert [class_a.slug, class_b.slug, other_course_class.slug] == ["a-s3", "a-s3-2", "a-s3"]

    # Assessment slugs only have to be unique within their class
    mt1 = make_assessment(db_session, class_id=class_a.id, name="MT 1")
    mt1_again = make_assessment(db_session, class_id=class_a.id, name="MT-1")
    other_class_mt1 = make_assessment(db_session, class_id=class_b.id, name="MT 1")
    assert [mt1.slug, mt1_again.slug, other_class_mt1.slug] == ["mt-1", "mt-1-2", "mt-1"]


def test_two_new_siblings_in_one_flush_do_not_clash(db_session: Session):
    klass = make_class(db_session)
    one = Assessment(class_id=klass.id, name="Quiz", status="CREATED")
    two = Assessment(class_id=klass.id, name="Quiz", status="CREATED")
    db_session.add_all([one, two])
    db_session.flush()
    assert {one.slug, two.slug} == {"quiz", "quiz-2"}


def test_course_slug_never_shadows_a_frontend_route(db_session: Session):
    course = make_course(db_session, abbreviation="Dashboard")
    assert course.slug not in RESERVED_COURSE_SLUGS
    assert course.slug.startswith("dashboard-")


def test_assessment_slug_never_shadows_the_course_policy_page(db_session: Session):
    """/<course>/<class>/course-policy is the course policy review page (T2.2)."""
    assert "course-policy" in RESERVED_ASSESSMENT_SLUGS
    klass = make_class(db_session)
    assessment = make_assessment(db_session, class_id=klass.id, name="Course Policy")
    assert assessment.slug == "course-policy-2"


def test_lookups_by_slug(client: TestClient, db_session: Session):
    tag = _tag()
    course = make_course(db_session, abbreviation=tag)
    klass = make_class(db_session, course_id=course.id, abbreviation="A-S3")
    draft = make_class(db_session, course_id=course.id, class_name="Draft", abbreviation="D-S1",
                       setup_status="draft")
    assessment = make_assessment(db_session, class_id=klass.id, name="MT-1")

    found = client.get(f"/api/v1/courses/by-slug/{tag}")
    assert found.status_code == 200, found.text
    assert (found.json()["id"], found.json()["slug"]) == (str(course.id), tag)

    found = client.get(f"/api/v1/courses/{course.id}/classes/by-slug/a-s3")
    assert found.status_code == 200, found.text
    assert found.json()["id"] == str(klass.id)
    # Draft classes resolve too (their URL redirects to setup)
    assert client.get(f"/api/v1/courses/{course.id}/classes/by-slug/d-s1").json()["id"] == str(draft.id)

    found = client.get(f"/api/v1/classes/{klass.id}/assessments/by-slug/mt-1")
    assert found.status_code == 200, found.text
    assert (found.json()["id"], found.json()["slug"]) == (str(assessment.id), "mt-1")

    # Unknown slugs, and slugs looked up under the wrong parent, are 404
    assert client.get(f"/api/v1/courses/by-slug/{tag}-missing").status_code == 404
    assert client.get(f"/api/v1/courses/{course.id}/classes/by-slug/missing").status_code == 404
    assert client.get(f"/api/v1/classes/{draft.id}/assessments/by-slug/mt-1").status_code == 404
    assert client.get(f"/api/v1/classes/{klass.id}/assessments/by-slug/missing").status_code == 404

    # Lists and reads carry the slug; the id-based endpoints still work
    listed = client.get(f"/api/v1/classes/{klass.id}/assessments").json()
    assert [a["slug"] for a in listed] == ["mt-1"]
    assert client.get(f"/api/v1/assessments/{assessment.id}").json()["slug"] == "mt-1"


def test_slug_is_regenerated_on_rename(client: TestClient, db_session: Session):
    tag = _tag()
    created = client.post("/api/v1/courses", json={
        "code": f"{tag}-code", "name": "Discrete Mathematics", "abbreviation": f"{tag} dm",
    })
    assert created.status_code == 201, created.text
    course = created.json()
    assert course["slug"] == f"{tag}-dm"

    # Changing the abbreviation changes the slug; the old one stops resolving
    # (abbreviations are limited to 15 characters: the 10-character tag leaves 5)
    renamed = client.patch(f"/api/v1/courses/{course['id']}", json={"abbreviation": f"{tag} dx"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["slug"] == f"{tag}-dx"
    assert client.get(f"/api/v1/courses/by-slug/{tag}-dm").status_code == 404
    assert client.get(f"/api/v1/courses/by-slug/{tag}-dx").json()["id"] == course["id"]

    # Changing only the full name leaves it alone (the abbreviation is the source)
    same = client.patch(f"/api/v1/courses/{course['id']}", json={"name": "Discrete Maths"})
    assert same.json()["slug"] == f"{tag}-dx"

    klass = client.post(f"/api/v1/courses/{course['id']}/classes", json={
        "academic_year": "2026-27", "class_name": "Division A", "abbreviation": "A-S3", "semester": "3",
    }).json()
    assert klass["slug"] == "a-s3"
    assert client.patch(f"/api/v1/classes/{klass['id']}", json={"abbreviation": "A-S4"}).json()["slug"] == "a-s4"
    # Other edits keep the slug
    assert client.patch(f"/api/v1/classes/{klass['id']}", json={"strength": 60}).json()["slug"] == "a-s4"

    assessment = client.post(f"/api/v1/classes/{klass['id']}/assessments", json={"name": "MT-1"}).json()
    other = client.post(f"/api/v1/classes/{klass['id']}/assessments", json={"name": "Quiz"}).json()
    assert (assessment["slug"], other["slug"]) == ("mt-1", "quiz")

    # A rename onto a sibling's slug gets a suffix
    clash = client.patch(f"/api/v1/assessments/{other['id']}", json={"name": "MT 1"}).json()
    assert clash["slug"] == "mt-1-2"
    # Renaming to the same slug (different spelling) keeps it stable
    assert client.patch(f"/api/v1/assessments/{assessment['id']}", json={"name": "mt 1"}).json()["slug"] == "mt-1"
    assert client.patch(f"/api/v1/assessments/{assessment['id']}", json={"total_marks": 20}).json()["slug"] == "mt-1"


def test_rows_always_have_a_slug(db_session: Session):
    """Rows created without going through a service still get one."""
    course = Course(code=f"UX-{uuid.uuid4().hex[:6]}", name="!!!", abbreviation="??")
    db_session.add(course)
    db_session.flush()
    assert course.slug.startswith("course")

    klass = Class(course_id=course.id, academic_year="2026-27", class_name="Div A", abbreviation="A")
    db_session.add(klass)
    db_session.flush()
    assert klass.slug == "a"
