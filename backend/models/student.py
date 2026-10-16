"""Student.

The database primary key is a UUID; `student_identifier` is the
institutional/business identifier (roll number, SAP ID, etc.) and is
only required to be unique within a Class, not globally — the same
institutional ID can validly appear in two different Class cohorts.

`sap_id` is the student key of the marks template (T3.2, DEC-79): digits
only, unique per class. A template upload finds the student by it, and
creates the student with student_identifier = sap_id. Older students whose
identifier is not all digits have no SAP ID (NULL).
"""

from sqlalchemy import CheckConstraint, Column, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from database import Base
from models.base import CreatedAtMixin, UUIDPKMixin


class Student(Base, UUIDPKMixin, CreatedAtMixin):
    __tablename__ = "students"

    class_id = Column(
        UUID(as_uuid=True), ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False
    )
    student_identifier = Column(String, nullable=False)
    name = Column(String, nullable=False)
    sap_id = Column(String, nullable=True)
    roll_no = Column(String, nullable=True)

    class_ = relationship("Class", back_populates="students")

    __table_args__ = (
        UniqueConstraint(
            "class_id", "student_identifier", name="uq_students_class_identifier"
        ),
        UniqueConstraint("class_id", "sap_id", name="uq_students_class_sap_id"),
        CheckConstraint("sap_id ~ '^[0-9]+$'", name="ck_students_sap_id_digits"),
        # FK target for StudentMark.(student_id, class_id) — proves a mark's
        # student belongs to the same Class as the mark's Assessment.
        UniqueConstraint("id", "class_id", name="uq_students_id_class_id"),
    )
