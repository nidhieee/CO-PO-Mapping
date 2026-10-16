"""T1.6: the admin panel — users, temporary passwords, deactivation and
course transfer. The Supabase Auth Admin API is never called: `fake_auth`
replaces auth/admin_client.py's functions (its own tests mock `requests`).
"""

import json
import logging
import os
import sys
import time
import uuid
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from auth import admin_client
from main import app
from models import AuditLog, Course, User
from services import admin_service
from services.errors import AuthProviderError, ConflictError
from tests.conftest import make_class, make_course, make_token, make_user


class FakeAuth:
    """Stands in for Supabase Auth: remembers what the backend asked of it."""

    def __init__(self):
        self.passwords: dict[uuid.UUID, str] = {}
        self.emails: dict[uuid.UUID, str] = {}
        self.banned: dict[uuid.UUID, bool] = {}
        self.deleted: list[uuid.UUID] = []
        self.fail = False

    def _check(self):
        if self.fail:
            raise AuthProviderError(admin_client.UNREACHABLE_MESSAGE)

    def create_user(self, email, password, full_name):
        self._check()
        if email in self.emails.values():
            raise ConflictError(admin_client.EMAIL_TAKEN_MESSAGE)
        user_id = uuid.uuid4()
        self.emails[user_id], self.passwords[user_id] = email, password
        return user_id

    def update_password(self, user_id, password):
        self._check()
        self.passwords[user_id] = password

    def set_banned(self, user_id, banned):
        self._check()
        self.banned[user_id] = banned

    def delete_user(self, user_id):
        self._check()
        self.deleted.append(user_id)


@pytest.fixture(autouse=True)
def fake_auth(monkeypatch) -> FakeAuth:
    fake = FakeAuth()
    for name in ("create_user", "update_password", "set_banned", "delete_user"):
        monkeypatch.setattr(admin_client, name, getattr(fake, name))
    return fake


@pytest.fixture
def staff(client_for, db_session: Session):
    """The only active admin, and two teachers, each signed in."""
    # Any admin already in the database steps aside for this test (rolled back with it)
    db_session.query(User).filter(User.role == "ADMIN").update({"is_active": False})
    tag = uuid.uuid4().hex[:6]
    admin = make_user(db_session, role="ADMIN", full_name=f"Asha Admin {tag}")
    teacher = make_user(db_session, full_name=f"Tara Teacher {tag}")
    other = make_user(db_session, full_name=f"Omar Other {tag}")
    db_session.commit()
    return SimpleNamespace(
        tag=tag, admin=admin, teacher=teacher, other=other,
        as_admin=client_for(admin), as_teacher=client_for(teacher), as_other=client_for(other),
    )


def _entries(db: Session, action: str, entity_id=None) -> list[AuditLog]:
    db.expire_all()
    query = db.query(AuditLog).filter(AuditLog.action == action)
    if entity_id is not None:
        query = query.filter(AuditLog.entity_id == uuid.UUID(str(entity_id)))
    return query.order_by(AuditLog.occurred_at).all()


def _only(db: Session, action: str, entity_id) -> AuditLog:
    found = _entries(db, action, entity_id)
    assert len(found) == 1, f"{action}: expected exactly 1 entry, found {len(found)}"
    return found[0]


