"""Course endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.common import DeleteImpact
from schemas.course import CourseCreate, CourseRead, CourseUpdate
from services import cascade_delete, course_service, stats_service

router = APIRouter(prefix="/courses", tags=["Courses"])


@router.post(
    "", response_model=CourseRead, status_code=status.HTTP_201_CREATED,
    summary="Create a course", description="Creates the subject itself (e.g. 'Discrete Mathematics'). `code` must be unique across all courses.",
)
def create_course(body: CourseCreate, db: Session = Depends(get_db)) -> CourseRead:
    course = course_service.create_course(db, **body.model_dump())
    db.commit()
    db.refresh(course)
    stats_service.annotate_courses(db, [course])
    return course


@router.get(
    "", response_model=list[CourseRead],
    summary="List courses",
    description="Lists every Course, alphabetically by name, with its class and student counts.",
)
def list_courses(db: Session = Depends(get_db)) -> list[CourseRead]:
    courses = course_service.list_courses(db)
    stats_service.annotate_courses(db, courses)
    return courses


@router.get(
    "/by-slug/{slug}", response_model=CourseRead,
    summary="Get a course by its URL slug",
    description="Resolves the readable URL segment of a Course to the Course. 404 if no course has it.",
)
def get_course_by_slug(slug: str, db: Session = Depends(get_db)) -> CourseRead:
    course = course_service.get_course_by_slug(db, slug)
    stats_service.annotate_courses(db, [course])
    return course


@router.get(
    "/{course_id}", response_model=CourseRead,
    summary="Get a course", description="Fetches one Course by its UUID.",
)
def get_course(course_id: UUID, db: Session = Depends(get_db)) -> CourseRead:
    course = course_service.get_course(db, course_id)
    stats_service.annotate_courses(db, [course])
    return course


@router.get(
    "/{course_id}/delete-impact", response_model=DeleteImpact,
    summary="Get impact of deleting a course",
    description="Counts of everything that deleting this Course will permanently remove.",
)
def get_course_delete_impact(course_id: UUID, db: Session = Depends(get_db)) -> DeleteImpact:
    return DeleteImpact(**cascade_delete.course_delete_impact(db, course_id))


@router.patch(
    "/{course_id}", response_model=CourseRead,
    summary="Update a course", description="Partially updates a Course's fields.",
)
def update_course(course_id: UUID, body: CourseUpdate, db: Session = Depends(get_db)) -> CourseRead:
    course = course_service.update_course(db, course_id, **body.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(course)
    stats_service.annotate_courses(db, [course])
    return course


@router.delete(
    "/{course_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a course",
    description=(
        "Deletes a Course and everything under it — all its classes (drafts included) with their "
        "course policies, students, assessments, questions, marks, calculations and reports — "
        "in ONE transaction."
    ),
)
def delete_course(course_id: UUID, db: Session = Depends(get_db)) -> None:
    try:
        cascade_delete.delete_course_tree(db, course_id)
        db.commit()
    except Exception:
        # ONE transaction: any failure leaves every row in place
        db.rollback()
        raise
