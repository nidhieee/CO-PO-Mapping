"""MarksUpload and StudentMark.

An uploaded marks workbook is treated as immutable once processed:
there is no in-app per-mark editing. Correcting a mistake means deleting
the MarksUpload (which cascades away its own normalized StudentMark
rows only) and uploading a replacement file.

StudentMark.marks is nullable and NULL means "missing/absent," matching
the existing marks-pipeline semantics in modules/attainment/
attainment_service.py — a missing mark is excluded from the valid
student count, it is never coerced to 0.
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base
from models.base import CreatedAtMixin, UUIDPKMixin


class MarksUpload(Base, UUIDPKMixin):
    __tablename__ = "marks_uploads"

    assessment_id = Column(UUID(as_uuid=True), nullable=False)
    # Denormalized from assessment_id (forced equal to assessments.class_id
    # by the composite FK below) so StudentMark can prove its Student and
    # its MarksUpload belong to the same Class without a further join, and
    # so a linked Document can be proven to belong to the same Class too.
    class_id = Column(UUID(as_uuid=True), nullable=False)
    document_id = Column(UUID(as_uuid=True), nullable=True)
    template_version = Column(String, nullable=True)
    file_hash = Column(String, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    status = Column(String, nullable=False)
    validation_result = Column(JSONB, nullable=True)

    assessment = relationship("Assessment", back_populates="marks_uploads")
    # viewonly + explicit primaryjoin: document_id and class_id are both
    # local columns of fk_marks_uploads_document_class, which otherwise
    # makes SQLAlchemy unable to tell whether this or `assessment` "owns"
    # writing class_id. Read-only convenience lookup only — the database
    # constraint itself is unaffected.
    document = relationship(
        "Document",
        primaryjoin="MarksUpload.document_id == Document.id",
        viewonly=True,
    )

    # Deleting a Marks Upload removes exactly the normalized StudentMark
    # rows derived from it (CASCADE) — nothing else. Explicit primaryjoin:
    # there are two composite FKs between marks_uploads and student_marks
    # (assessment- and class-consistency), which SQLAlchemy cannot pick
    # between automatically; marks_upload_id == MarksUpload.id is the
    # column both constraints share, so it's an unambiguous, correct join
    # condition for object navigation regardless.
    student_marks = relationship(
        "StudentMark",
        back_populates="marks_upload",
        passive_deletes=True,
        primaryjoin="StudentMark.marks_upload_id == MarksUpload.id",
    )

    __table_args__ = (
        Index("ix_marks_uploads_assessment_id", "assessment_id"),
        Index("ix_marks_uploads_class_id", "class_id"),
        # FK targets for StudentMark.(marks_upload_id, assessment_id) and
        # StudentMark.(marks_upload_id, class_id).
        UniqueConstraint("id", "assessment_id", name="uq_marks_uploads_id_assessment_id"),
        UniqueConstraint("id", "class_id", name="uq_marks_uploads_id_class_id"),
        ForeignKeyConstraint(
            ["assessment_id", "class_id"],
            ["assessments.id", "assessments.class_id"],
            name="fk_marks_uploads_assessment_class",
            ondelete="RESTRICT",
        ),
        # Composite (not a plain document_id FK): also proves the linked
        # Document belongs to the same Class as this upload. RESTRICT
        # (not SET NULL) for the same reason as CoursePolicy's equivalent
        # constraint — SET NULL on a composite FK would null out class_id
        # too, which must never happen.
        ForeignKeyConstraint(
            ["document_id", "class_id"],
            ["documents.id", "documents.class_id"],
            name="fk_marks_uploads_document_class",
            ondelete="RESTRICT",
        ),
    )


class StudentMark(Base, UUIDPKMixin, CreatedAtMixin):
    """One normalized mark: (upload, student, question) -> a value.

    assessment_id and class_id are both denormalized (never set directly
    by application code beyond copying them from the MarksUpload/Student
    being referenced) purely so the composite FKs below can enforce, at
    the database level:
      - the Question being marked belongs to the SAME Assessment as the
        MarksUpload (assessment_id ties marks_upload_id and question_id
        together)
      - the Student being marked belongs to the SAME Class as the
        MarksUpload's Assessment (class_id ties marks_upload_id and
        student_id together)
    Without this, marks_upload_id/student_id/question_id were three
    independently-valid FKs that could each point at a real row from a
    completely unrelated assessment/class.
    """

    __tablename__ = "student_marks"

    marks_upload_id = Column(UUID(as_uuid=True), nullable=False)
    student_id = Column(UUID(as_uuid=True), nullable=False)
    question_id = Column(UUID(as_uuid=True), nullable=False)
    assessment_id = Column(UUID(as_uuid=True), nullable=False)
    class_id = Column(UUID(as_uuid=True), nullable=False)
    marks = Column(Numeric, nullable=True)
    # "AB" in the template (T3.2): absent, marks NULL. Blank (not attempted)
    # is NULL with absent false; 0 is attempted and scored 0.
    absent = Column(Boolean, nullable=False, default=False, server_default="false")

    marks_upload = relationship(
        "MarksUpload",
        back_populates="student_marks",
        primaryjoin="StudentMark.marks_upload_id == MarksUpload.id",
    )
    # viewonly + explicit primaryjoin: student_id/question_id each share a
    # local column (class_id / assessment_id respectively) with the FKs
    # above, which otherwise makes SQLAlchemy unable to tell which
    # relationship "owns" writing those columns. Read-only convenience
    # lookups only — the database constraints themselves are unaffected.
    student = relationship(
        "Student",
        primaryjoin="StudentMark.student_id == Student.id",
        viewonly=True,
    )
    question = relationship(
        "Question",
        primaryjoin="StudentMark.question_id == Question.id",
        viewonly=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "marks_upload_id",
            "student_id",
            "question_id",
            name="uq_student_marks_upload_student_question",
        ),
        Index("ix_student_marks_student_id", "student_id"),
        Index("ix_student_marks_question_id", "question_id"),
        Index("ix_student_marks_assessment_id", "assessment_id"),
        # CASCADE: a StudentMark row has no meaning without its upload —
        # deleting a MarksUpload removes exactly its own StudentMark rows.
        ForeignKeyConstraint(
            ["marks_upload_id", "assessment_id"],
            ["marks_uploads.id", "marks_uploads.assessment_id"],
            name="fk_student_marks_upload_assessment",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["marks_upload_id", "class_id"],
            ["marks_uploads.id", "marks_uploads.class_id"],
            name="fk_student_marks_upload_class",
            ondelete="CASCADE",
        ),
        # RESTRICT: a committed mark record is graded, historical data — it
        # must not silently disappear because a Student or Question row was
        # removed.
        ForeignKeyConstraint(
            ["question_id", "assessment_id"],
            ["questions.id", "questions.assessment_id"],
            name="fk_student_marks_question_assessment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["student_id", "class_id"],
            ["students.id", "students.class_id"],
            name="fk_student_marks_student_class",
            ondelete="RESTRICT",
        ),
    )


class StudentMarkSet(Base, UUIDPKMixin, CreatedAtMixin):
    """Which set (A / B …) of the question paper a student wrote, for one
    marks upload (M2.5b, DEC-112): each student is scored with their own
    set's CO tags. Only on cards with more than one set.

    Same consistency as StudentMark: (marks_upload_id, assessment_id) and
    (marks_upload_id, class_id) tie it to its upload — CASCADE, so replacing
    or deleting the marks (and with them the assessment or the class)
    removes it; (student_id, class_id) proves the student is in that class —
    CASCADE too, the set means nothing without the student.
    """

    __tablename__ = "student_mark_sets"

    marks_upload_id = Column(UUID(as_uuid=True), nullable=False)
    student_id = Column(UUID(as_uuid=True), nullable=False)
    assessment_id = Column(UUID(as_uuid=True), nullable=False)
    class_id = Column(UUID(as_uuid=True), nullable=False)
    set_label = Column(String, nullable=False)

    __table_args__ = (
        UniqueConstraint("marks_upload_id", "student_id", name="uq_student_mark_sets_upload_student"),
        Index("ix_student_mark_sets_assessment_id", "assessment_id"),
        ForeignKeyConstraint(
            ["marks_upload_id", "assessment_id"],
            ["marks_uploads.id", "marks_uploads.assessment_id"],
            name="fk_student_mark_sets_upload_assessment",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["marks_upload_id", "class_id"],
            ["marks_uploads.id", "marks_uploads.class_id"],
            name="fk_student_mark_sets_upload_class",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["student_id", "class_id"],
            ["students.id", "students.class_id"],
            name="fk_student_mark_sets_student_class",
            ondelete="CASCADE",
        ),
    )
