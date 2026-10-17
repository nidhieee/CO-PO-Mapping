"""Attainment endpoints: Generate (engine v2, the DLD template method,
services/attainment_calc_service.py) on persisted questions, CO tags and
marks, and the live class CO / PO / PSO attainment (T4.1)."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.attainment import AttainmentCalculationCreate, AttainmentCalculationRead, ClassAttainmentRead
from services import attainment_calc_service, class_attainment_service

router = APIRouter(tags=["Attainment"])


@router.post(
    "/assessments/{assessment_id}/attainment-calculations", response_model=AttainmentCalculationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Run and persist an attainment calculation",
    description=(
        "Engine v2 (T4.1): for each leaf question, attempted (a number entered; blank and AB "
        "left out), attained (mark >= 40% of its max) and question % = attained / attempted x 100 "
        "(null when nobody attempted it); assessment CO % = average of the question % of its "
        "questions (a question with two COs counts for both). A marks-only assessment's Marks "
        "column counts for the COs tested on its card (all the course policy's COs by default). Replaces the assessment's previous "
        "calculation and reports. 409 until the course policy, the question paper (not for a "
        "marks-only assessment) and the marks are verified (`error.details.missing`); always 409 "
        "for the term-end exam (TEE), which is not part of attainment."
    ),
)
def create_attainment_calculation(
    assessment_id: UUID, body: AttainmentCalculationCreate, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> AttainmentCalculationRead:
    calculation = attainment_calc_service.run_and_persist_attainment(
        db, user, assessment_id=assessment_id, marks_upload_id=body.marks_upload_id,
    )
    db.commit()
    return attainment_calc_service.get_attainment_calculation(db, user, calculation.id)


@router.get(
    "/assessments/{assessment_id}/attainment-calculations", response_model=list[AttainmentCalculationRead],
    summary="List an assessment's attainment calculations",
    description="Every calculation run for this Assessment, most recent first — full calculation history is preserved.",
)
def list_attainment_calculations(assessment_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[AttainmentCalculationRead]:
    return attainment_calc_service.list_calculations_for_assessment(db, user, assessment_id)


@router.get(
    "/attainment-calculations/{calculation_id}", response_model=AttainmentCalculationRead,
    summary="Get an attainment calculation",
    description="Fetches one calculation with its full question- and CO-level results.",
)
def get_attainment_calculation(calculation_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> AttainmentCalculationRead:
    return attainment_calc_service.get_attainment_calculation(db, user, calculation_id)


@router.delete(
    "/attainment-calculations/{calculation_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an attainment calculation",
    description="Deletes an AttainmentCalculation and any Reports generated for it.",
)
def delete_attainment_calculation(calculation_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    attainment_calc_service.delete_attainment_calculation(db, user, calculation_id)
    db.commit()


@router.get(
    "/classes/{class_id}/attainment", response_model=ClassAttainmentRead,
    summary="Class CO / PO / PSO attainment",
    description=(
        "Worked out on every read from the stored per-assessment results (T4.1): per CO, the "
        "weighted average of the assessment CO % (weight = the assessment's marks in the course "
        "policy scheme, else its max marks) with each contributing assessment; per PO / PSO, "
        "sum(strength x CO %) / sum(strength) over its mapped COs (null when unmapped); and "
        "\"based on N of M assessments\". The term-end exam (TEE) never counts. Owner / admin; others 404."
    ),
)
def get_class_attainment(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ClassAttainmentRead:
    return class_attainment_service.class_attainment(db, user, class_id)
