"""AuditLog — who changed what, and when (T1.5).

One row per write: creating, editing or deleting a course, class or
assessment; uploading or replacing a course policy, question paper or
marks sheet; verifying / reopening; generating attainment; downloading a
report. Written by `services/audit.record` in the SAME transaction as the
change, so a change and its entry are saved or rolled back together.

Append-only: a database trigger (migration c3f8a1d6e925) rejects UPDATE
and DELETE on this table. TRUNCATE (scripts/reset_data.py) is not a row
operation and stays allowed.

Entries outlive what they describe:
  * `course_id` / `class_id` / `entity_id` are plain UUIDs with NO foreign
    key, so deleting a course or class leaves its history in place.
  * `actor_email` is copied at write time; `actor_id` is the only foreign
    key and is set to NULL if the user row is ever removed (the trigger
    allows exactly that one update). NULL also means "the system".

`before` / `after` hold changed fields for simple edits, and counts and
ids for bulk data — never mark sheets or student names.
"""

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func

from database import Base
from models.base import UUIDPKMixin


class AuditLog(Base, UUIDPKMixin):
    __tablename__ = "audit_log"

    occurred_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actor_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_email = Column(String, nullable=True)
    # e.g. 'course.create', 'cp.replace', 'marks.upload' (services/audit.py)
    action = Column(String, nullable=False)
    # 'course' | 'class' | 'assessment' | 'course_policy'
    entity_type = Column(String, nullable=False)
    entity_id = Column(UUID(as_uuid=True), nullable=True)
    course_id = Column(UUID(as_uuid=True), nullable=True)
    class_id = Column(UUID(as_uuid=True), nullable=True)
    before = Column(JSONB, nullable=True)
    after = Column(JSONB, nullable=True)
    summary = Column(Text, nullable=False)
    # The HTTP request that made the change (X-Request-ID); NULL for the worker
    request_id = Column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        Index("ix_audit_log_class_occurred", "class_id", occurred_at.desc()),
        Index("ix_audit_log_entity", "entity_type", "entity_id"),
        Index("ix_audit_log_actor", "actor_id"),
    )
