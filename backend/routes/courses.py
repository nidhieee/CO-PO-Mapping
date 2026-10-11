"""Course endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.course import CourseCreate, CourseRead, CourseUpdate
from services import course_service

router = APIRouter(prefix="/courses", tags=["Courses"])


@router.post(
    "", response_model=CourseRead, status_code=status.HTTP_201_CREATED,
    summary="Create a course", description="Creates the subject itself (e.g. 'Discrete Mathematics'). `code` must be unique across all courses.",
)
def create_course(body: CourseCreate, db: Session = Depends(get_db)) -> CourseRead:
    course = course_service.create_course(db, **body.model_dump())
    db.commit()
    db.refresh(course)
    return course


@router.get(
    "", response_model=list[CourseRead],
    summary="List courses", description="Lists every Course, alphabetically by name.",
)
def list_courses(db: Session = Depends(get_db)) -> list[CourseRead]:
    return course_service.list_courses(db)


@router.get(
    "/{course_id}", response_model=CourseRead,
    summary="Get a course", description="Fetches one Course by its UUID.",
)
def get_course(course_id: UUID, db: Session = Depends(get_db)) -> CourseRead:
    return course_service.get_course(db, course_id)


@router.patch(
    "/{course_id}", response_model=CourseRead,
    summary="Update a course", description="Partially updates a Course's fields.",
)
def update_course(course_id: UUID, body: CourseUpdate, db: Session = Depends(get_db)) -> CourseRead:
    course = course_service.update_course(db, course_id, **body.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(course)
    return course


@router.delete(
    "/{course_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a course",
    description="Deletes a Course. Fails with 409 if it still has Classes — remove those first.",
)
def delete_course(course_id: UUID, db: Session = Depends(get_db)) -> None:
    course_service.delete_course(db, course_id)
    db.commit()
