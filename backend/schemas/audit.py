from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AuditEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    occurred_at: datetime
    # Who did it; null actor_id = the system, or a user who no longer exists
    actor_id: Optional[UUID] = None
    actor_email: Optional[str] = None
    # Their name if they still exist, else the email copied at the time
    actor_name: Optional[str] = None
    # e.g. "course.create", "cp.replace", "marks.upload"
    action: str
    # "course" | "class" | "assessment" | "course_policy"
    entity_type: str
    entity_id: Optional[UUID] = None
    course_id: Optional[UUID] = None
    class_id: Optional[UUID] = None
    # Changed fields for edits; counts and ids for bulk data
    before: Optional[dict[str, Any]] = None
    after: Optional[dict[str, Any]] = None
    summary: str
    request_id: Optional[UUID] = None


class AuditPage(BaseModel):
    """Newest first. `next_before` is the `before` value of the next page,
    or null when there is nothing older."""

    items: list[AuditEntryRead]
    next_before: Optional[datetime] = None
