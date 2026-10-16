"""The admin panel (T1.6): managing users and course ownership.

Every function here is for an ADMIN: the routes run behind `require_admin`
(anyone else gets 404, like everything outside a user's scope).

Sign-in accounts live in Supabase Auth, so creating, banning, deleting a
user and setting a password go through auth/admin_client.py first, and the
`users` row follows in the caller's transaction. A new or reset password
is a generated temporary one: it is returned to the admin once, never
stored, never logged and never written to the audit log, and the user must
replace it on first sign-in (`must_change_password`).

Two things an admin cannot do, so the app can never be left without one:
change their own role / deactivate / delete themself, and deactivate,
demote or delete the last active admin.

Every action writes an audit entry. Like every service, these functions
flush only — the route commits.
"""

import secrets
from typing import Optional
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import admin_client
from models import Course, DeletedUser, User
from models.user import ROLE_ADMIN, ROLE_FACULTY
from services import access, audit, stats_service
from services.errors import ConflictError, NotFoundError

ROLES = (ROLE_ADMIN, ROLE_FACULTY)

# No look-alikes (0/O, 1/l/I): the password is read out or typed by hand once
_PASSWORD_LETTERS = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ"
_PASSWORD_DIGITS = "23456789"
_PASSWORD_SYMBOLS = "#$%&*+-=?@"
TEMP_PASSWORD_LENGTH = 14


def require_admin(user: User) -> None:
    if not access.is_admin(user):
        raise NotFoundError("Not found.")


def generate_temporary_password() -> str:
    """14 random characters with at least one lower-case letter, upper-case
    letter, digit and symbol."""
    alphabet = _PASSWORD_LETTERS + _PASSWORD_DIGITS + _PASSWORD_SYMBOLS
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(TEMP_PASSWORD_LENGTH))
        if (
            any(c.islower() for c in password) and any(c.isupper() for c in password)
            and any(c in _PASSWORD_DIGITS for c in password)
            and any(c in _PASSWORD_SYMBOLS for c in password)
        ):
            return password


# ── Reading ─────────────────────────────────────────────────────────────────

def _annotate_courses_owned(db: Session, users: list[User]) -> None:
    owned = dict(
        db.execute(
            select(Course.owner_id, func.count(Course.id))
            .where(Course.owner_id.in_([u.id for u in users]))
            .group_by(Course.owner_id)
        ).all()
    ) if users else {}
    for user in users:
        user.courses_owned = owned.get(user.id, 0)


def list_users(
    db: Session, *, search: Optional[str] = None, role: Optional[str] = None,
    status: Optional[str] = None,
) -> list[User]:
    """Every user, by name. `search` matches name or email; `status` is
    'active' or 'inactive'."""
    query = select(User)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
    if role:
        query = query.where(User.role == role)
    if status == "active":
        query = query.where(User.is_active.is_(True))
    elif status == "inactive":
        query = query.where(User.is_active.is_(False))
    users = list(db.scalars(query.order_by(func.lower(User.full_name), User.email)))
    _annotate_courses_owned(db, users)
    return users


