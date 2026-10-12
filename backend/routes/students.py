"""Student endpoints (read-only in this phase — see student_service)."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.student import StudentRead
from services import student_service

router = APIRouter(tags=["Students"])


@router.get(
    "/classes/{class_id}/students", response_model=list[StudentRead],
    summary="List a class's students",
    description="Every Student persisted for this Class (created implicitly the first time a marks workbook is uploaded), ordered by institutional identifier.",
)
def list_students(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[StudentRead]:
    return student_service.list_students_for_class(db, user, class_id)
