"""T1.1 — login and ownership.

Tokens are signed with the test key from conftest (`make_token`); Supabase
is never called. The first half needs no database.
"""

import os
import sys
import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from auth.tokens import InvalidTokenError, verify_access_token
from main import app
from models import (
    AttainmentCalculation,
    Class,
    Course,
    CourseOutcome,
    CoursePolicy,
    MarksUpload,
    Report,
    User,
)
from tests.conftest import (
    DEFAULT_USER_ID,
    TEST_SUPABASE_URL,
    make_assessment,
    make_class,
    make_course,
    make_questions,
    make_token,
    make_user,
)


# ─── Token verification (no database) ───────────────────────────────────────

def test_valid_token_is_accepted():
    user_id = uuid.uuid4()
    claims = verify_access_token(make_token(user_id, email="a@attainx.test"))
    assert (claims["sub"], claims["email"], claims["aud"]) == (str(user_id), "a@attainx.test", "authenticated")


@pytest.mark.parametrize(
    "token_kwargs",
    [
        {"expires_in": -600},                                  # expired (past the leeway)
        {"aud": "anon"},                                       # wrong audience
        {"iss": "https://another-project.supabase.co/auth/v1"},  # another project's token
        {"sub": "not-a-uuid"},
        {"key": ec.generate_private_key(ec.SECP256R1())},      # signed by someone else
        {"key": "guessed-secret-guessed-secret-guessed", "algorithm": "HS256"},  # no shared secret set
    ],
    ids=["expired", "audience", "issuer", "subject", "signature", "hs256-without-secret"],
)
def test_bad_tokens_are_rejected(token_kwargs):
    with pytest.raises(InvalidTokenError):
        verify_access_token(make_token(uuid.uuid4(), **token_kwargs))


@pytest.mark.parametrize("token", ["", "not-a-token", "a.b.c"])
def test_garbage_is_rejected(token):
    with pytest.raises(InvalidTokenError):
        verify_access_token(token)


