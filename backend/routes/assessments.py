"""Assessment endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.assessment import (
    AssessmentCreate,
    AssessmentRead,
    AssessmentsFromCoursePolicyResult,
    AssessmentUpdate,
)
from schemas.common import DeleteImpact
from services import assessment_service, cascade_delete

router = APIRouter(tags=["Assessments"])


@router.post(
    "/classes/{class_id}/assessments", response_model=AssessmentRead, status_code=status.HTTP_201_CREATED,
    summary="Create an assessment",
    description="Creates an Assessment under a Class (default type 'Mid-Term'). Status starts at 'CREATED'.",
)
def create_assessment(class_id: UUID, body: AssessmentCreate, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    assessment = assessment_service.create_assessment(db, user, class_id=class_id, **body.model_dump())
    db.commit()
    db.refresh(assessment)
    return assessment


@router.post(
    "/classes/{class_id}/assessments/from-course-policy",
    response_model=AssessmentsFromCoursePolicyResult, status_code=status.HTTP_201_CREATED,
    summary="Create assessments from the class's course policy",
    description=(
        "Creates one Assessment per component of the Course Policy's assessment scheme, "
        "skipping names the class already has. Returns what was created; `warning` is set "
        "(and nothing is created) when the policy has no readable scheme. 404 if the class "
        "has no Course Policy."
    ),
)
def create_assessments_from_course_policy(
    class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> AssessmentsFromCoursePolicyResult:
    result = assessment_service.create_assessments_from_course_policy(db, user, class_id)
    db.commit()
    return AssessmentsFromCoursePolicyResult(**result)


@router.get(
    "/classes/{class_id}/assessments", response_model=list[AssessmentRead],
    summary="List a class's assessments", description="Lists Assessments for a Class.",
)
def list_assessments(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[AssessmentRead]:
    return assessment_service.list_assessments_for_class(db, user, class_id)


@router.get(
    "/classes/{class_id}/assessments/by-slug/{slug}", response_model=AssessmentRead,
    summary="Get an assessment by its URL slug",
    description="Resolves an Assessment's readable URL segment within its Class. 404 if not found.",
)
def get_assessment_by_slug(class_id: UUID, slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    return assessment_service.get_assessment_by_slug(db, user, class_id, slug)


@router.get(
    "/assessments/{assessment_id}", response_model=AssessmentRead,
    summary="Get an assessment", description="Fetches one Assessment by its UUID.",
)
def get_assessment(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    return assessment_service.get_assessment(db, user, assessment_id)


@router.patch(
    "/assessments/{assessment_id}", response_model=AssessmentRead,
    summary="Update an assessment", description="Partially updates an Assessment's fields.",
)
def update_assessment(assessment_id: UUID, body: AssessmentUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AssessmentRead:
    assessment = assessment_service.update_assessment(db, user, assessment_id, **body.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(assessment)
    return assessment


@router.get(
    "/assessments/{assessment_id}/delete-impact", response_model=DeleteImpact,
    summary="Get impact of deleting an assessment",
    description="Counts of everything that deleting this Assessment will permanently remove.",
)
def get_assessment_delete_impact(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> DeleteImpact:
    return DeleteImpact(**cascade_delete.assessment_delete_impact(db, user, assessment_id))


@router.delete(
    "/assessments/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an assessment",
    description=(
        "Deletes an Assessment and everything under it — questions, marks uploads, student marks, "
        "calculations and reports — in ONE transaction."
    ),
)
def delete_assessment(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    try:
        cascade_delete.delete_assessment_tree(db, user, assessment_id)
        db.commit()
    except Exception:
        # ONE transaction: any failure leaves every row in place
        db.rollback()
        raise
