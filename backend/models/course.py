"""Course and Class.

A Course is the subject itself (e.g. "Discrete Mathematics"). A Class is
one specific academic cohort/offering of that Course — e.g.
"DS / 2026 / B.Tech CE-A" — and academic_year is part of a Class's
identity, so the same Course run in two different years is two separate
Class rows, each with its own Course Policy, students, assessments,
marks, and attainment history. Nothing is ever shared or overwritten
across Class rows.
"""

from sqlalchemy import Column, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from database import Base
from models.base import TimestampMixin, UUIDPKMixin


class Course(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "courses"

    code = Column(String, nullable=False)
    name = Column(String, nullable=False)
    # `name` is the full name; `display_name` says which of the two the UI
    # shows on cards, titles and breadcrumbs: 'full' | 'abbreviation'.
    abbreviation = Column(String, nullable=False)
    display_name = Column(String, nullable=False, default="full", server_default="full")
    department = Column(String, nullable=True)
    # Readable URL segment, assigned and kept unique by models/slugs.py
    slug = Column(String, nullable=False)
    credits = Column(Numeric, nullable=True)
    # The teacher this course belongs to (T1.1). NULL only for courses that
    # existed before login was added and are not assigned yet: those are
    # visible to ADMIN only.
    owner_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Deleting a Course must not silently destroy its Classes — a Class's FK
    # is ON DELETE RESTRICT, so the DB rejects the delete while any Class
    # still references this Course.
    classes = relationship("Class", back_populates="course")

    __table_args__ = (
        # Per owner (T1.1): two teachers may each have a course "CS301" / "dm"
        UniqueConstraint("owner_id", "code", name="uq_courses_owner_code"),
        UniqueConstraint("owner_id", "slug", name="uq_courses_owner_slug"),
        Index("ix_courses_owner_id", "owner_id"),
    )


class Class(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "classes"

    course_id = Column(
        UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False
    )
    academic_year = Column(String, nullable=False)
    # `class_name` is the full name; see Course.display_name.
    class_name = Column(String, nullable=False)
    abbreviation = Column(String, nullable=False)
    display_name = Column(String, nullable=False, default="full", server_default="full")
    division = Column(String, nullable=True)
    branch = Column(String, nullable=True)
    semester = Column(String, nullable=True)
    # Derived from `semester` on every create/update (class_service), never
    # entered by hand: semester 1-2 -> 1, 3-4 -> 2, 5-6 -> 3, 7-8 -> 4.
    year_of_study = Column(Integer, nullable=True)
    strength = Column(Integer, nullable=True)
    setup_status = Column(String, nullable=False, default="active", server_default="active")
    # Readable URL segment, assigned and kept unique by models/slugs.py
    slug = Column(String, nullable=False)

    course = relationship("Course", back_populates="classes")

    # All of these children hold RESTRICT FKs back to this Class (see each
    # model's own FK definition) — deleting a Class while any Course Policy,
    # Student, Assessment, or Document still references it is rejected by
    # the database rather than silently cascading away academic history.
    course_policies = relationship("CoursePolicy", back_populates="class_")
    students = relationship("Student", back_populates="class_")
    assessments = relationship("Assessment", back_populates="class_")
    documents = relationship("Document", back_populates="class_")

    __table_args__ = (
        UniqueConstraint(
            "course_id", "academic_year", "class_name", name="uq_classes_course_year_name"
        ),
        # (id, academic_year) is a redundant-looking unique constraint —
        # `id` is already unique via the PK — but Postgres requires the
        # FK's referenced column set to exactly match an existing unique
        # constraint/index. course_policies.(class_id, academic_year)
        # below composite-FKs against this exact tuple, which is what
        # forces a CoursePolicy's academic_year to equal its own Class's
        # academic_year at the database level.
        UniqueConstraint("id", "academic_year", name="uq_classes_id_academic_year"),
        UniqueConstraint("course_id", "slug", name="uq_classes_course_slug"),
        Index("ix_classes_academic_year", "academic_year"),
        Index("ix_classes_setup_status", "setup_status"),
    )