def test_unsigned_token_is_rejected():
    import jwt

    unsigned = jwt.encode(
        {"sub": str(uuid.uuid4()), "aud": "authenticated", "iss": f"{TEST_SUPABASE_URL}/auth/v1",
         "exp": 4102444800},
        key=None, algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        verify_access_token(unsigned)


def test_hs256_is_accepted_only_with_the_shared_secret(monkeypatch):
    secret = "legacy-shared-secret-of-at-least-32-bytes!"
    token = make_token(uuid.uuid4(), key=secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        verify_access_token(token)

    monkeypatch.setenv("SUPABASE_JWT_SECRET", secret)
    assert verify_access_token(token)["aud"] == "authenticated"
    with pytest.raises(InvalidTokenError):
        verify_access_token(make_token(uuid.uuid4(), key="x" * 40, algorithm="HS256"))


def test_a_clock_a_few_seconds_behind_supabase_is_tolerated():
    # NEW-10: this machine's clock runs behind Supabase's, so a fresh token's
    # iat is a few seconds in the future here — it must still be accepted
    import time

    now = int(time.time())
    assert verify_access_token(make_token(uuid.uuid4(), iat=now + 5, nbf=now + 5))
    with pytest.raises(InvalidTokenError, match="not yet valid"):
        verify_access_token(make_token(uuid.uuid4(), iat=now + 600))


@pytest.mark.parametrize(
    ("token_kwargs", "reason"),
    [
        ({"expires_in": -600}, "token expired"),
        ({"iss": "https://another-project.supabase.co/auth/v1"}, "issuer mismatch"),
        ({"aud": "anon"}, "audience mismatch"),
        ({"key": ec.generate_private_key(ec.SECP256R1())}, "signature invalid"),
        ({"sub": "not-a-uuid"}, "subject is not a UUID"),
    ],
    ids=["expired", "issuer", "audience", "signature", "subject"],
)
def test_rejections_carry_a_short_reason(token_kwargs, reason):
    with pytest.raises(InvalidTokenError) as caught:
        verify_access_token(make_token(uuid.uuid4(), **token_kwargs))
    assert caught.value.reason.startswith(reason)


def test_nothing_is_accepted_when_supabase_url_is_not_set(monkeypatch):
    token = make_token(uuid.uuid4())
    monkeypatch.setenv("SUPABASE_URL", "")
    with pytest.raises(InvalidTokenError):
        verify_access_token(token)


# ─── 401 without a valid token (no database) ────────────────────────────────

def _api_v1_routes() -> list[tuple[str, str]]:
    """(method, path) of every /api/v1 route, path parameters filled in."""
    routes = []
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1"):
            path = route.path
            for param in route.param_convertors:
                path = path.replace("{" + param + "}", "x" if param == "slug" else str(uuid.uuid4()))
            routes.extend((method, path) for method in sorted(route.methods))
    return routes


def test_every_api_route_is_listed():
    assert len(_api_v1_routes()) >= 45
    assert ("GET", "/api/v1/me") in _api_v1_routes()


@pytest.mark.parametrize(
    "headers",
    [
        None,
        {"Authorization": "Bearer not-a-token"},
        {"Authorization": "Basic dGVhY2hlcjpwYXNzd29yZA=="},
        {"X-API-Key": "the-old-api-key"},  # the old API-key gate is gone
    ],
    ids=["no-token", "garbage-token", "basic-auth", "old-api-key"],
)
def test_every_api_route_returns_401_without_a_valid_token(headers):
    client = TestClient(app, raise_server_exceptions=False)
    for method, path in _api_v1_routes():
        response = client.request(method, path, headers=headers)
        assert response.status_code == 401, f"{method} {path} -> {response.status_code}"
        assert response.json()["error"]["message"] == "Not signed in, or the session has expired."


def test_expired_token_returns_401():
    client = TestClient(app, raise_server_exceptions=False)
    # Past the clock-skew leeway (CLOCK_SKEW_SECONDS)
    token = make_token(uuid.uuid4(), expires_in=-600)
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_every_401_logs_one_warning_with_the_reason_and_never_the_token(caplog):
    client = TestClient(app, raise_server_exceptions=False)
    token = make_token(uuid.uuid4(), email="leak-check@attainx-tests.invalid", expires_in=-600)
    with caplog.at_level("WARNING", logger="attainx.auth"):
        assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
        assert client.get("/api/v1/me").status_code == 401
    lines = [r.getMessage() for r in caplog.records if r.name == "attainx.auth"]
    assert lines == ["401 GET /api/v1/me: token expired", "401 GET /api/v1/me: no bearer token"]
    assert all(r.levelname == "WARNING" for r in caplog.records if r.name == "attainx.auth")
    assert not any(token in line or "leak-check" in line for line in caplog.messages)


def test_health_checks_stay_public():
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/health/llm").status_code == 200
    # 200, or 503 when the database is down — never "sign in first"
    assert client.get("/health/db").status_code in (200, 503)


def test_api_key_gate_is_removed():
    import main

    assert not hasattr(main, "require_api_key")
    assert not hasattr(main, "API_KEY")


# ─── /me and first sign-in ──────────────────────────────────────────────────

def test_me_returns_the_signed_in_user(client: TestClient, default_user: User):
    response = client.get("/api/v1/me")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == str(DEFAULT_USER_ID)
    assert body["email"] == default_user.email
    assert body["full_name"] == "Default Teacher"
    assert body["role"] == "FACULTY"
    # "Member since" on the profile page
    assert body["created_at"]


def test_first_request_creates_a_faculty_user(client_for, db_session: Session):
    new_id = uuid.uuid4()
    email = f"new-{new_id.hex[:8]}@attainx-tests.invalid"
    token = make_token(new_id, email=email.upper(), full_name="Meera Nair", role="service_role")
    headers = {"Authorization": f"Bearer {token}"}
    client = client_for(None)

    me = client.get("/api/v1/me", headers=headers)
    assert me.status_code == 200, me.text
    # Always FACULTY: nothing in the token can make someone an admin
    body = me.json()
    assert body["id"] == str(new_id)
    assert body["email"] == email
    assert body["full_name"] == "Meera Nair"
    assert body["role"] == "FACULTY"
    assert body["created_at"]

    # A second request reuses the row, and a new user starts with no courses
    assert client.get("/api/v1/courses", headers=headers).json() == []
    assert db_session.scalar(select(func.count(User.id)).where(User.id == new_id)) == 1


def test_email_already_linked_to_another_id_says_so(client_for, db_session: Session):
    existing = make_user(db_session, email=f"taken-{uuid.uuid4().hex[:8]}@attainx-tests.invalid")
    db_session.commit()
    token = make_token(uuid.uuid4(), email=existing.email)

    me = client_for(None).get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 409, me.text
    assert "already linked to another AttainX account" in me.json()["error"]["message"]


# ─── Ownership ──────────────────────────────────────────────────────────────

def _add(db: Session, row):
    db.add(row)
    db.flush()
    return row


def _build_tree(db: Session, owner: User, tag: str):
    """A course of `owner` with one row at every level below it."""
    course = make_course(db, owner_id=owner.id, name=f"Course {tag}", abbreviation=tag)
    cls = make_class(db, course_id=course.id, strength=40)
    policy = _add(db, CoursePolicy(
        class_id=cls.id, academic_year=cls.academic_year, course_name=course.name, status="VALID",
    ))
    _add(db, CourseOutcome(course_policy_id=policy.id, class_id=cls.id, code="CO1", description="Outcome"))
    assessment = make_assessment(db, class_id=cls.id, name="MT-1")
    make_questions(db, assessment_id=assessment.id, class_id=cls.id)
    upload = _add(db, MarksUpload(assessment_id=assessment.id, class_id=cls.id, status="COMPLETED"))
    calc = _add(db, AttainmentCalculation(
        assessment_id=assessment.id, marks_upload_id=upload.id, calculation_version="1.0",
        threshold=Decimal("40.0"), status="SUCCESS",
    ))
    report = _add(db, Report(
        assessment_id=assessment.id, calculation_id=calc.id, report_type="ATTAINMENT", status="COMPLETED",
    ))
    return SimpleNamespace(
        course=course, cls=cls, policy=policy, assessment=assessment, upload=upload, calc=calc,
        report=report,
    )


@pytest.fixture
def people(db_session: Session):
    """Faculty A and B, each with a full course tree, and an admin."""
    tag = uuid.uuid4().hex[:6]
    teacher_a = make_user(db_session, full_name="Teacher A")
    teacher_b = make_user(db_session, full_name="Teacher B")
    admin = make_user(db_session, role="ADMIN", full_name="Admin")
    built = SimpleNamespace(
        tag=tag, a=teacher_a, b=teacher_b, admin=admin,
        tree_a=_build_tree(db_session, teacher_a, f"a{tag}"),
        tree_b=_build_tree(db_session, teacher_b, f"b{tag}"),
    )
    # Saved like real data (inside the test's outer transaction, which is
    # still rolled back): a request that fails and rolls back must not be
    # able to make these rows disappear and look "protected".
    db_session.commit()
    return built


def _requests_into(tree) -> list[tuple[str, str]]:
    """Every way to read or change `tree` through the API, deletes last."""
    course, cls, assessment = tree.course.id, tree.cls.id, tree.assessment.id
    return [
        ("GET", f"/api/v1/courses/{course}"),
        ("GET", f"/api/v1/courses/by-slug/{tree.course.slug}"),
        ("PATCH", f"/api/v1/courses/{course}"),
        ("GET", f"/api/v1/courses/{course}/delete-impact"),
        ("GET", f"/api/v1/courses/{course}/classes"),
        ("POST", f"/api/v1/courses/{course}/classes"),
        ("GET", f"/api/v1/courses/{course}/classes/by-slug/{tree.cls.slug}"),
        ("GET", f"/api/v1/classes/{cls}"),
        ("PATCH", f"/api/v1/classes/{cls}"),
        ("GET", f"/api/v1/classes/{cls}/delete-impact"),
        ("GET", f"/api/v1/classes/{cls}/students"),
        ("GET", f"/api/v1/classes/{cls}/course-policy/replace-impact"),
        ("POST", f"/api/v1/classes/{cls}/course-policy"),
        ("GET", f"/api/v1/classes/{cls}/course-policies"),
        ("GET", f"/api/v1/classes/{cls}/jobs/active"),
        ("GET", f"/api/v1/classes/{cls}/audit"),
        ("GET", f"/api/v1/course-policies/{tree.policy.id}"),
        ("GET", f"/api/v1/classes/{cls}/assessments"),
        ("POST", f"/api/v1/classes/{cls}/assessments"),
        ("POST", f"/api/v1/classes/{cls}/assessments/from-course-policy"),
        ("GET", f"/api/v1/classes/{cls}/assessments/by-slug/{tree.assessment.slug}"),
        ("GET", f"/api/v1/assessments/{assessment}"),
        ("PATCH", f"/api/v1/assessments/{assessment}"),
        ("GET", f"/api/v1/assessments/{assessment}/delete-impact"),
        ("GET", f"/api/v1/assessments/{assessment}/questions"),
        ("GET", f"/api/v1/assessments/{assessment}/questions/replace-impact"),
        ("GET", f"/api/v1/assessments/{assessment}/jobs/active"),
        ("GET", f"/api/v1/assessments/{assessment}/audit"),
        ("POST", f"/api/v1/assessments/{assessment}/questions?course_policy_id={tree.policy.id}&replace=true"),
        ("GET", f"/api/v1/assessments/{assessment}/marks/replace-impact"),
        ("GET", f"/api/v1/assessments/{assessment}/marks-uploads"),
        ("POST", f"/api/v1/assessments/{assessment}/marks-uploads?replace=true"),
        ("GET", f"/api/v1/assessments/{assessment}/attainment-calculations"),
        ("POST", f"/api/v1/assessments/{assessment}/attainment-calculations"),
        ("GET", f"/api/v1/attainment-calculations/{tree.calc.id}"),
        ("POST", f"/api/v1/attainment-calculations/{tree.calc.id}/reports"),
        ("GET", f"/api/v1/reports/{tree.report.id}"),
        ("GET", f"/api/v1/reports/{tree.report.id}/download"),
        ("DELETE", f"/api/v1/reports/{tree.report.id}"),
        ("DELETE", f"/api/v1/attainment-calculations/{tree.calc.id}"),
        ("DELETE", f"/api/v1/marks-uploads/{tree.upload.id}"),
        ("DELETE", f"/api/v1/assessments/{assessment}/questions"),
        ("DELETE", f"/api/v1/assessments/{assessment}"),
        ("DELETE", f"/api/v1/classes/{cls}"),
        ("DELETE", f"/api/v1/courses/{course}"),
    ]


def _send(client: TestClient, method: str, path: str, tree):
    """Sends a well-formed request, so only ownership can turn it away."""
    if method in ("GET", "DELETE"):
        return client.request(method, path)
    if "course-policy" in path and "from-course-policy" not in path:
        return client.post(path, files={"file": ("cp.pdf", b"%PDF-1.4 test", "application/pdf")})
    if "/questions" in path:
        return client.post(path, files={"file": ("qp.pdf", b"%PDF-1.4 test", "application/pdf")})
    if "marks-uploads" in path:
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("xl/workbook.xml", "<workbook/>")
        return client.post(path, files={"file": ("marks.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    if path.endswith("/attainment-calculations"):
        return client.post(path, json={"marks_upload_id": str(tree.upload.id)})
    if path.endswith("/classes"):
        return client.post(path, json={
            "academic_year": "2026-27", "class_name": "Intruder", "abbreviation": "INT", "semester": "3",
        })
    if path.endswith("/assessments"):
        return client.post(path, json={"name": "Intruder Test"})
    if method == "PATCH":
        return client.patch(path, json={"name": "Renamed by someone else"})
    return client.post(path)


def _row_counts(db: Session, tree) -> tuple:
    db.expire_all()
    return (
        db.scalar(select(Course.name).where(Course.id == tree.course.id)),
        db.scalar(select(Class.class_name).where(Class.id == tree.cls.id)),
        db.scalar(select(func.count(Class.id)).where(Class.course_id == tree.course.id)),
        db.scalar(select(func.count(Report.id)).where(Report.id == tree.report.id)),
        db.scalar(select(func.count(MarksUpload.id)).where(MarksUpload.id == tree.upload.id)),
        db.scalar(
            select(func.count(AttainmentCalculation.id)).where(AttainmentCalculation.id == tree.calc.id)
        ),
    )


def test_faculty_cannot_see_or_change_another_teachers_course(client_for, db_session: Session, people):
    """Everything under B's course is 404 for A — exactly like an id that does not exist."""
    before = _row_counts(db_session, people.tree_b)
    as_a = client_for(people.a)

    for method, path in _requests_into(people.tree_b):
        response = _send(as_a, method, path, people.tree_b)
        assert response.status_code == 404, f"{method} {path} -> {response.status_code} {response.text}"
        assert response.json()["error"]["type"] == "NotFoundError"

    # Nothing of B's was touched
    assert _row_counts(db_session, people.tree_b) == before


def test_someone_elses_id_looks_exactly_like_a_missing_id(client_for, people):
    as_a = client_for(people.a)
    missing = uuid.uuid4()
    for template in (
        "/api/v1/courses/{}", "/api/v1/classes/{}", "/api/v1/assessments/{}",
    ):
        theirs = {
            "/api/v1/courses/{}": people.tree_b.course.id,
            "/api/v1/classes/{}": people.tree_b.cls.id,
            "/api/v1/assessments/{}": people.tree_b.assessment.id,
        }[template]
        hidden = as_a.get(template.format(theirs))
        absent = as_a.get(template.format(missing))
        assert hidden.status_code == absent.status_code == 404
        assert hidden.json()["error"]["message"].replace(str(theirs), "ID") == \
            absent.json()["error"]["message"].replace(str(missing), "ID")


def test_faculty_can_use_their_own_course(client_for, people):
    as_a = client_for(people.a)
    tree = people.tree_a
    for method, path in _requests_into(tree):
        if method != "GET" or path.endswith("/download"):
            continue  # the report file was never written; changes are covered elsewhere
        response = as_a.get(path)
        assert response.status_code == 200, f"GET {path} -> {response.status_code} {response.text}"

    renamed = as_a.patch(f"/api/v1/classes/{tree.cls.id}", json={"strength": 55})
    assert renamed.status_code == 200 and renamed.json()["strength"] == 55
    assert as_a.delete(f"/api/v1/courses/{tree.course.id}").status_code == 204
    assert as_a.get(f"/api/v1/courses/{tree.course.id}").status_code == 404


def test_course_list_and_dashboard_only_cover_own_courses(client_for, people):
    as_a, as_b = client_for(people.a), client_for(people.b)

    assert [c["id"] for c in as_a.get("/api/v1/courses").json()] == [str(people.tree_a.course.id)]
    assert [c["id"] for c in as_b.get("/api/v1/courses").json()] == [str(people.tree_b.course.id)]

    stats = as_a.get("/api/v1/dashboard/stats").json()
    assert stats == {"total_courses": 1, "total_classes": 1, "total_students": 40, "total_assessments": 1}


def test_admin_sees_and_changes_everything(client_for, db_session: Session, people):
    ownerless = make_course(db_session, owner_id=None, name="Ownerless", abbreviation=f"n{people.tag}")
    as_admin = client_for(people.admin)

    listed = {c["id"] for c in as_admin.get("/api/v1/courses").json()}
    assert {str(people.tree_a.course.id), str(people.tree_b.course.id), str(ownerless.id)} <= listed

    for tree in (people.tree_a, people.tree_b):
        for method, path in _requests_into(tree):
            if method == "GET" and not path.endswith("/download"):
                response = as_admin.get(path)
                assert response.status_code == 200, f"GET {path} -> {response.status_code}"

    totals = as_admin.get("/api/v1/dashboard/stats").json()
    assert totals["total_courses"] >= 3 and totals["total_students"] >= 80

    assert as_admin.patch(
        f"/api/v1/classes/{people.tree_b.cls.id}", json={"strength": 70}
    ).json()["strength"] == 70
    assert as_admin.delete(f"/api/v1/courses/{people.tree_a.course.id}").status_code == 204

    # A course without an owner is the admin's alone to see
    assert as_admin.get(f"/api/v1/courses/{ownerless.id}").status_code == 200
    assert client_for(people.a).get(f"/api/v1/courses/{ownerless.id}").status_code == 404
    assert client_for(people.a).get(f"/api/v1/courses/by-slug/{ownerless.slug}").status_code == 404


def test_creating_a_course_sets_the_owner(client_for, db_session: Session, people):
    as_a = client_for(people.a)
    created = as_a.post("/api/v1/courses", json={
        "code": f"T11-{people.tag}", "name": "Owned Course", "abbreviation": f"o{people.tag}",
    })
    assert created.status_code == 201, created.text
    course_id = uuid.UUID(created.json()["id"])
    assert db_session.get(Course, course_id).owner_id == people.a.id

    assert as_a.get(f"/api/v1/courses/{course_id}").status_code == 200
    assert client_for(people.b).get(f"/api/v1/courses/{course_id}").status_code == 404
    assert client_for(people.admin).get(f"/api/v1/courses/{course_id}").status_code == 200


def test_course_code_and_slug_are_unique_per_owner(client_for, people):
    as_a, as_b = client_for(people.a), client_for(people.b)
    body = {"code": f"DUP-{people.tag}", "name": "Discrete Mathematics", "abbreviation": f"d{people.tag}"}

    first = as_a.post("/api/v1/courses", json=body)
    assert first.status_code == 201, first.text
    assert first.json()["slug"] == f"d{people.tag}"

    # Another teacher may use the same code and gets the same plain slug
    other = as_b.post("/api/v1/courses", json=body)
    assert other.status_code == 201, other.text
    assert other.json()["slug"] == f"d{people.tag}"

    # ... but the same teacher may not repeat a code, and a repeated abbreviation gets "-2"
    assert as_a.post("/api/v1/courses", json=body).status_code == 409
    again = as_a.post("/api/v1/courses", json={**body, "code": f"DUP2-{people.tag}"})
    assert again.json()["slug"] == f"d{people.tag}-2"

    # Each teacher's slug resolves to their own course
    assert as_a.get(f"/api/v1/courses/by-slug/d{people.tag}").json()["id"] == first.json()["id"]
    assert as_b.get(f"/api/v1/courses/by-slug/d{people.tag}").json()["id"] == other.json()["id"]


def test_course_policy_of_another_teacher_cannot_be_used_for_own_questions(client_for, people):
    """A's assessment + B's course policy: B's policy must not be readable through it."""
    response = client_for(people.a).post(
        f"/api/v1/assessments/{people.tree_a.assessment.id}/questions"
        f"?course_policy_id={people.tree_b.policy.id}",
        files={"file": ("qp.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert response.status_code == 404, response.text