def get_user(db: Session, user_id: UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError(f"User {user_id} not found.")
    _annotate_courses_owned(db, [user])
    return user


def list_courses(db: Session) -> list[Course]:
    """Every course of every owner, with its owner and class counts."""
    courses = list(db.scalars(select(Course).order_by(func.lower(Course.name), Course.code)))
    stats_service.annotate_courses(db, courses)
    _annotate_owner(db, courses)
    return courses


def _annotate_owner(db: Session, courses: list[Course]) -> None:
    owner_ids = {c.owner_id for c in courses if c.owner_id is not None}
    owners = {
        u.id: u for u in db.scalars(select(User).where(User.id.in_(owner_ids)))
    } if owner_ids else {}
    for course in courses:
        owner = owners.get(course.owner_id)
        course.owner_name = owner.full_name if owner else None
        course.owner_email = owner.email if owner else None


# ── The "never without an admin" rules ──────────────────────────────────────

def _guard(db: Session, admin: User, target: User, *, own: str, last: str) -> None:
    """Refuses an action that takes admin rights away from `target` (or
    takes the account away altogether) when the target is the last active
    admin, or the admin themself. `own` / `last` are the messages."""
    if target.role == ROLE_ADMIN and target.is_active:
        other_admins = db.scalar(
            select(func.count(User.id)).where(
                User.role == ROLE_ADMIN, User.is_active.is_(True), User.id != target.id
            )
        ) or 0
        if other_admins == 0:
            raise ConflictError(last)
    if target.id == admin.id:
        raise ConflictError(own)


# ── Users ───────────────────────────────────────────────────────────────────

def create_user(
    db: Session, admin: User, *, full_name: str, email: str, role: str = ROLE_FACULTY
) -> tuple[User, str]:
    """Creates the sign-in account and its `users` row. Returns the user
    and the temporary password — the only time it is ever available."""
    email = email.strip().lower()
    full_name = full_name.strip()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ConflictError(admin_client.EMAIL_TAKEN_MESSAGE)

    password = generate_temporary_password()
    auth_id = admin_client.create_user(email, password, full_name)

    user = User(
        id=auth_id, email=email, full_name=full_name, role=role,
        is_active=True, must_change_password=True,
    )
    try:
        with db.begin_nested():
            db.add(user)
            db.flush()
    except IntegrityError as exc:
        # Do not leave a sign-in account behind that has no user row
        admin_client.delete_user(auth_id)
        raise ConflictError(admin_client.EMAIL_TAKEN_MESSAGE) from exc

    audit.record(
        db, admin, "admin.user.create", user,
        after={"email": email, "full_name": full_name, "role": role},
        summary=f"Created {role.lower()} account {full_name} ({email})",
    )
    user.courses_owned = 0
    return user, password


def update_user(
    db: Session, admin: User, user_id: UUID, *,
    full_name: Optional[str] = None, role: Optional[str] = None,
) -> User:
    user = get_user(db, user_id)
    fields = {}
    if full_name is not None:
        fields["full_name"] = full_name.strip()
    if role is not None:
        fields["role"] = role
    if user.role == ROLE_ADMIN and fields.get("role", ROLE_ADMIN) != ROLE_ADMIN:
        _guard(
            db, admin, user,
            own="You cannot change your own role.",
            last=f"{user.full_name} is the last active admin. Make someone else an admin first.",
        )

    before, after = audit.changes(user, fields)
    for key, value in fields.items():
        setattr(user, key, value)
    db.flush()
    if after:
        audit.record(
            db, admin, "admin.user.update", user, before=before, after=after,
            summary=f"Updated user {user.email}: {', '.join(after)}",
        )
    return user


def set_active(db: Session, admin: User, user_id: UUID, active: bool) -> User:
    """Deactivates or reactivates a user: banned / unbanned in Supabase, and
    refused by this API (401) while inactive, even with a valid token."""
    user = get_user(db, user_id)
    if not active:
        _guard(
            db, admin, user,
            own="You cannot deactivate your own account.",
            last=f"{user.full_name} is the last active admin and cannot be deactivated.",
        )
    if user.is_active == active:
        return user

    admin_client.set_banned(user.id, banned=not active)
    user.is_active = active
    db.flush()
    audit.record(
        db, admin, "admin.user.reactivate" if active else "admin.user.deactivate", user,
        before={"is_active": not active}, after={"is_active": active},
        summary=f"{'Reactivated' if active else 'Deactivated'} user {user.email}",
    )
    return user


def reset_password(db: Session, admin: User, user_id: UUID) -> tuple[User, str]:
    """Gives the user a new temporary password (returned once) that they
    must change when they next sign in."""
    user = get_user(db, user_id)
    password = generate_temporary_password()
    admin_client.update_password(user.id, password)
    user.must_change_password = True
    db.flush()
    audit.record(
        db, admin, "admin.user.reset_password", user,
        after={"must_change_password": True},
        summary=f"Reset the password of {user.email}",
    )
    return user, password


def delete_user(db: Session, admin: User, user_id: UUID) -> None:
    """Deletes the sign-in account and the `users` row, and remembers the
    id in `deleted_users`. Only for someone who owns no courses. Their
    audit entries stay, with the email."""
    user = get_user(db, user_id)
    _guard(
        db, admin, user,
        own="You cannot delete your own account.",
        last=f"{user.full_name} is the last active admin and cannot be deleted.",
    )
    if user.courses_owned:
        courses = f"{user.courses_owned} course{'' if user.courses_owned == 1 else 's'}"
        raise ConflictError(f"Transfer their {courses} first.")

    audit.record(
        db, admin, "admin.user.delete", user,
        before={"email": user.email, "full_name": user.full_name, "role": user.role},
        summary=f"Deleted user {user.full_name} ({user.email})",
    )
    admin_client.delete_user(user.id)
    # Their token may outlive the account by up to an hour: this row is why
    # it is refused, and why a request with it cannot recreate the user
    db.add(DeletedUser(user_id=user.id, email=user.email))
    db.delete(user)
    db.flush()


# ── Courses ─────────────────────────────────────────────────────────────────

def transfer_course(db: Session, admin: User, course_id: UUID, new_owner_id: UUID) -> Course:
    """Hands a course (and everything under it) to another active user.
    The slug gets the usual -2 suffix if the new owner already uses it
    (models/slugs.py); the same course code twice is refused."""
    course = db.get(Course, course_id)
    if course is None:
        raise NotFoundError(f"Course {course_id} not found.")
    new_owner = db.get(User, new_owner_id)
    if new_owner is None:
        raise NotFoundError(f"User {new_owner_id} not found.")
    if not new_owner.is_active:
        raise ConflictError(f"{new_owner.full_name} is deactivated and cannot be given a course.")

    old_owner = db.get(User, course.owner_id) if course.owner_id else None
    if old_owner is None or old_owner.id != new_owner.id:
        clash = db.scalar(
            select(Course.id).where(Course.owner_id == new_owner.id, Course.code == course.code)
        )
        if clash is not None:
            raise ConflictError(
                f"{new_owner.full_name} already has a course with code '{course.code}'."
            )
        course.owner_id = new_owner.id
        try:
            with db.begin_nested():
                db.flush()
        except IntegrityError as exc:
            raise ConflictError("The new owner already has a course like this one.") from exc
        audit.record(
            db, admin, "admin.course.transfer", course,
            before={
                "owner_id": old_owner.id if old_owner else None,
                "owner_email": old_owner.email if old_owner else None,
            },
            after={"owner_id": new_owner.id, "owner_email": new_owner.email},
            summary=(
                f"Transferred course {course.abbreviation} from "
                f"{old_owner.full_name if old_owner else 'no owner'} to {new_owner.full_name}"
            ),
        )

    annotate_course(db, course)
    return course


def annotate_course(db: Session, course: Course) -> None:
    """Sets the owner and class-count fields AdminCourseRead exposes."""
    stats_service.annotate_courses(db, [course])
    _annotate_owner(db, [course])