def _create(staff, **body) -> dict:
    payload = {"full_name": "New Person", "email": f"new-{uuid.uuid4().hex[:8]}@attainx-tests.invalid", **body}
    response = staff.as_admin.post("/api/v1/admin/users", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _message(response) -> str:
    return response.json()["error"]["message"]


# ══════════════════════════════════════════════════════════════════════════════
# 1. ADMIN only
# ══════════════════════════════════════════════════════════════════════════════

def _admin_routes() -> list[tuple[str, str]]:
    routes = []
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1/admin"):
            path = route.path
            for param in route.param_convertors:
                path = path.replace("{" + param + "}", str(uuid.uuid4()))
            routes.extend((method, path) for method in sorted(route.methods))
    return routes


def test_non_admin_gets_404_on_every_admin_route(staff, db_session: Session):
    routes = _admin_routes()
    assert len(routes) == 9
    target = str(staff.other.id)
    for method, path in routes:
        # Once with nothing, once well-formed and aimed at a real user: 404 either way
        for url, body in ((path, None), (path.replace(path.split("/")[5], target, 1) if "/users/" in path else path, {
            "full_name": "Intruder", "email": "intruder@attainx-tests.invalid", "role": "ADMIN",
            "new_owner_id": str(staff.teacher.id),
        })):
            response = staff.as_teacher.request(method, url, json=body)
            assert response.status_code == 404, f"{method} {url} -> {response.status_code} {response.text}"
            assert response.json()["error"] == {"type": "NotFoundError", "message": "Not found."}

    db_session.expire_all()
    assert db_session.get(User, staff.other.id).is_active is True
    assert db_session.query(User).filter(User.email == "intruder@attainx-tests.invalid").count() == 0
    # And nobody at all without a token
    assert TestClient(app).get("/api/v1/admin/users").status_code == 401


# ══════════════════════════════════════════════════════════════════════════════
# 2. Listing
# ══════════════════════════════════════════════════════════════════════════════

def test_list_users_with_search_and_filters(staff, db_session: Session):
    make_course(db_session, owner_id=staff.teacher.id, abbreviation="L1")
    make_course(db_session, owner_id=staff.teacher.id, abbreviation="L2")
    db_session.commit()
    staff.as_teacher.get("/api/v1/me")  # a request: last sign-in is now known
    staff.as_admin.post(f"/api/v1/admin/users/{staff.other.id}/deactivate")

    def names(**params) -> list[str]:
        response = staff.as_admin.get("/api/v1/admin/users", params={"search": staff.tag, **params})
        assert response.status_code == 200, response.text
        return [u["full_name"] for u in response.json()]

    assert names() == [staff.admin.full_name, staff.other.full_name, staff.teacher.full_name]
    assert names(role="ADMIN") == [staff.admin.full_name]
    assert names(role="FACULTY") == [staff.other.full_name, staff.teacher.full_name]
    assert names(status="inactive") == [staff.other.full_name]
    assert names(status="active", role="FACULTY") == [staff.teacher.full_name]
    # By part of a name or of an email, any case
    assert [u["id"] for u in staff.as_admin.get(
        "/api/v1/admin/users", params={"search": staff.teacher.email.upper()[:18]}
    ).json()] == [str(staff.teacher.id)]
    assert staff.as_admin.get("/api/v1/admin/users", params={"search": "tara teach"}).json()[0]["role"] == "FACULTY"
    assert staff.as_admin.get("/api/v1/admin/users", params={"role": "BOSS"}).status_code == 422

    listed = {u["id"]: u for u in staff.as_admin.get("/api/v1/admin/users", params={"search": staff.tag}).json()}
    teacher = listed[str(staff.teacher.id)]
    assert set(teacher) == {
        "id", "full_name", "email", "role", "is_active", "must_change_password",
        "courses_owned", "last_sign_in_at", "created_at",
    }
    assert (teacher["courses_owned"], teacher["is_active"], teacher["must_change_password"]) == (2, True, False)
    assert teacher["last_sign_in_at"] and teacher["created_at"]
    assert listed[str(staff.other.id)]["is_active"] is False
    assert listed[str(staff.other.id)]["courses_owned"] == 0


def test_list_courses_shows_owner_and_class_counts(staff, db_session: Session):
    course = make_course(db_session, owner_id=staff.teacher.id, name=f"Owned {staff.tag}", abbreviation="OWN")
    make_class(db_session, course_id=course.id, class_name="A", abbreviation="A")
    make_class(db_session, course_id=course.id, class_name="B", abbreviation="B")
    make_class(db_session, course_id=course.id, class_name="Draft", abbreviation="D", setup_status="draft")
    ownerless = make_course(db_session, owner_id=None, name=f"Nobody's {staff.tag}", abbreviation="NOB")
    db_session.commit()

    listed = {c["id"]: c for c in staff.as_admin.get("/api/v1/admin/courses").json()}
    row = listed[str(course.id)]
    assert (row["name"], row["code"], row["abbreviation"]) == (course.name, course.code, "OWN")
    assert (row["owner_id"], row["owner_name"], row["owner_email"]) == (
        str(staff.teacher.id), staff.teacher.full_name, staff.teacher.email,
    )
    assert (row["class_count"], row["draft_class_count"]) == (2, 1)
    assert listed[str(ownerless.id)]["owner_name"] is None


# ══════════════════════════════════════════════════════════════════════════════
# 3. Creating a user: temporary password, once
# ══════════════════════════════════════════════════════════════════════════════

def test_create_returns_a_temp_password_once_and_sets_must_change_password(
    staff, client_for, db_session: Session, fake_auth: FakeAuth, caplog
):
    email = f"Meera.{staff.tag}@Attainx-Tests.invalid"
    with caplog.at_level(logging.DEBUG):
        created = staff.as_admin.post(
            "/api/v1/admin/users", json={"full_name": "  Meera Nair ", "email": email, "role": "FACULTY"}
        )
    assert created.status_code == 201, created.text
    body = created.json()
    password = body["temporary_password"]
    user = body["user"]
    user_id = uuid.UUID(user["id"])

    assert len(password) == admin_service.TEMP_PASSWORD_LENGTH
    assert any(c.islower() for c in password) and any(c.isupper() for c in password)
    assert any(c.isdigit() for c in password) and any(not c.isalnum() for c in password)
    assert (user["full_name"], user["email"], user["role"]) == ("Meera Nair", email.lower(), "FACULTY")
    assert (user["is_active"], user["must_change_password"], user["courses_owned"]) == (True, True, 0)

    # The sign-in account was created with that password, and its id is the user's id
    assert fake_auth.passwords == {user_id: password}
    assert fake_auth.emails == {user_id: email.lower()}
    row = db_session.get(User, user_id)
    assert (row.email, row.role, row.must_change_password, row.is_active) == (email.lower(), "FACULTY", True, True)

    # Once: it is not stored, not logged, not in the audit log, and no endpoint returns it again
    assert password not in caplog.text
    assert password not in json.dumps([
        [str(getattr(row, c.name)) for c in User.__table__.columns]
    ])
    entry = _only(db_session, "admin.user.create", user_id)
    assert entry.actor_id == staff.admin.id
    assert (entry.entity_type, entry.course_id, entry.class_id) == ("user", None, None)
    assert entry.after == {"email": email.lower(), "full_name": "Meera Nair", "role": "FACULTY"}
    assert entry.summary == f"Created faculty account Meera Nair ({email.lower()})"
    assert password not in json.dumps([entry.summary, entry.before, entry.after])
    listing = staff.as_admin.get("/api/v1/admin/users", params={"search": email}).text
    assert password not in listing and "temporary_password" not in listing

    # First sign-in: /me says a new password is required; confirming clears it
    as_new = client_for(row)
    assert as_new.get("/api/v1/me").json()["must_change_password"] is True
    cleared = as_new.post("/api/v1/me/password-changed")
    assert cleared.status_code == 200 and cleared.json()["must_change_password"] is False
    assert as_new.get("/api/v1/me").json()["must_change_password"] is False
    assert staff.as_admin.get("/api/v1/me").json()["must_change_password"] is False


def test_create_refuses_a_used_email_bad_input_and_a_failing_auth_service(
    staff, db_session: Session, fake_auth: FakeAuth
):
    taken = staff.as_admin.post(
        "/api/v1/admin/users", json={"full_name": "Twin", "email": staff.teacher.email.upper()}
    )
    assert taken.status_code == 409
    assert _message(taken) == "An account with this email already exists."
    assert fake_auth.passwords == {}  # no sign-in account was made for it

    for bad in (
        {"full_name": "No Email", "email": "not-an-email"},
        {"full_name": "   ", "email": "blank@attainx-tests.invalid"},
        {"full_name": "Bad Role", "email": "role@attainx-tests.invalid", "role": "OWNER"},
    ):
        assert staff.as_admin.post("/api/v1/admin/users", json=bad).status_code == 422

    fake_auth.fail = True
    email = f"down-{staff.tag}@attainx-tests.invalid"
    down = staff.as_admin.post("/api/v1/admin/users", json={"full_name": "Down", "email": email})
    assert down.status_code == 502
    assert down.json()["error"]["type"] == "AuthProviderError"
    assert "temporary_password" not in down.text
    assert db_session.query(User).filter(User.email == email).count() == 0
    assert _entries(db_session, "admin.user.create") == [] or all(
        e.after["email"] != email for e in _entries(db_session, "admin.user.create")
    )


def test_an_admin_can_be_created_and_users_edited(staff, db_session: Session):
    created = _create(staff, full_name="Second Admin", role="ADMIN")["user"]
    assert created["role"] == "ADMIN"
    assert _only(db_session, "admin.user.create", created["id"]).summary.startswith("Created admin account")

    edited = staff.as_admin.patch(
        f"/api/v1/admin/users/{staff.teacher.id}", json={"full_name": "Tara Renamed", "role": "FACULTY"}
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["full_name"] == "Tara Renamed"
    entry = _only(db_session, "admin.user.update", staff.teacher.id)
    # Only what changed
    assert entry.after == {"full_name": "Tara Renamed"}
    assert entry.summary == f"Updated user {staff.teacher.email}: full_name"

    promoted = staff.as_admin.patch(f"/api/v1/admin/users/{staff.teacher.id}", json={"role": "ADMIN"})
    assert promoted.json()["role"] == "ADMIN"
    # The new admin can use the admin panel straight away
    assert staff.as_teacher.get("/api/v1/admin/users").status_code == 200
    assert staff.as_admin.patch(f"/api/v1/admin/users/{uuid.uuid4()}", json={"role": "ADMIN"}).status_code == 404


# ══════════════════════════════════════════════════════════════════════════════
# 4. Deactivate / reactivate
# ══════════════════════════════════════════════════════════════════════════════

def test_deactivated_user_gets_401_on_every_call_even_with_a_valid_token(
    staff, db_session: Session, fake_auth: FakeAuth
):
    course = make_course(db_session, owner_id=staff.teacher.id, abbreviation="KEEP")
    db_session.commit()
    assert staff.as_teacher.get("/api/v1/me").status_code == 200

    deactivated = staff.as_admin.post(f"/api/v1/admin/users/{staff.teacher.id}/deactivate")
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False
    assert fake_auth.banned == {staff.teacher.id: True}

    # The same token as before, and a brand-new one: both refused
    fresh = {"Authorization": f"Bearer {make_token(staff.teacher.id, email=staff.teacher.email)}"}
    for path in ("/api/v1/me", "/api/v1/courses", f"/api/v1/courses/{course.id}", "/api/v1/dashboard/stats"):
        for response in (staff.as_teacher.get(path), TestClient(app).get(path, headers=fresh)):
            assert response.status_code == 401, f"{path} -> {response.status_code}"
            assert _message(response) == "Not signed in, or the session has expired."
    assert staff.as_teacher.post("/api/v1/me/password-changed").status_code == 401

    entry = _only(db_session, "admin.user.deactivate", staff.teacher.id)
    assert (entry.before, entry.after) == ({"is_active": True}, {"is_active": False})
    assert entry.summary == f"Deactivated user {staff.teacher.email}"
    # Their data stays, and doing it twice is not a second event
    assert db_session.get(Course, course.id).owner_id == staff.teacher.id
    assert staff.as_admin.post(f"/api/v1/admin/users/{staff.teacher.id}/deactivate").status_code == 200
    assert len(_entries(db_session, "admin.user.deactivate", staff.teacher.id)) == 1

    reactivated = staff.as_admin.post(f"/api/v1/admin/users/{staff.teacher.id}/reactivate")
    assert reactivated.status_code == 200 and reactivated.json()["is_active"] is True
    assert fake_auth.banned == {staff.teacher.id: False}
    assert staff.as_teacher.get(f"/api/v1/courses/{course.id}").status_code == 200
    assert _only(db_session, "admin.user.reactivate", staff.teacher.id).summary == (
        f"Reactivated user {staff.teacher.email}"
    )


def test_nothing_changes_when_the_auth_service_fails(staff, db_session: Session, fake_auth: FakeAuth):
    fake_auth.fail = True
    target = staff.teacher.id
    for method, path in (
        ("POST", f"/api/v1/admin/users/{target}/deactivate"),
        ("POST", f"/api/v1/admin/users/{target}/reset-password"),
        ("DELETE", f"/api/v1/admin/users/{target}"),
    ):
        response = staff.as_admin.request(method, path)
        assert response.status_code == 502, f"{method} {path} -> {response.status_code}"
        assert _message(response) == "The sign-in service could not be reached. Please try again."

    db_session.expire_all()
    row = db_session.get(User, target)
    assert (row.is_active, row.must_change_password) == (True, False)
    assert db_session.query(AuditLog).filter(AuditLog.entity_id == target).count() == 0
    assert staff.as_teacher.get("/api/v1/me").status_code == 200


# ══════════════════════════════════════════════════════════════════════════════
# 5. Reset password
# ══════════════════════════════════════════════════════════════════════════════

def test_reset_password_returns_a_new_temp_password_once(staff, db_session: Session, fake_auth: FakeAuth):
    first = staff.as_admin.post(f"/api/v1/admin/users/{staff.teacher.id}/reset-password")
    assert first.status_code == 200, first.text
    password = first.json()["temporary_password"]
    assert len(password) == admin_service.TEMP_PASSWORD_LENGTH
    assert first.json()["user"]["must_change_password"] is True
    assert fake_auth.passwords == {staff.teacher.id: password}

    # The user is told to set their own on their next request
    assert staff.as_teacher.get("/api/v1/me").json()["must_change_password"] is True
    assert staff.as_teacher.post("/api/v1/me/password-changed").json()["must_change_password"] is False

    second = staff.as_admin.post(f"/api/v1/admin/users/{staff.teacher.id}/reset-password").json()
    assert second["temporary_password"] != password
    assert fake_auth.passwords[staff.teacher.id] == second["temporary_password"]

    entries = _entries(db_session, "admin.user.reset_password", staff.teacher.id)
    assert len(entries) == 2
    assert entries[0].summary == f"Reset the password of {staff.teacher.email}"
    assert entries[0].actor_id == staff.admin.id
    logged = json.dumps([[e.summary, e.before, e.after] for e in entries])
    assert password not in logged and second["temporary_password"] not in logged
    assert staff.as_admin.post(f"/api/v1/admin/users/{uuid.uuid4()}/reset-password").status_code == 404


def test_generated_passwords_are_all_different_and_easy_to_read():
    passwords = {admin_service.generate_temporary_password() for _ in range(200)}
    assert len(passwords) == 200
    assert not set("".join(passwords)) & set("0O1lI")


# ══════════════════════════════════════════════════════════════════════════════
# 6. Delete, and transferring courses first
# ══════════════════════════════════════════════════════════════════════════════

def test_delete_is_blocked_while_owning_courses_then_removes_the_account(
    staff, db_session: Session, fake_auth: FakeAuth
):
    one = make_course(db_session, owner_id=staff.teacher.id, abbreviation="D1")
    two = make_course(db_session, owner_id=staff.teacher.id, abbreviation="D2")
    db_session.commit()
    # Something the teacher did, to check their history survives them
    staff.as_teacher.patch(f"/api/v1/courses/{one.id}", json={"department": "Physics"})
    teacher_id, teacher_email = staff.teacher.id, staff.teacher.email

    blocked = staff.as_admin.delete(f"/api/v1/admin/users/{teacher_id}")
    assert blocked.status_code == 409
    assert _message(blocked) == "Transfer their 2 courses first."
    staff.as_admin.post(f"/api/v1/admin/courses/{one.id}/transfer", json={"new_owner_id": str(staff.other.id)})
    assert _message(staff.as_admin.delete(f"/api/v1/admin/users/{teacher_id}")) == "Transfer their 1 course first."
    assert fake_auth.deleted == [] and db_session.get(User, teacher_id) is not None

    staff.as_admin.post(f"/api/v1/admin/courses/{two.id}/transfer", json={"new_owner_id": str(staff.other.id)})
    deleted = staff.as_admin.delete(f"/api/v1/admin/users/{teacher_id}")
    assert deleted.status_code == 204, deleted.text
    assert fake_auth.deleted == [teacher_id]
    db_session.expire_all()
    assert db_session.get(User, teacher_id) is None

    entry = _only(db_session, "admin.user.delete", teacher_id)
    assert entry.actor_id == staff.admin.id
    assert entry.before == {"email": teacher_email, "full_name": staff.teacher.full_name, "role": "FACULTY"}
    assert entry.summary == f"Deleted user {staff.teacher.full_name} ({teacher_email})"
    # What they did is still in the log, under their email
    theirs = _entries(db_session, "course.update", one.id)
    assert len(theirs) == 1
    assert (theirs[0].actor_id, theirs[0].actor_email) == (None, teacher_email)
    assert staff.as_admin.delete(f"/api/v1/admin/users/{teacher_id}").status_code == 404


def test_transfer_changes_the_owner_and_the_old_owner_loses_access(staff, db_session: Session):
    course = make_course(db_session, owner_id=staff.teacher.id, name=f"Moved {staff.tag}", abbreviation="MOV")
    cls = make_class(db_session, course_id=course.id)
    db_session.commit()
    assert staff.as_teacher.get(f"/api/v1/courses/{course.id}").status_code == 200
    assert staff.as_other.get(f"/api/v1/courses/{course.id}").status_code == 404

    moved = staff.as_admin.post(
        f"/api/v1/admin/courses/{course.id}/transfer", json={"new_owner_id": str(staff.other.id)}
    )
    assert moved.status_code == 200, moved.text
    assert (moved.json()["owner_id"], moved.json()["owner_name"]) == (str(staff.other.id), staff.other.full_name)
    assert moved.json()["class_count"] == 1

    # Everything under the course goes with it
    for path in (f"/api/v1/courses/{course.id}", f"/api/v1/classes/{cls.id}", f"/api/v1/classes/{cls.id}/audit"):
        assert staff.as_teacher.get(path).status_code == 404
        assert staff.as_other.get(path).status_code == 200
    assert staff.as_teacher.get("/api/v1/courses").json() == []
    assert [c["id"] for c in staff.as_other.get("/api/v1/courses").json()] == [str(course.id)]

    entry = _only(db_session, "admin.course.transfer", course.id)
    assert (entry.entity_type, entry.course_id, entry.actor_id) == ("course", course.id, staff.admin.id)
    assert entry.before == {"owner_id": str(staff.teacher.id), "owner_email": staff.teacher.email}
    assert entry.after == {"owner_id": str(staff.other.id), "owner_email": staff.other.email}
    assert entry.summary == (
        f"Transferred course MOV from {staff.teacher.full_name} to {staff.other.full_name}"
    )
    # To the owner it already has: nothing happens, nothing is logged
    again = staff.as_admin.post(
        f"/api/v1/admin/courses/{course.id}/transfer", json={"new_owner_id": str(staff.other.id)}
    )
    assert again.status_code == 200
    assert len(_entries(db_session, "admin.course.transfer", course.id)) == 1


def test_transfer_rules_slug_suffix_code_clash_inactive_and_unknown_targets(staff, db_session: Session):
    mine = make_course(db_session, owner_id=staff.teacher.id, code=f"A{staff.tag}", abbreviation="DM")
    theirs = make_course(db_session, owner_id=staff.other.id, code=f"B{staff.tag}", abbreviation="DM")
    same_code = make_course(db_session, owner_id=staff.other.id, code=f"A{staff.tag}", abbreviation="XY")
    db_session.commit()
    assert mine.slug == theirs.slug == "dm"

    def transfer(course, new_owner_id):
        return staff.as_admin.post(
            f"/api/v1/admin/courses/{course.id}/transfer", json={"new_owner_id": str(new_owner_id)}
        )

    # The new owner already has a course with this code
    clash = transfer(mine, staff.other.id)
    assert clash.status_code == 409
    assert _message(clash) == f"{staff.other.full_name} already has a course with code 'A{staff.tag}'."
    db_session.expire_all()
    assert db_session.get(Course, mine.id).owner_id == staff.teacher.id

    # Same slug, different code: the usual -2 suffix
    moved = transfer(theirs, staff.teacher.id)
    assert moved.status_code == 200, moved.text
    assert moved.json()["slug"] == "dm-2"
    assert staff.as_teacher.get("/api/v1/courses/by-slug/dm").json()["id"] == str(mine.id)
    assert staff.as_teacher.get("/api/v1/courses/by-slug/dm-2").json()["id"] == str(theirs.id)

    staff.as_admin.post(f"/api/v1/admin/users/{staff.other.id}/deactivate")
    inactive = transfer(mine, staff.other.id)
    assert inactive.status_code == 409
    assert _message(inactive) == f"{staff.other.full_name} is deactivated and cannot be given a course."
    assert transfer(mine, uuid.uuid4()).status_code == 404
    assert transfer(SimpleNamespace(id=uuid.uuid4()), staff.teacher.id).status_code == 404
    assert staff.as_admin.post(f"/api/v1/admin/courses/{mine.id}/transfer", json={}).status_code == 422
    # An admin may also take a course over, and away from a deactivated owner
    assert transfer(same_code, staff.admin.id).status_code == 200


# ══════════════════════════════════════════════════════════════════════════════
# 7. Never without an admin
# ══════════════════════════════════════════════════════════════════════════════

def test_the_last_active_admin_cannot_be_deactivated_demoted_or_deleted(
    staff, db_session: Session, fake_auth: FakeAuth
):
    me = staff.admin.id
    name = staff.admin.full_name
    refusals = {
        ("POST", f"/api/v1/admin/users/{me}/deactivate", None):
            f"{name} is the last active admin and cannot be deactivated.",
        ("PATCH", f"/api/v1/admin/users/{me}", '{"role": "FACULTY"}'):
            f"{name} is the last active admin. Make someone else an admin first.",
        ("DELETE", f"/api/v1/admin/users/{me}", None):
            f"{name} is the last active admin and cannot be deleted.",
    }
    for (method, path, body), message in refusals.items():
        response = staff.as_admin.request(
            method, path, content=body, headers={"Content-Type": "application/json"} if body else None
        )
        assert response.status_code == 409, f"{method} {path} -> {response.status_code}"
        assert _message(response) == message

    db_session.expire_all()
    row = db_session.get(User, me)
    assert (row.role, row.is_active) == ("ADMIN", True)
    assert fake_auth.banned == {} and fake_auth.deleted == []
    # Renaming yourself is fine
    assert staff.as_admin.patch(f"/api/v1/admin/users/{me}", json={"full_name": "Asha A."}).status_code == 200


def test_an_admin_cannot_deactivate_demote_or_delete_themself_but_another_admin_can(
    staff, client_for, db_session: Session, fake_auth: FakeAuth
):
    second = make_user(db_session, role="ADMIN", full_name=f"Second Admin {staff.tag}")
    db_session.commit()
    as_second = client_for(second)
    me = staff.admin.id

    for method, path, body, message in (
        ("POST", f"/api/v1/admin/users/{me}/deactivate", None, "You cannot deactivate your own account."),
        ("PATCH", f"/api/v1/admin/users/{me}", {"role": "FACULTY"}, "You cannot change your own role."),
        ("DELETE", f"/api/v1/admin/users/{me}", None, "You cannot delete your own account."),
    ):
        response = staff.as_admin.request(method, path, json=body)
        assert response.status_code == 409, f"{method} {path} -> {response.status_code}"
        assert _message(response) == message
    assert fake_auth.banned == {} and fake_auth.deleted == []

    # With two admins, one may demote the other ...
    demoted = as_second.patch(f"/api/v1/admin/users/{me}", json={"role": "FACULTY"})
    assert demoted.status_code == 200 and demoted.json()["role"] == "FACULTY"
    assert staff.as_admin.get("/api/v1/admin/users").status_code == 404
    entry = _only(db_session, "admin.user.update", me)
    assert (entry.before, entry.after, entry.actor_id) == ({"role": "ADMIN"}, {"role": "FACULTY"}, second.id)
    # ... and is then the last one
    assert _message(as_second.post(f"/api/v1/admin/users/{second.id}/deactivate")) == (
        f"{second.full_name} is the last active admin and cannot be deactivated."
    )
    # A deactivated admin does not count as one
    third = make_user(db_session, role="ADMIN", full_name="Third Admin")
    third.is_active = False
    db_session.commit()
    assert as_second.delete(f"/api/v1/admin/users/{second.id}").status_code == 409
    assert as_second.delete(f"/api/v1/admin/users/{third.id}").status_code == 204


# ══════════════════════════════════════════════════════════════════════════════
# 8. Audit: every action, never a password
# ══════════════════════════════════════════════════════════════════════════════

def test_every_admin_action_writes_one_entry_and_no_password_is_ever_logged(
    staff, db_session: Session
):
    course = make_course(db_session, owner_id=staff.teacher.id, abbreviation="AUD")
    db_session.commit()
    created = _create(staff, full_name="Audited Person")
    user_id = created["user"]["id"]
    passwords = [created["temporary_password"]]

    staff.as_admin.patch(f"/api/v1/admin/users/{user_id}", json={"full_name": "Audited P."})
    staff.as_admin.post(f"/api/v1/admin/users/{user_id}/deactivate")
    staff.as_admin.post(f"/api/v1/admin/users/{user_id}/reactivate")
    passwords.append(
        staff.as_admin.post(f"/api/v1/admin/users/{user_id}/reset-password").json()["temporary_password"]
    )
    staff.as_admin.post(f"/api/v1/admin/courses/{course.id}/transfer", json={"new_owner_id": user_id})
    staff.as_admin.post(f"/api/v1/admin/courses/{course.id}/transfer", json={"new_owner_id": str(staff.other.id)})
    assert staff.as_admin.delete(f"/api/v1/admin/users/{user_id}").status_code == 204

    for action in (
        "admin.user.create", "admin.user.update", "admin.user.deactivate", "admin.user.reactivate",
        "admin.user.reset_password", "admin.user.delete",
    ):
        entry = _only(db_session, action, user_id)
        assert (entry.actor_id, entry.actor_email, entry.entity_type) == (
            staff.admin.id, staff.admin.email, "user",
        )
        assert entry.request_id is not None
    assert len(_entries(db_session, "admin.course.transfer", course.id)) == 2

    # The admin reads it all back through the global log, filtered by action
    listed = staff.as_admin.get(
        "/api/v1/audit", params={"action": "admin.user.reset_password", "actor": str(staff.admin.id)}
    ).json()["items"]
    assert [item["entity_id"] for item in listed] == [user_id]

    everything = json.dumps([
        [e.summary, e.before, e.after]
        for e in db_session.query(AuditLog).filter(AuditLog.actor_id == staff.admin.id)
    ])
    for password in passwords:
        assert password not in everything
    assert "password" not in everything.lower().replace("must_change_password", "").replace(
        "reset the password of", ""
    )


# ══════════════════════════════════════════════════════════════════════════════
# 9. Last sign-in
# ══════════════════════════════════════════════════════════════════════════════

def test_last_sign_in_is_copied_from_the_token_at_most_once_an_hour(db_session: Session):
    user = make_user(db_session, full_name="Seen Rarely")
    db_session.commit()
    assert user.last_sign_in_at is None
    client = TestClient(app)
    now = int(time.time())

    def request_with(issued_at: int) -> int:
        token = make_token(user.id, email=user.email, iat=issued_at)
        client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
        db_session.expire_all()
        return int(db_session.get(User, user.id).last_sign_in_at.timestamp())

    assert request_with(now - 7200) == now - 7200          # first request: taken from the token
    assert request_with(now - 7200 + 1800) == now - 7200   # 30 min later: not written again
    assert request_with(now - 7200 + 3599) == now - 7200
    assert request_with(now - 3000) == now - 3000          # over an hour later: refreshed
    assert request_with(now + 600) <= now + 5              # never a time in the future


# ══════════════════════════════════════════════════════════════════════════════
# 10. The Supabase Admin API wrapper itself (requests mocked)
# ══════════════════════════════════════════════════════════════════════════════

class _Response:
    def __init__(self, status_code: int, body=None):
        self.status_code, self._body = status_code, body

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


@pytest.fixture
def real_admin_client(monkeypatch):
    """The real wrapper (the autouse fake undone), talking to a recorded `requests`."""
    monkeypatch.undo()
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co/")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-role-secret")
    calls: list[dict] = []
    answers: list[_Response] = []

    def fake_request(method, url, **kwargs):
        calls.append({"method": method, "url": url, **kwargs})
        return answers.pop(0)

    monkeypatch.setattr(admin_client.requests, "request", fake_request)
    return SimpleNamespace(calls=calls, answers=answers)


def test_admin_client_calls_the_supabase_admin_api_with_the_service_role_key(real_admin_client, caplog):
    new_id, user_id = uuid.uuid4(), uuid.uuid4()
    real_admin_client.answers += [
        _Response(200, {"id": str(new_id)}), _Response(200, {}), _Response(200, {}),
        _Response(200, {}), _Response(200, {}), _Response(404, {"msg": "User not found"}),
    ]
    with caplog.at_level(logging.DEBUG):
        assert admin_client.create_user("a@b.invalid", "Temp#Pass1234", "A B") == new_id
        admin_client.update_password(user_id, "Other#Pass5678")
        admin_client.set_banned(user_id, True)
        admin_client.set_banned(user_id, False)
        admin_client.delete_user(user_id)
        admin_client.delete_user(user_id)  # already gone in Supabase: fine

    base = "https://project.supabase.co/auth/v1/admin/users"
    calls = real_admin_client.calls
    assert [(c["method"], c["url"]) for c in calls] == [
        ("POST", base), ("PUT", f"{base}/{user_id}"), ("PUT", f"{base}/{user_id}"),
        ("PUT", f"{base}/{user_id}"), ("DELETE", f"{base}/{user_id}"), ("DELETE", f"{base}/{user_id}"),
    ]
    assert calls[0]["json"] == {
        "email": "a@b.invalid", "password": "Temp#Pass1234", "email_confirm": True,
        "user_metadata": {"full_name": "A B"},
    }
    assert calls[1]["json"] == {"password": "Other#Pass5678"}
    assert calls[2]["json"] == {"ban_duration": "876000h"}
    assert calls[3]["json"] == {"ban_duration": "none"}
    for call in calls:
        assert call["headers"] == {
            "apikey": "service-role-secret", "Authorization": "Bearer service-role-secret",
        }
        assert call["timeout"] == admin_client.TIMEOUT_SECONDS
    # Neither the key nor a password reaches the logs
    for secret in ("service-role-secret", "Temp#Pass1234", "Other#Pass5678"):
        assert secret not in caplog.text


def test_admin_client_errors_are_user_safe(real_admin_client, monkeypatch, caplog):
    user_id = uuid.uuid4()
    real_admin_client.answers += [
        _Response(422, {"error_code": "email_exists", "msg": "A user with this email address has already been registered"}),
        _Response(500, {"msg": "internal: service-role-secret leaked?"}),
        _Response(404, {"msg": "User not found"}),
        _Response(200, {"unexpected": True}),
    ]
    with pytest.raises(ConflictError) as taken:
        admin_client.create_user("a@b.invalid", "Temp#Pass1234", "A B")
    assert taken.value.message == "An account with this email already exists."
    with pytest.raises(AuthProviderError) as failed, caplog.at_level(logging.DEBUG):
        admin_client.update_password(user_id, "Temp#Pass1234")
    assert failed.value.message == "The sign-in service refused the request. Please try again."
    with pytest.raises(AuthProviderError) as missing:
        admin_client.set_banned(user_id, True)
    assert missing.value.message == "This user has no sign-in account."
    with pytest.raises(AuthProviderError):
        admin_client.create_user("c@d.invalid", "Temp#Pass1234", "C D")  # no id in the answer

    def unreachable(*args, **kwargs):
        raise admin_client.requests.ConnectionError("https://project.supabase.co refused Temp#Pass1234")

    monkeypatch.setattr(admin_client.requests, "request", unreachable)
    with pytest.raises(AuthProviderError) as down:
        admin_client.delete_user(user_id)
    assert down.value.message == "The sign-in service could not be reached. Please try again."

    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
    with pytest.raises(AuthProviderError) as unset:
        admin_client.delete_user(user_id)
    assert "SUPABASE_SERVICE_ROLE_KEY is missing" in unset.value.message
    assert "service-role-secret" not in caplog.text and "Temp#Pass1234" not in caplog.text


# ══════════════════════════════════════════════════════════════════════════════
# 11. Enforced by the backend: temporary passwords and deleted users
# ══════════════════════════════════════════════════════════════════════════════

def _api_routes() -> list[tuple[str, str]]:
    routes = []
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1"):
            path = route.path
            for param in route.param_convertors:
                path = path.replace("{" + param + "}", "x" if param == "slug" else str(uuid.uuid4()))
            routes.extend((method, path) for method in sorted(route.methods))
    return routes


def test_user_with_a_temporary_password_gets_403_everywhere_but_me(
    staff, client_for, db_session: Session
):
    course = make_course(db_session, owner_id=staff.teacher.id, abbreviation="LOCK")
    db_session.commit()
    assert staff.as_teacher.get(f"/api/v1/courses/{course.id}").status_code == 200

    staff.as_admin.post(f"/api/v1/admin/users/{staff.teacher.id}/reset-password")

    # A normal route, their own data included: closed
    for method, path in (
        ("GET", "/api/v1/courses"), ("GET", f"/api/v1/courses/{course.id}"),
        ("PATCH", f"/api/v1/courses/{course.id}"), ("GET", "/api/v1/dashboard/stats"),
        ("POST", "/api/v1/courses"), ("DELETE", f"/api/v1/courses/{course.id}"),
    ):
        response = staff.as_teacher.request(method, path, json={"name": "Changed"})
        assert response.status_code == 403, f"{method} {path} -> {response.status_code}"
        assert response.json() == {
            "error": {"type": "PasswordChangeRequiredError", "message": "Password change required"}
        }
    db_session.expire_all()
    assert db_session.get(Course, course.id).name != "Changed"

    # Every route of the API, whatever it is — except the two they need
    allowed = {("GET", "/api/v1/me"), ("POST", "/api/v1/me/password-changed")}
    for method, path in _api_routes():
        if (method, path) in allowed:
            continue
        status = staff.as_teacher.request(method, path).status_code
        assert status == 403, f"{method} {path} -> {status}"

    me = staff.as_teacher.get("/api/v1/me")
    assert me.status_code == 200 and me.json()["must_change_password"] is True
    done = staff.as_teacher.post("/api/v1/me/password-changed")
    assert done.status_code == 200 and done.json()["must_change_password"] is False
    # Open again
    assert staff.as_teacher.get(f"/api/v1/courses/{course.id}").status_code == 200
    assert staff.as_teacher.get("/api/v1/courses").status_code == 200


def test_a_flagged_admin_is_locked_out_of_the_admin_routes_too(staff, client_for, db_session: Session):
    second = make_user(db_session, role="ADMIN", full_name="Second Admin")
    db_session.commit()
    as_second = client_for(second)
    assert as_second.get("/api/v1/admin/users").status_code == 200

    staff.as_admin.post(f"/api/v1/admin/users/{second.id}/reset-password")
    assert as_second.get("/api/v1/admin/users").status_code == 403
    assert as_second.get("/api/v1/audit").status_code == 403
    as_second.post("/api/v1/me/password-changed")
    assert as_second.get("/api/v1/admin/users").status_code == 200
    # Being deactivated still comes first: 401, not 403
    staff.as_admin.post(f"/api/v1/admin/users/{second.id}/reset-password")
    staff.as_admin.post(f"/api/v1/admin/users/{second.id}/deactivate")
    assert as_second.get("/api/v1/me").status_code == 401


def test_a_deleted_users_still_valid_token_gets_401_and_no_row_is_recreated(
    staff, db_session: Session
):
    from models import DeletedUser

    teacher_id, email = staff.teacher.id, staff.teacher.email
    assert staff.as_teacher.get("/api/v1/me").status_code == 200

    assert staff.as_admin.delete(f"/api/v1/admin/users/{teacher_id}").status_code == 204
    db_session.expire_all()
    remembered = db_session.get(DeletedUser, teacher_id)
    assert remembered is not None and remembered.email == email and remembered.deleted_at is not None

    # The token they already had, and a new one for the same subject: both refused
    fresh = {"Authorization": f"Bearer {make_token(teacher_id, email=email, full_name='Back Again')}"}
    for path in ("/api/v1/me", "/api/v1/courses", "/api/v1/dashboard/stats"):
        for response in (staff.as_teacher.get(path), TestClient(app).get(path, headers=fresh)):
            assert response.status_code == 401, f"{path} -> {response.status_code}"
            assert _message(response) == "Not signed in, or the session has expired."
    assert staff.as_teacher.post("/api/v1/me/password-changed").status_code == 401

    db_session.expire_all()
    assert db_session.get(User, teacher_id) is None
    assert db_session.query(User).filter(User.email == email).count() == 0
    assert [u["id"] for u in staff.as_admin.get("/api/v1/admin/users", params={"search": email}).json()] == []

    # Someone who simply never signed in before is still created on first request
    newcomer = uuid.uuid4()
    token = make_token(newcomer, email=f"new-{newcomer.hex[:8]}@attainx-tests.invalid")
    assert TestClient(app).get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert db_session.get(User, newcomer) is not None
    # And the same email can be given a new account (a new id) by an admin
    again = staff.as_admin.post("/api/v1/admin/users", json={"full_name": "Tara Returns", "email": email})
    assert again.status_code == 201 and again.json()["user"]["id"] != str(teacher_id)
