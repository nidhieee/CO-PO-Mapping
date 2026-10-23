from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class JobAccepted(BaseModel):
    """Answer of an upload that was queued (HTTP 202)."""

    job_id: UUID


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    # "cp_extract" | "qp_extract"
    kind: str
    # "queued" | "running" | "succeeded" | "failed"
    status: str
    class_id: Optional[UUID] = None
    assessment_id: Optional[UUID] = None
    replace: bool = False
    # "add_set": another set (A / B) of the question paper (M2.5); null otherwise
    mode: Optional[str] = None
    original_filename: str
    # The step running now; `steps` lists every step of this kind in order.
    # Steps before `step_index` are done; on success step_index == steps_total.
    step: Optional[str] = None
    step_index: int = 0
    steps_total: int = 0
    steps: list[str] = []
    # User-safe text, set when status is "failed"
    error: Optional[str] = None
    # What was saved, set when status is "succeeded"
    result: Optional[dict[str, Any]] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    # A dismissed failure is no longer shown (T2.5)
    dismissed_at: Optional[datetime] = None
    # Seconds since the upload (until it finished, once it has): the server's
    # own clock, so the UI's timer does not depend on the browser's
    elapsed_seconds: int = 0
