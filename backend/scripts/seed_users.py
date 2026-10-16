"""Dev seed users (T1.1, FEAT-02). DEVELOPMENT ONLY.

Creates the five test accounts below in Supabase Auth (through the Admin
API, with SUPABASE_SERVICE_ROLE_KEY) and their matching rows in `users`,
then gives every course that has no owner to Admin User.

All five share one password, read from DEV_SEED_PASSWORD — it is never
written in this file. Safe to run again: existing accounts are kept (their
password and name are reset to the seed values) and nothing is duplicated.

Refuses to run when ENV=production.

    cd backend
    python scripts/seed_users.py

Needs in the root .env: DATABASE_URL, SUPABASE_URL,
SUPABASE_SERVICE_ROLE_KEY, DEV_SEED_PASSWORD.
"""

import sys
from pathlib import Path
from uuid import UUID

import requests

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from sqlalchemy import select, update  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from config import get_env, get_supabase_url, load_root_env  # noqa: E402

load_root_env()  # the single root .env; real environment variables win

SEED_USERS = [
    ("Admin User", "admin@attainx.test", "ADMIN"),
    ("Priya Sharma", "priya@attainx.test", "FACULTY"),
    ("Rahul Mehta", "rahul.faculty@attainx.test", "FACULTY"),
    ("Ananya Iyer", "ananya.faculty@attainx.test", "FACULTY"),
    ("Karan Desai", "karan.faculty@attainx.test", "FACULTY"),
]
MIN_PASSWORD_LENGTH = 8
TIMEOUT_SECONDS = 20


def _fail(message: str) -> None:
    print(f"ERROR: {message}")
    sys.exit(1)


class SupabaseAdmin:
    """The few Supabase Auth Admin API calls this script needs."""

    def __init__(self, supabase_url: str, service_role_key: str):
        self.base = f"{supabase_url}/auth/v1/admin"
        self.headers = {"apikey": service_role_key, "Authorization": f"Bearer {service_role_key}"}

    def _call(self, method: str, path: str, **kwargs) -> dict:
        response = requests.request(
            method, f"{self.base}{path}", headers=self.headers, timeout=TIMEOUT_SECONDS, **kwargs
        )
        if response.status_code >= 400:
            # The body never contains the key or the password
            _fail(f"Supabase Admin API {method} {path} -> {response.status_code}: {response.text[:300]}")
        return response.json()

    def users_by_email(self) -> dict[str, str]:
        """{email: auth user id} for every auth user of the project."""
        found: dict[str, str] = {}
        page = 1
        while True:
            users = self._call("GET", "/users", params={"page": page, "per_page": 200}).get("users", [])
            for user in users:
                if user.get("email"):
                    found[user["email"].lower()] = user["id"]
            if len(users) < 200:
                return found
            page += 1

    def create(self, email: str, password: str, full_name: str) -> str:
        body = {
            "email": email, "password": password, "email_confirm": True,
            "user_metadata": {"full_name": full_name},
        }
        return self._call("POST", "/users", json=body)["id"]

    def reset(self, user_id: str, password: str, full_name: str) -> None:
        body = {"password": password, "email_confirm": True, "user_metadata": {"full_name": full_name}}
        self._call("PUT", f"/users/{user_id}", json=body)


def _upsert_user(db: Session, user_id: UUID, email: str, full_name: str, role: str) -> None:
    from models import Course, User

    # The same email under an older auth id (the auth user was deleted and
    # re-created): move its courses over and drop the stale row.
    stale = db.scalar(select(User).where(User.email == email, User.id != user_id))
    if stale is not None:
        stale.email = f"replaced-{stale.id}@attainx.invalid"  # frees the unique email
        db.flush()
    user = db.get(User, user_id)
    if user is None:
        db.add(User(id=user_id, email=email, full_name=full_name, role=role))
    else:
        user.email, user.full_name, user.role = email, full_name, role
    db.flush()
    if stale is not None:
        db.execute(update(Course).where(Course.owner_id == stale.id).values(owner_id=user_id))
        db.delete(stale)
    db.flush()


def _assign_ownerless_courses(db: Session, admin_id: UUID) -> tuple[int, list[str]]:
    """Gives every course without an owner to the admin, one at a time so a
    clash (the admin already has a course with that code) skips only that course."""
    from models import Course

    assigned, skipped = 0, []
    for course in list(db.scalars(select(Course).where(Course.owner_id.is_(None)))):
        try:
            with db.begin_nested():
                course.owner_id = admin_id  # models/slugs.py keeps the slug unique for the new owner
                db.flush()
            assigned += 1
        except IntegrityError:
            db.refresh(course)
            skipped.append(f"{course.code} ({course.name})")
    return assigned, skipped


def main() -> None:
    if get_env("ENV").lower() in ("production", "prod"):
        _fail("ENV=production: this script creates test accounts and must never run in production.")

    supabase_url = get_supabase_url()
    service_role_key = get_env("SUPABASE_SERVICE_ROLE_KEY")
    password = get_env("DEV_SEED_PASSWORD")
    missing = [
        name for name, value in [
            ("SUPABASE_URL", supabase_url),
            ("SUPABASE_SERVICE_ROLE_KEY", service_role_key),
            ("DEV_SEED_PASSWORD", password),
        ] if not value
    ]
    if missing:
        _fail(f"Set {', '.join(missing)} in the root .env first.")
    if len(password) < MIN_PASSWORD_LENGTH:
        _fail(f"DEV_SEED_PASSWORD must be at least {MIN_PASSWORD_LENGTH} characters.")

    print(f"Supabase project : {supabase_url}")
    admin_api = SupabaseAdmin(supabase_url, service_role_key)
    existing = admin_api.users_by_email()

    from database import SessionLocal

    with SessionLocal() as db:
        admin_id = None
        for full_name, email, role in SEED_USERS:
            auth_id = existing.get(email)
            if auth_id is None:
                auth_id = admin_api.create(email, password, full_name)
                action = "created"
            else:
                admin_api.reset(auth_id, password, full_name)
                action = "already existed (password and name reset)"
            _upsert_user(db, UUID(auth_id), email, full_name, role)
            if role == "ADMIN":
                admin_id = UUID(auth_id)
            print(f"  {role:<8} {full_name:<14} {email:<28} {action}")

        assigned, skipped = _assign_ownerless_courses(db, admin_id)
        db.commit()

    print(f"Courses without an owner given to Admin User: {assigned}")
    for item in skipped:
        print(f"  skipped (Admin User already has this course code): {item}")
    print("Done. Sign in with any of the emails above and the DEV_SEED_PASSWORD password.")


if __name__ == "__main__":
    main()
