"""Audit log (T1.5): one helper that writes an entry, and the reads.

`record(...)` is called by every service function that changes something,
in the SAME transaction as the change (it only adds and flushes — the
caller commits). So an entry exists exactly when its change was saved.

What goes into `before` / `after`:
  * simple edits   -> only the fields that changed (see `changes`)
  * bulk data      -> counts and ids (course policy contents, questions,
                      marks). Never a mark sheet, never a student name.

Entries are append-only (a database trigger rejects UPDATE / DELETE) and
carry no foreign key to the course / class / entity they describe, so
they survive its deletion.
"""

import contextvars
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, AuditLog, Class, Course, CoursePolicy, User
from services import access
from services.errors import NotFoundError

# Set per HTTP request by the middleware in main.py; None in the worker
request_id_var: contextvars.ContextVar[Optional[UUID]] = contextvars.ContextVar(
    "request_id", default=None
)

ENTITY_COURSE = "course"
ENTITY_CLASS = "class"
ENTITY_ASSESSMENT = "assessment"
ENTITY_COURSE_POLICY = "course_policy"
ENTITY_USER = "user"

_ENTITY_TYPES = {
    Course: ENTITY_COURSE,
    Class: ENTITY_CLASS,
    Assessment: ENTITY_ASSESSMENT,
    CoursePolicy: ENTITY_COURSE_POLICY,
    User: ENTITY_USER,
}

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def new_request_id() -> UUID:
    return uuid.uuid4()


# ── Writing ─────────────────────────────────────────────────────────────────

def changes(obj: Any, fields: dict) -> tuple[dict, dict]:
    """(before, after) holding only the fields of `fields` whose value
    differs from what `obj` has now. Call it BEFORE applying the update."""
    before, after = {}, {}
    for key, new_value in fields.items():
        old_value = getattr(obj, key, None)
        if old_value != new_value:
            before[key] = old_value
            after[key] = new_value
    return before, after


def counts_text(counts: dict, labels: dict[str, str]) -> str:
    """"5 assessments, 120 student marks" from {"assessments": 5, ...};
    zero counts are left out. `labels` maps a key to its plural noun."""
    parts = []
    for key, plural in labels.items():
        number = counts.get(key) or 0
        if number:
            noun = plural[:-1] if number == 1 and plural.endswith("s") else plural
            parts.append(f"{number} {noun}")
    return ", ".join(parts)


def record(
    db: Session,
    user: Optional[User],
    action: str,
    entity: Any,
    *,
    before: Optional[dict] = None,
    after: Optional[dict] = None,
    summary: str,
    course_id: Optional[UUID] = None,
    class_id: Optional[UUID] = None,
) -> AuditLog:
    """Adds one audit entry to the current transaction.

    `user` is who did it (None = the system). `entity` is the Course,
    Class, Assessment, CoursePolicy or User the action is about; its course
    and class are worked out from it unless given. Flushes only.
    """
    entity_type = next(
        (name for model, name in _ENTITY_TYPES.items() if isinstance(entity, model)), None
    )
    if entity_type is None:
        raise TypeError(f"Cannot audit a {type(entity).__name__}")

    if entity_type == ENTITY_COURSE:
        course_id = course_id or entity.id
    elif entity_type == ENTITY_CLASS:
        class_id = class_id or entity.id
        course_id = course_id or entity.course_id
    elif entity_type in (ENTITY_ASSESSMENT, ENTITY_COURSE_POLICY):
        class_id = class_id or entity.class_id
    # a user (admin.user.*) belongs to no course or class
    if course_id is None and class_id is not None:
        course_id = db.scalar(select(Class.course_id).where(Class.id == class_id))

    entry = AuditLog(
        # The clock, not the transaction's start time: entries of one
        # transaction stay in the order they happened
        occurred_at=datetime.now(timezone.utc),
        actor_id=getattr(user, "id", None),
        actor_email=getattr(user, "email", None),
        action=action,
        entity_type=entity_type,
        entity_id=entity.id,
        course_id=course_id,
        class_id=class_id,
        before=jsonable_encoder(before) if before else None,
        after=jsonable_encoder(after) if after else None,
        summary=summary,
        request_id=request_id_var.get(),
    )
    db.add(entry)
    db.flush()
    return entry


# ── Reading ─────────────────────────────────────────────────────────────────

def _page(db: Session, query, *, limit: int, before: Optional[datetime]) -> tuple[list[AuditLog], Optional[datetime]]:
    """Newest first. Returns (entries, the `before` value of the next page or None)."""
    limit = max(1, min(limit, MAX_PAGE_SIZE))
    if before is not None:
        query = query.where(AuditLog.occurred_at < before)
    rows = list(db.scalars(
        query.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc()).limit(limit + 1)
    ))
    entries = rows[:limit]
    next_before = entries[-1].occurred_at if len(rows) > limit else None

    # Who did it, by name, for those who still exist
    actor_ids = {e.actor_id for e in entries if e.actor_id is not None}
    names = dict(
        db.execute(select(User.id, User.full_name).where(User.id.in_(actor_ids))).all()
    ) if actor_ids else {}
    for entry in entries:
        entry.actor_name = (
            names.get(entry.actor_id) or entry.actor_email
            or ("System" if entry.actor_id is None else None)
        )
    return entries, next_before


def list_for_class(
    db: Session, user: User, class_id: UUID, *,
    limit: int = DEFAULT_PAGE_SIZE, before: Optional[datetime] = None,
):
    """Everything that happened in a class: the class itself, its course
    policy and its assessments. Owner or admin; anyone else 404."""
    if db.get(Class, class_id) is None or not access.can_access_class(db, user, class_id):
        raise NotFoundError(f"Class {class_id} not found.")
    return _page(
        db, select(AuditLog).where(AuditLog.class_id == class_id), limit=limit, before=before
    )


def list_for_assessment(
    db: Session, user: User, assessment_id: UUID, *,
    limit: int = DEFAULT_PAGE_SIZE, before: Optional[datetime] = None,
):
    """Everything that happened to one assessment. Owner or admin; anyone else 404."""
    if db.get(Assessment, assessment_id) is None or not access.can_access_assessment(
        db, user, assessment_id
    ):
        raise NotFoundError(f"Assessment {assessment_id} not found.")
    query = select(AuditLog).where(
        AuditLog.entity_type == ENTITY_ASSESSMENT, AuditLog.entity_id == assessment_id
    )
    return _page(db, query, limit=limit, before=before)


def list_all(
    db: Session, user: User, *,
    actor: Optional[UUID] = None,
    action: Optional[str] = None,
    course: Optional[UUID] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = DEFAULT_PAGE_SIZE,
    before: Optional[datetime] = None,
):
    """The whole log, for admins (anyone else 404). Includes entries of
    courses and classes that no longer exist."""
    if not access.is_admin(user):
        raise NotFoundError("Not found.")
    query = select(AuditLog)
    if actor is not None:
        query = query.where(AuditLog.actor_id == actor)
    if action:
        query = query.where(AuditLog.action == action)
    if course is not None:
        query = query.where(AuditLog.course_id == course)
    if date_from is not None:
        query = query.where(AuditLog.occurred_at >= date_from)
    if date_to is not None:
        query = query.where(AuditLog.occurred_at <= date_to)
    return _page(db, query, limit=limit, before=before)
