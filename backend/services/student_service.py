"""Student reads.

There is no create/update/delete route for Students in this phase — they
are created implicitly by marks_upload_service when a marks workbook is
first persisted for a Class (see _get_or_create_student). Nothing in the
current product flow calls for manual student-roster management yet.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Student, User
from services.class_service import get_class


def list_students_for_class(db: Session, user: User, class_id: UUID) -> list[Student]:
    get_class(db, user, class_id)
    return list(
        db.scalars(
            select(Student).where(Student.class_id == class_id).order_by(Student.student_identifier)
        )
    )
