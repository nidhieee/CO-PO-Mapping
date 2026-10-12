"""Assessment, Question, and the Question <-> CO many-to-many mapping.

`type` is a plain string, not a Postgres ENUM (e.g. "Mid-Term" today),
so new assessment types can be added later without a migration. No
assessment-tag or rule-engine concept is implemented here — out of
scope for this task.

A Question can map to more than one CO (e.g. Q1 -> CO1 + CO2). This is
modeled as the QuestionCOMapping many-to-many join table, never as a
single CO column on Question, so a future per-mapping weight can be
added to that join table without changing the relationship shape.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from database import Base
from models.base import CreatedAtMixin, TimestampMixin, UUIDPKMixin
from models.course_policy import REVIEW_DRAFT, reviewer_name


class Assessment(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "assessments"

    class_id = Column(
        UUID(as_uuid=True), ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False
    )
    name = Column(String, nullable=False)
    type = Column(String, nullable=True)
    total_marks = Column(Numeric, nullable=True)
    date = Column(Date, nullable=True)
    status = Column(String, nullable=False)
    # Readable URL segment, assigned and kept unique by models/slugs.py
    slug = Column(String, nullable=False)
    # Teacher sign-off on this assessment's question paper (T1.2): DRAFT
    # until verified; uploading or replacing the question paper resets it.
    qp_review_status = Column(
        String, nullable=False, default=REVIEW_DRAFT, server_default=REVIEW_DRAFT
    )
    qp_reviewed_by = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    qp_reviewed_at = Column(DateTime(timezone=True), nullable=True)

    class_ = relationship("Class", back_populates="assessments")
    qp_reviewer = relationship("User", foreign_keys=[qp_reviewed_by])

    # Deleting an Assessment is an explicit, multi-step application-level
    # operation, not a DB cascade: each of these FKs is ON DELETE RESTRICT,
    # so the service layer must explicitly remove/relocate Questions,
    # Marks Uploads, Attainment Calculations, and Reports first.
    questions = relationship("Question", back_populates="assessment")
    marks_uploads = relationship("MarksUpload", back_populates="assessment")
    attainment_calculations = relationship("AttainmentCalculation", back_populates="assessment")
    reports = relationship("Report", back_populates="assessment")

    @property
    def qp_reviewed_by_name(self):
        return reviewer_name(self.qp_reviewer)

    __table_args__ = (
        CheckConstraint(
            "qp_review_status IN ('DRAFT', 'APPROVED')", name="ck_assessments_qp_review_status"
        ),
        Index("ix_assessments_class_id", "class_id"),
        # FK target for Question.(assessment_id, class_id), MarksUpload.
        # (assessment_id, class_id), COAttainment.(assessment_id, class_id).
        UniqueConstraint("id", "class_id", name="uq_assessments_id_class_id"),
        UniqueConstraint("class_id", "slug", name="uq_assessments_class_slug"),
    )


class Question(Base, UUIDPKMixin, CreatedAtMixin):
    __tablename__ = "questions"

    assessment_id = Column(UUID(as_uuid=True), nullable=False)
    # Denormalized from assessment_id (forced equal to assessments.class_id
    # by the composite FK below) so QuestionCOMapping can prove a question
    # and the CO it maps to share the same Class without a further join.
    class_id = Column(UUID(as_uuid=True), nullable=False)
    question_no = Column(String, nullable=False)
    question_text = Column(Text, nullable=True)
    max_marks = Column(Numeric, nullable=False)
    section = Column(String, nullable=True)
    is_compulsory = Column(Boolean, nullable=True)
    choice_group = Column(String, nullable=True)
    # SET NULL: if a parent question row is ever removed, its former
    # children simply become top-level questions rather than being deleted
    # or blocking the parent's removal.
    parent_question_id = Column(
        UUID(as_uuid=True), ForeignKey("questions.id", ondelete="SET NULL"), nullable=True
    )
    display_order = Column(Integer, nullable=True)
    raw_data = Column(JSONB, nullable=True)
    # Where this row came from (T1.2), see services/provenance.py. Stored
    # only; never returned by the API.
    provenance = Column(JSONB, nullable=True)

    assessment = relationship("Assessment", back_populates="questions")
    parent_question = relationship("Question", remote_side="Question.id", backref="child_questions")

    # Pure join-table rows with no meaning without the question -> CASCADE.
    co_mappings = relationship(
        "QuestionCOMapping", back_populates="question", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_questions_assessment_id", "assessment_id"),
        Index("ix_questions_class_id", "class_id"),
        UniqueConstraint("id", "assessment_id", name="uq_questions_id_assessment_id"),
        UniqueConstraint("id", "class_id", name="uq_questions_id_class_id"),
        UniqueConstraint("assessment_id", "question_no", name="uq_questions_assessment_question_no"),
        ForeignKeyConstraint(
            ["assessment_id", "class_id"],
            ["assessments.id", "assessments.class_id"],
            name="fk_questions_assessment_class",
            ondelete="RESTRICT",
        ),
    )


class QuestionCOMapping(Base, UUIDPKMixin, CreatedAtMixin):
    """Question <-> CO many-to-many mapping.

    Both FKs below share the local `class_id` column, which is what
    forces the mapped question and CO to belong to the SAME Class — a
    question from "DS / 2026 / B.Tech CE-A" can never be mapped to a CO
    from "DS / 2027 / B.Tech CE-A". A plain single-column FK on question_id
    and co_id individually (the previous design) could not express this;
    it only proved each side existed somewhere, not that they existed in
    the same academic chain.
    """

    __tablename__ = "question_co_mappings"

    question_id = Column(UUID(as_uuid=True), nullable=False)
    co_id = Column(UUID(as_uuid=True), nullable=False)
    class_id = Column(UUID(as_uuid=True), nullable=False)

    question = relationship("Question", back_populates="co_mappings")
    # viewonly + explicit primaryjoin: question_id and co_id both share
    # class_id as part of their respective composite FKs, which otherwise
    # makes SQLAlchemy unable to tell which relationship "owns" writing
    # class_id. `question` above remains the one writable relationship;
    # this is a read-only convenience lookup — the database constraint
    # itself still enforces same-class membership regardless.
    course_outcome = relationship(
        "CourseOutcome",
        primaryjoin="QuestionCOMapping.co_id == CourseOutcome.id",
        viewonly=True,
    )

    __table_args__ = (
        UniqueConstraint("question_id", "co_id", name="uq_question_co_mappings_question_co"),
        Index("ix_question_co_mappings_co_id", "co_id"),
        Index("ix_question_co_mappings_class_id", "class_id"),
        # CASCADE: pure join-table row, meaningless without the question.
        ForeignKeyConstraint(
            ["question_id", "class_id"],
            ["questions.id", "questions.class_id"],
            name="fk_question_co_mappings_question_class",
            ondelete="CASCADE",
        ),
        # RESTRICT: once a CO is actually mapped to a real question, it
        # cannot be deleted out from under that mapping (protects
        # assessment/attainment data integrity even though CoursePolicy's
        # own children otherwise cascade — see course_policy.py).
        ForeignKeyConstraint(
            ["co_id", "class_id"],
            ["course_outcomes.id", "course_outcomes.class_id"],
            name="fk_question_co_mappings_co_class",
            ondelete="RESTRICT",
        ),
    )
