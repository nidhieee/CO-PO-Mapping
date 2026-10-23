"""Job — one background extraction of an uploaded file (T1.3).

A Course Policy or Question Paper upload no longer extracts inside the
HTTP request. The request validates, saves the file to a temp folder and
inserts a `queued` row here; the worker (`python -m worker`) claims the
oldest queued row, runs the extraction, saves the result with the same
persist / replace rules as before, and marks the row `succeeded` or
`failed`.

  kind     'cp_extract' (target: class_id) | 'qp_extract' (target: assessment_id;
           class_id is the assessment's class)
  status   'queued' -> 'running' -> 'succeeded' | 'failed'
  step / step_index / steps_total   live progress while running
  error    user-safe text, set when failed
  result   what was saved (ids, warnings, auto-created assessments)
  attempts how many times a worker has claimed it (a stale job is re-queued once)
  heartbeat_at   refreshed while running; no heartbeat for 10 minutes = stale
  dismissed_at   a failed job the teacher dismissed (T2.5); until then the
                 "active job" endpoints keep returning the failure

The uploaded file itself lives only in the temp folder (`temp_file_path`)
until the job finishes; originals are not kept (T1.4 dropped).

At most one queued/running job per class (CP) and per assessment (QP),
enforced by the two partial unique indexes below.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from database import Base
from models.base import CreatedAtMixin, UUIDPKMixin

KIND_CP_EXTRACT = "cp_extract"
KIND_QP_EXTRACT = "qp_extract"

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"
ACTIVE_STATUSES = (STATUS_QUEUED, STATUS_RUNNING)


class Job(Base, UUIDPKMixin, CreatedAtMixin):
    __tablename__ = "jobs"

    kind = Column(String, nullable=False)
    status = Column(String, nullable=False, default=STATUS_QUEUED, server_default=STATUS_QUEUED)
    # Who uploaded the file; the worker saves the result as this user
    owner_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # Deleting the class / assessment removes its jobs with it
    class_id = Column(
        UUID(as_uuid=True), ForeignKey("classes.id", ondelete="CASCADE"), nullable=True
    )
    assessment_id = Column(
        UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=True
    )
    replace = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    # A qp_extract job's mode (M2.5): NULL = the question paper (first upload
    # or replace); "add_set" = another set (A / B) of it, saved to qp_sets only
    mode = Column(String, nullable=True)
    temp_file_path = Column(String, nullable=True)
    original_filename = Column(String, nullable=False)

    step = Column(Text, nullable=True)
    steps_total = Column(Integer, nullable=False, default=0, server_default="0")
    step_index = Column(Integer, nullable=False, default=0, server_default="0")
    error = Column(Text, nullable=True)
    result = Column(JSONB, nullable=True)
    attempts = Column(Integer, nullable=False, default=0, server_default="0")

    heartbeat_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    # A failed job stays visible (class page, workspace) until dismissed (T2.5)
    dismissed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("kind IN ('cp_extract', 'qp_extract')", name="ck_jobs_kind"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')", name="ck_jobs_status"
        ),
        # The worker's "oldest queued job" lookup
        Index("ix_jobs_status_created_at", "status", "created_at"),
        Index("ix_jobs_owner_id", "owner_id"),
        Index(
            "uq_jobs_active_cp_per_class", "class_id", unique=True,
            postgresql_where=text("kind = 'cp_extract' AND status IN ('queued', 'running')"),
        ),
        Index(
            "uq_jobs_active_qp_per_assessment", "assessment_id", unique=True,
            postgresql_where=text("kind = 'qp_extract' AND status IN ('queued', 'running')"),
        ),
    )
