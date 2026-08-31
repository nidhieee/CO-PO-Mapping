"""Report — metadata for one generated report artifact.

The actual report binary is never stored in PostgreSQL; it will
eventually live in Supabase Storage, referenced via the optional
Document row (document_id -> documents.storage_path). Storage
integration itself is not implemented by this task.
"""

from sqlalchemy import Column, DateTime, ForeignKey, ForeignKeyConstraint, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base
from models.base import UUIDPKMixin


class Report(Base, UUIDPKMixin):
    __tablename__ = "reports"

    assessment_id = Column(
        UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False
    )
    calculation_id = Column(UUID(as_uuid=True), nullable=False)
    # document_id is left as a plain, single-column FK deliberately: unlike
    # CoursePolicy/MarksUpload, Codex did not identify a Class-ownership
    # requirement for Report.document_id, and Documents are metadata-only
    # by design — no further composite enforcement was added here to avoid
    # over-engineering an unrequested rule.
    document_id = Column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    report_type = Column(String, nullable=False)
    generated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    status = Column(String, nullable=False)

    assessment = relationship("Assessment", back_populates="reports")
    # viewonly, no back_populates: calculation_id and assessment_id are both
    # local columns of fk_reports_calculation_assessment, which otherwise
    # makes SQLAlchemy unable to tell whether this or `assessment` "owns"
    # writing assessment_id. Application code sets `report.calculation_id`
    # directly (a plain UUID) alongside `report.assessment_id` — both are
    # known at report-creation time — rather than assigning this
    # relationship. See AttainmentCalculation.reports (attainment.py) for
    # the corresponding read-only side.
    calculation = relationship(
        "AttainmentCalculation",
        primaryjoin="Report.calculation_id == AttainmentCalculation.id",
        viewonly=True,
    )
    document = relationship("Document")

    __table_args__ = (
        Index("ix_reports_assessment_id", "assessment_id"),
        Index("ix_reports_calculation_id", "calculation_id"),
        # RESTRICT: a Report documents a specific calculation result — that
        # calculation cannot be removed while a Report still references it.
        # Composite (not a plain calculation_id FK): also proves the
        # calculation belongs to the SAME assessment this report claims —
        # a report can no longer be created that names Assessment A while
        # using a calculation that was actually run for Assessment B.
        ForeignKeyConstraint(
            ["calculation_id", "assessment_id"],
            ["attainment_calculations.id", "attainment_calculations.assessment_id"],
            name="fk_reports_calculation_assessment",
            ondelete="RESTRICT",
        ),
    )
