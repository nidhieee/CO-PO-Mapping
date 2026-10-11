"""Class endpoints.

A Class is one specific academic cohort/offering of a Course — e.g.
"DS / 2026 / B.Tech CE-A". Academic year is part of its identity, so the
same Course run in two different years is always two separate Class
records with independent students, Course Policies, assessments, and
attainment history.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.class_ import ClassCreate, ClassRead, ClassUpdate
from services import class_service

router = APIRouter(tags=["Classes"])


@router.post(
    "/courses/{course_id}/classes", response_model=ClassRead, status_code=status.HTTP_201_CREATED,
    summary="Create a class", description="Creates one academic-year offering of a Course. Fails with 409 if a class with the same name already exists for this course in this academic year.",
)
def create_class(course_id: UUID, body: ClassCreate, db: Session = Depends(get_db)) -> ClassRead:
    klass = class_service.create_class(db, course_id=course_id, **body.model_dump())
    db.commit()
    db.refresh(klass)
    return klass


@router.get(
    "/courses/{course_id}/classes", response_model=list[ClassRead],
    summary="List a course's classes", description="Lists every Class for a Course, most recent academic year first.",
)
def list_classes(course_id: UUID, db: Session = Depends(get_db)) -> list[ClassRead]:
    return class_service.list_classes_for_course(db, course_id)


@router.get(
    "/classes/{class_id}", response_model=ClassRead,
    summary="Get a class", description="Fetches one Class by its UUID.",
)
def get_class(class_id: UUID, db: Session = Depends(get_db)) -> ClassRead:
    return class_service.get_class(db, class_id)


@router.patch(
    "/classes/{class_id}", response_model=ClassRead,
    summary="Update a class", description="Partially updates a Class's fields (not its course_id or academic_year).",
)
def update_class(class_id: UUID, body: ClassUpdate, db: Session = Depends(get_db)) -> ClassRead:
    klass = class_service.update_class(db, class_id, **body.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(klass)
    return klass


@router.delete(
    "/classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a class",
    description="Deletes a Class. Fails with 409 if it still has Students, Course Policies, or Assessments — remove those first.",
)
def delete_class(class_id: UUID, db: Session = Depends(get_db)) -> None:
    class_service.delete_class(db, class_id)
    db.commit()
