"""Document — metadata/reference for an uploaded or generated file.

The binary file itself is never stored in PostgreSQL. `storage_path` is a
placeholder for the eventual Supabase Storage location; Storage
integration itself is not implemented by this task.

document_type is a plain string (not a Postgres ENUM), so new document
types can be added later without a migration. Known values today:
COURSE_POLICY, QUESTION_PAPER, MARKS, REPORT.
"""

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base
from models.base import UUIDPKMixin


class Document(Base, UUIDPKMixin):
    __tablename__ = "documents"

    # Nullable + ON DELETE SET NULL: a document's metadata (filename, hash,
    # upload record) is worth keeping even if the Class it was uploaded
    # against is later removed — it isn't owned exclusively by the Class the
    # way academic records (COs, marks, attainment) are.
    class_id = Column(
        UUID(as_uuid=True), ForeignKey("classes.id", ondelete="SET NULL"), nullable=True
    )
    document_type = Column(String, nullable=False)
    file_name = Column(String, nullable=False)
    storage_path = Column(String, nullable=True)
    mime_type = Column(String, nullable=True)
    file_size = Column(BigInteger, nullable=True)
    sha256_hash = Column(String, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    class_ = relationship("Class", back_populates="documents")

    __table_args__ = (
        # FK target for CoursePolicy.(document_id, class_id) and
        # MarksUpload.(document_id, class_id) — proves a linked Document
        # belongs to the same Class as the object referencing it.
        UniqueConstraint("id", "class_id", name="uq_documents_id_class_id"),
    )
