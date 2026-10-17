"""AttainmentCalculation and its Question/CO-level results.

Attainment is derived data, but every calculation run is traceable: it
identifies the exact Assessment and MarksUpload it was computed from,
carries a calculation_version, and its Question/CO-level results are
their own child rows rather than being flattened onto Assessment. This
preserves the current active algorithm (40% threshold, weighted-average
CO aggregation, multi-CO fan-out) as historical, reproducible runs —
the algorithm itself is not changed by this task.
"""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from database import Base
from models.base import CreatedAtMixin, UUIDPKMixin


class AttainmentCalculation(Base, UUIDPKMixin, CreatedAtMixin):
    __tablename__ = "attainment_calculations"

    assessment_id = Column(
        UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False
    )
    marks_upload_id = Column(UUID(as_uuid=True), nullable=False)
    calculation_version = Column(String, nullable=False)
    threshold = Column(Numeric, nullable=False)
    status = Column(String, nullable=False)
    input_snapshot = Column(JSONB, nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    assessment = relationship("Assessment", back_populates="attainment_calculations")
    # viewonly + explicit primaryjoin: marks_upload_id and assessment_id are
    # both local columns of fk_attainment_calculations_upload_assessment,
    # which otherwise makes SQLAlchemy unable to tell whether this or
    # `assessment` "owns" writing assessment_id. Read-only convenience
    # lookup only — the database constraint itself is unaffected.
    marks_upload = relationship(
        "MarksUpload",
        primaryjoin="AttainmentCalculation.marks_upload_id == MarksUpload.id",
        viewonly=True,
    )

    # Pure computed-result rows with no meaning without their calculation.
    question_attainments = relationship(
        "QuestionAttainment", back_populates="calculation", passive_deletes=True
    )
    co_attainments = relationship(
        "COAttainment", back_populates="calculation", passive_deletes=True
    )
    # viewonly, no back_populates: Report.assessment_id is written by
    # Report's own `assessment` relationship (its real, independent FK to
    # assessments), which conflicts with this relationship also wanting to
    # write assessment_id via fk_reports_calculation_assessment. This is a
    # read-only convenience lookup; Report.calculation (see report.py) is
    # the corresponding read-only side.
    reports = relationship(
        "Report",
        primaryjoin="Report.calculation_id == AttainmentCalculation.id",
        viewonly=True,
    )

    __table_args__ = (
        Index("ix_attainment_calculations_assessment_id", "assessment_id"),
        Index("ix_attainment_calculations_marks_upload_id", "marks_upload_id"),
        # FK target for QuestionAttainment/COAttainment/Report's
        # (calculation_id, assessment_id) composite FKs.
        UniqueConstraint("id", "assessment_id", name="uq_attainment_calculations_id_assessment"),
        # RESTRICT: a MarksUpload cannot be deleted (and its StudentMark
        # rows cascade-removed) while a calculation still references it as
        # its source. Composite (not a plain marks_upload_id FK): also
        # proves the MarksUpload belongs to the SAME Assessment this
        # calculation is for — a calculation can no longer be created
        # against a marks upload from a different assessment.
        ForeignKeyConstraint(
            ["marks_upload_id", "assessment_id"],
            ["marks_uploads.id", "marks_uploads.assessment_id"],
            name="fk_attainment_calculations_upload_assessment",
            ondelete="RESTRICT",
        ),
    )


class QuestionAttainment(Base, UUIDPKMixin):
    """One (question, CO) result row for a calculation.

    assessment_id is denormalized purely to let the composite FKs below
    prove: (a) the calculation this result belongs to was run for the
    SAME assessment the question belongs to, and (b) the (question_id,
    co_id) pair is one that actually exists in question_co_mappings —
    which itself already guarantees question and CO share the same Class
    (see QuestionCOMapping). Together this makes it impossible for a
    question-attainment row to represent a question or CO from another
    assessment/class/policy.
    """

    __tablename__ = "question_attainment"

    calculation_id = Column(UUID(as_uuid=True), nullable=False)
    question_id = Column(UUID(as_uuid=True), nullable=False)
    co_id = Column(UUID(as_uuid=True), nullable=False)
    assessment_id = Column(UUID(as_uuid=True), nullable=False)
    max_marks = Column(Numeric, nullable=False)
    threshold_marks = Column(Numeric, nullable=False)
    valid_student_count = Column(Integer, nullable=False)
    students_above_threshold = Column(Integer, nullable=False)
    # NULL when no student attempted the question (T4.1): it has no value
    # and is left out of the CO average
    attainment_percentage = Column(Numeric, nullable=True)

    calculation = relationship("AttainmentCalculation", back_populates="question_attainments")
    question = relationship(
        "Question",
        primaryjoin="foreign(QuestionAttainment.question_id) == Question.id",
        viewonly=True,
    )
    course_outcome = relationship(
        "CourseOutcome",
        primaryjoin="foreign(QuestionAttainment.co_id) == CourseOutcome.id",
        viewonly=True,
    )

    # Labels for the API (T4.1): the question and CO as the teacher knows them
    @property
    def question_no(self):
        return self.question.question_no if self.question is not None else None

    @property
    def display_order(self):
        return self.question.display_order if self.question is not None else None

    @property
    def co_code(self):
        return self.course_outcome.code if self.course_outcome is not None else None

    __table_args__ = (
        Index("ix_question_attainment_calculation_id", "calculation_id"),
        Index("ix_question_attainment_question_id", "question_id"),
        Index("ix_question_attainment_co_id", "co_id"),
        Index("ix_question_attainment_assessment_id", "assessment_id"),
        # CASCADE: pure computed-result row, meaningless without its
        # calculation; also pins this result to the calculation's assessment.
        ForeignKeyConstraint(
            ["calculation_id", "assessment_id"],
            ["attainment_calculations.id", "attainment_calculations.assessment_id"],
            name="fk_question_attainment_calculation_assessment",
            ondelete="CASCADE",
        ),
        # RESTRICT: protects a historical calculated result from
        # disappearing because a Question row was later removed; also
        # proves the question belongs to the same assessment as above.
        ForeignKeyConstraint(
            ["question_id", "assessment_id"],
            ["questions.id", "questions.assessment_id"],
            name="fk_question_attainment_question_assessment",
            ondelete="RESTRICT",
        ),
        # RESTRICT: proves (question_id, co_id) is a mapping that actually
        # exists in question_co_mappings — not merely that a question and a
        # CO each individually exist somewhere. Replaces the previous
        # separate plain FKs to questions.id and course_outcomes.id, which
        # could not express that the pairing itself was real.
        ForeignKeyConstraint(
            ["question_id", "co_id"],
            ["question_co_mappings.question_id", "question_co_mappings.co_id"],
            name="fk_question_attainment_question_co_mapping",
            ondelete="RESTRICT",
        ),
    )


class COAttainment(Base, UUIDPKMixin):
    """One CO-level result row for a calculation.

    assessment_id and class_id are denormalized purely to let the
    composite FKs below prove the CO being aggregated belongs to the same
    Class as the calculation's assessment — i.e. a CO from an unrelated
    Course Policy/Class can never appear in another assessment's results.
    """

    __tablename__ = "co_attainment"

    calculation_id = Column(UUID(as_uuid=True), nullable=False)
    co_id = Column(UUID(as_uuid=True), nullable=False)
    assessment_id = Column(UUID(as_uuid=True), nullable=False)
    class_id = Column(UUID(as_uuid=True), nullable=False)
    attainment_percentage = Column(Numeric, nullable=False)

    calculation = relationship("AttainmentCalculation", back_populates="co_attainments")
    course_outcome = relationship(
        "CourseOutcome",
        primaryjoin="foreign(COAttainment.co_id) == CourseOutcome.id",
        viewonly=True,
    )

    @property
    def co_code(self):
        return self.course_outcome.code if self.course_outcome is not None else None

    __table_args__ = (
        UniqueConstraint("calculation_id", "co_id", name="uq_co_attainment_calculation_co"),
        Index("ix_co_attainment_co_id", "co_id"),
        Index("ix_co_attainment_assessment_id", "assessment_id"),
        # CASCADE: pure computed-result row, meaningless without its
        # calculation; also pins this result to the calculation's assessment.
        ForeignKeyConstraint(
            ["calculation_id", "assessment_id"],
            ["attainment_calculations.id", "attainment_calculations.assessment_id"],
            name="fk_co_attainment_calculation_assessment",
            ondelete="CASCADE",
        ),
        # RESTRICT: the assessment this result belongs to must be the same
        # Class as the CO being aggregated (below) — an assessment cannot
        # be deleted while a co_attainment result still needs it either.
        ForeignKeyConstraint(
            ["assessment_id", "class_id"],
            ["assessments.id", "assessments.class_id"],
            name="fk_co_attainment_assessment_class",
            ondelete="RESTRICT",
        ),
        # RESTRICT: protects a historical calculated result from
        # disappearing because a CourseOutcome row was later removed; also
        # proves the CO belongs to the same Class as the assessment above.
        ForeignKeyConstraint(
            ["co_id", "class_id"],
            ["course_outcomes.id", "course_outcomes.class_id"],
            name="fk_co_attainment_co_class",
            ondelete="RESTRICT",
        ),
    )
