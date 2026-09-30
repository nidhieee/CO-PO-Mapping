"""Assessment endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.assessment import AssessmentCreate, AssessmentRead, AssessmentUpdate
from services import assessment_service

router = APIRouter(tags=["Assessments"])


@router.post(
    "/classes/{class_id}/assessments", response_model=AssessmentRead, status_code=status.HTTP_201_CREATED,
    summary="Create an assessment",
    description="Creates an Assessment under a Class (default type 'Mid-Term'). Status starts at 'CREATED'.",
)
def create_assessment(class_id: UUID, body: AssessmentCreate, db: Session = Depends(get_db)) -> AssessmentRead:
    assessment = assessment_service.create_assessment(db, class_id=class_id, **body.model_dump())
    db.commit()
    db.refresh(assessment)
    return assessment


@router.get(
    "/classes/{class_id}/assessments", response_model=list[AssessmentRead],
    summary="List a class's assessments", description="Lists every Assessment for a Class, most recently created first.",
)
def list_assessments(class_id: UUID, db: Session = Depends(get_db)) -> list[AssessmentRead]:
    return assessment_service.list_assessments_for_class(db, class_id)


@router.get(
    "/assessments/{assessment_id}", response_model=AssessmentRead,
    summary="Get an assessment", description="Fetches one Assessment by its UUID.",
)
def get_assessment(assessment_id: UUID, db: Session = Depends(get_db)) -> AssessmentRead:
    return assessment_service.get_assessment(db, assessment_id)


@router.patch(
    "/assessments/{assessment_id}", response_model=AssessmentRead,
    summary="Update an assessment", description="Partially updates an Assessment's fields.",
)
def update_assessment(assessment_id: UUID, body: AssessmentUpdate, db: Session = Depends(get_db)) -> AssessmentRead:
    assessment = assessment_service.update_assessment(db, assessment_id, **body.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(assessment)
    return assessment


@router.delete(
    "/assessments/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an assessment",
    description="Deletes an Assessment. Fails with 409 if it still has Questions, Marks Uploads, Attainment Calculations, or Reports — remove those first.",
)
def delete_assessment(assessment_id: UUID, db: Session = Depends(get_db)) -> None:
    assessment_service.delete_assessment(db, assessment_id)
    db.commit()
