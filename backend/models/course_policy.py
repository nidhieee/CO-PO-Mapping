"""Course Policy and its normalized children: CO, PO, PSO, CO-PO/PSO mapping.

A Course Policy belongs to a specific Class (not to the Course), so
different academic years can have different, independently-preserved
Course Policies — re-uploading/revising a policy creates a new
CoursePolicy row rather than overwriting the previous one.

CO/PO/PSO and their mappings are normalized relational rows, not just
fields inside CoursePolicy.raw_extraction — raw_extraction/
assessment_scheme JSONB is for the raw AI extraction and any
not-yet-modeled/traceability detail only.
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from database import Base
from models.base import CreatedAtMixin, TimestampMixin, UUIDPKMixin

REVIEW_DRAFT = "DRAFT"
REVIEW_APPROVED = "APPROVED"


def reviewer_name(reviewer):
    """The name shown next to a "Verified" badge."""
    if reviewer is None:
        return None
    return reviewer.full_name or reviewer.email


class CoursePolicy(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "course_policies"

    class_id = Column(UUID(as_uuid=True), nullable=False)
    document_id = Column(UUID(as_uuid=True), nullable=True)
    # academic_year is the policy's OWN academic year and is DB-enforced to
    # equal the owning Class's academic_year (via the composite FK below) —
    # this is the field whose drift from classes.academic_year Codex
    # flagged. academic_year_from_document stays free-form: it is whatever
    # the AI extraction read off the uploaded PDF, which may legitimately
    # disagree with the authoritative Class year (e.g. a misprinted or
    # misread cover page) and is kept purely as extracted-document
    # metadata, never constrained.
    academic_year = Column(String, nullable=False)
    course_name = Column(String, nullable=True)
    course_code = Column(String, nullable=True)
    abbreviation = Column(String, nullable=True)
    department = Column(String, nullable=True)
    program = Column(String, nullable=True)
    semester = Column(String, nullable=True)
    credits = Column(Numeric, nullable=True)
    regulation = Column(String, nullable=True)
    academic_year_from_document = Column(String, nullable=True)
    raw_extraction = Column(JSONB, nullable=True)
    assessment_scheme = Column(JSONB, nullable=True)
    # The "Assessments and Mapping to Course Outcomes" table (M2.4):
    # [{component, scheme_index, card, co_codes, provenance}]; NULL when the
    # course policy has none (modules/cp/assessment_co_map.py)
    assessment_co_map = Column(JSONB, nullable=True)
    status = Column(String, nullable=False)
    # Teacher sign-off (T1.2): DRAFT until its owner (or an admin) marks it
    # verified. A replaced policy is a new row, so it starts as DRAFT again.
    review_status = Column(
        String, nullable=False, default=REVIEW_DRAFT, server_default=REVIEW_DRAFT
    )
    reviewed_by = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    class_ = relationship("Class", back_populates="course_policies")
    reviewer = relationship("User", foreign_keys=[reviewed_by])
    # viewonly + explicit primaryjoin: document_id and class_id are both
    # local columns of the SAME composite FK (fk_course_policies_document_
    # class), which otherwise makes SQLAlchemy unable to tell whether this
    # relationship or `class_` "owns" writing class_id. The database
    # constraint itself remains fully enforced regardless — this only
    # affects ORM object-graph navigation/assignment, not what Postgres
    # accepts.
    document = relationship(
        "Document",
        primaryjoin="CoursePolicy.document_id == Document.id",
        viewonly=True,
    )

    # These four children are pure sub-components of one policy snapshot —
    # they have no meaning outside it, so ON DELETE CASCADE on their own FKs
    # cleans them up automatically if this policy row is ever deleted. (In
    # practice a CoursePolicy is expected to be preserved indefinitely, not
    # deleted — see course_outcomes.co_po_mappings / question_co_mappings,
    # which RESTRICT deletion of a CO that is already in real use.)
    course_outcomes = relationship(
        "CourseOutcome", back_populates="course_policy", passive_deletes=True
    )
    program_outcomes = relationship(
        "ProgramOutcome", back_populates="course_policy", passive_deletes=True
    )
    program_specific_outcomes = relationship(
        "ProgramSpecificOutcome", back_populates="course_policy", passive_deletes=True
    )
    co_po_mappings = relationship(
        "COPOMapping", back_populates="course_policy", passive_deletes=True
    )

    @property
    def reviewed_by_name(self):
        return reviewer_name(self.reviewer)

    __table_args__ = (
        CheckConstraint(
            "review_status IN ('DRAFT', 'APPROVED')", name="ck_course_policies_review_status"
        ),
        # (id, class_id): FK target for course_outcomes/program_outcomes/
        # program_specific_outcomes' own (id, course_policy_id) — and, more
        # importantly, this table's OWN FK below targets classes(id,
        # academic_year), forcing academic_year to match the Class.
        UniqueConstraint("id", "class_id", name="uq_course_policies_id_class_id"),
        ForeignKeyConstraint(
            ["class_id", "academic_year"],
            ["classes.id", "classes.academic_year"],
            name="fk_course_policies_class_year",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        # Composite (not a plain document_id FK): also proves the linked
        # Document belongs to the same Class as this policy. This is why
        # the delete behavior is RESTRICT rather than the SET NULL used
        # elsewhere for optional Document references — SET NULL on a
        # composite FK would null out class_id too (a NOT NULL column),
        # which is never acceptable, so a Document that is actively
        # referenced by a CoursePolicy cannot be deleted until the policy
        # stops referencing it.
        ForeignKeyConstraint(
            ["document_id", "class_id"],
            ["documents.id", "documents.class_id"],
            name="fk_course_policies_document_class",
            ondelete="RESTRICT",
        ),
        Index("ix_course_policies_class_id", "class_id"),
    )


class CourseOutcome(Base, UUIDPKMixin, CreatedAtMixin):
    __tablename__ = "course_outcomes"

    course_policy_id = Column(UUID(as_uuid=True), nullable=False)
    # Denormalized from course_policy_id (via the composite FK below, which
    # forces it to always equal course_policies.class_id) so that
    # question_co_mappings can composite-FK a CO directly against its
    # owning Class without a further join through course_policies — this
    # is what makes the Question<->CO cross-class mapping impossible at
    # the database level (see QuestionCOMapping).
    class_id = Column(UUID(as_uuid=True), nullable=False)
    code = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    display_order = Column(Integer, nullable=True)
    # Where this row came from (T1.2), see services/provenance.py. Stored
    # only; never returned by the API.
    provenance = Column(JSONB, nullable=True)

    course_policy = relationship("CoursePolicy", back_populates="course_outcomes")

    __table_args__ = (
        UniqueConstraint("course_policy_id", "code", name="uq_course_outcomes_policy_code"),
        # FK targets for co_po_mappings (id, course_policy_id) and
        # question_co_mappings (id, class_id) respectively.
        UniqueConstraint("id", "course_policy_id", name="uq_course_outcomes_id_policy"),
        UniqueConstraint("id", "class_id", name="uq_course_outcomes_id_class"),
        ForeignKeyConstraint(
            ["course_policy_id", "class_id"],
            ["course_policies.id", "course_policies.class_id"],
            name="fk_course_outcomes_policy_class",
            ondelete="CASCADE",
        ),
        Index("ix_course_outcomes_class_id", "class_id"),
    )


class ProgramOutcome(Base, UUIDPKMixin, CreatedAtMixin):
    __tablename__ = "program_outcomes"

    course_policy_id = Column(
        UUID(as_uuid=True), ForeignKey("course_policies.id", ondelete="CASCADE"), nullable=False
    )
    code = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    display_order = Column(Integer, nullable=True)
    # Where this row came from (T1.2), see services/provenance.py. Stored
    # only; never returned by the API.
    provenance = Column(JSONB, nullable=True)

    course_policy = relationship("CoursePolicy", back_populates="program_outcomes")

    __table_args__ = (
        UniqueConstraint("course_policy_id", "code", name="uq_program_outcomes_policy_code"),
        # FK target for co_po_mappings.(po_id, course_policy_id).
        UniqueConstraint("id", "course_policy_id", name="uq_program_outcomes_id_policy"),
    )


class ProgramSpecificOutcome(Base, UUIDPKMixin, CreatedAtMixin):
    __tablename__ = "program_specific_outcomes"

    course_policy_id = Column(
        UUID(as_uuid=True), ForeignKey("course_policies.id", ondelete="CASCADE"), nullable=False
    )
    code = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    display_order = Column(Integer, nullable=True)
    # Where this row came from (T1.2), see services/provenance.py. Stored
    # only; never returned by the API.
    provenance = Column(JSONB, nullable=True)

    course_policy = relationship("CoursePolicy", back_populates="program_specific_outcomes")

    __table_args__ = (
        UniqueConstraint(
            "course_policy_id", "code", name="uq_program_specific_outcomes_policy_code"
        ),
        # FK target for co_po_mappings.(pso_id, course_policy_id).
        UniqueConstraint("id", "course_policy_id", name="uq_program_specific_outcomes_id_policy"),
    )


class COPOMapping(Base, UUIDPKMixin, CreatedAtMixin):
    """CO -> PO or CO -> PSO mapping strength (1/2/3). Exactly one of
    po_id/pso_id must be set on each row — never both, never neither.

    All three composite FKs below share the local `course_policy_id`
    column, which is what forces co_id/po_id/pso_id to all belong to the
    SAME CoursePolicy as this mapping row — a plain single-column FK on
    each of co_id/po_id/pso_id individually (the previous design) could
    not express that; it only proved each target row existed somewhere,
    not that they existed in the same policy.
    """

    __tablename__ = "co_po_mappings"

    course_policy_id = Column(
        UUID(as_uuid=True), ForeignKey("course_policies.id", ondelete="CASCADE"), nullable=False
    )
    co_id = Column(UUID(as_uuid=True), nullable=False)
    po_id = Column(UUID(as_uuid=True), nullable=True)
    pso_id = Column(UUID(as_uuid=True), nullable=True)
    strength = Column(SmallInteger, nullable=False)
    # Where this row came from (T1.2), see services/provenance.py. Stored
    # only; never returned by the API.
    provenance = Column(JSONB, nullable=True)

    course_policy = relationship("CoursePolicy", back_populates="co_po_mappings")
    # viewonly + explicit primaryjoin on each: co_id/po_id/pso_id all share
    # course_policy_id as part of their respective composite FKs, which
    # otherwise makes SQLAlchemy unable to tell which relationship "owns"
    # writing course_policy_id. `course_policy` above remains the one
    # writable relationship for that column; these three are read-only
    # convenience lookups. The database constraints themselves are
    # unaffected — they still enforce same-policy membership regardless of
    # how these ORM relationships are configured.
    course_outcome = relationship(
        "CourseOutcome",
        primaryjoin="COPOMapping.co_id == CourseOutcome.id",
        viewonly=True,
    )
    program_outcome = relationship(
        "ProgramOutcome",
        primaryjoin="COPOMapping.po_id == ProgramOutcome.id",
        viewonly=True,
    )
    program_specific_outcome = relationship(
        "ProgramSpecificOutcome",
        primaryjoin="COPOMapping.pso_id == ProgramSpecificOutcome.id",
        viewonly=True,
    )

    __table_args__ = (
        CheckConstraint(
            "(po_id IS NOT NULL AND pso_id IS NULL) OR (po_id IS NULL AND pso_id IS NOT NULL)",
            name="ck_co_po_mappings_exactly_one_target",
        ),
        # CASCADE: internal to the owning policy, safe to auto-clean if the
        # CO row itself is ever deleted directly. question_co_mappings.co_id
        # (see assessment.py) is the FK that actually protects a CO once it
        # is in real use by a Question — that one is RESTRICT, not this one.
        ForeignKeyConstraint(
            ["co_id", "course_policy_id"],
            ["course_outcomes.id", "course_outcomes.course_policy_id"],
            name="fk_co_po_mappings_co_same_policy",
            ondelete="CASCADE",
        ),
        # po_id/pso_id are nullable; Postgres FK MATCH SIMPLE (the default)
        # skips enforcement entirely when any local column of a composite
        # FK is NULL, so each of these is a no-op on the row that doesn't
        # use that target — exactly matching the CHECK constraint's "exactly
        # one of PO/PSO" rule.
        ForeignKeyConstraint(
            ["po_id", "course_policy_id"],
            ["program_outcomes.id", "program_outcomes.course_policy_id"],
            name="fk_co_po_mappings_po_same_policy",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["pso_id", "course_policy_id"],
            ["program_specific_outcomes.id", "program_specific_outcomes.course_policy_id"],
            name="fk_co_po_mappings_pso_same_policy",
            ondelete="CASCADE",
        ),
        Index("ix_co_po_mappings_course_policy_id", "course_policy_id"),
        # Partial unique indexes (not a single UniqueConstraint) because
        # po_id/pso_id are nullable and mutually exclusive per row — these
        # prevent a duplicate CO->PO or CO->PSO mapping while still allowing
        # the same co_id to appear in both a PO row and a PSO row.
        Index(
            "uq_co_po_mappings_co_po",
            "co_id",
            "po_id",
            unique=True,
            postgresql_where=text("po_id IS NOT NULL"),
        ),
        Index(
            "uq_co_po_mappings_co_pso",
            "co_id",
            "pso_id",
            unique=True,
            postgresql_where=text("pso_id IS NOT NULL"),
        ),
    )
