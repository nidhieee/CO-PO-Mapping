"""Attainment Calculation endpoints.

Runs the existing, authoritative attainment algorithm (see
services/attainment_calc_service.py) against persisted Questions,
Question-CO mappings, and Student Marks — no CP/QP/marks re-parsing.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.attainment import AttainmentCalculationCreate, AttainmentCalculationRead
from services import attainment_calc_service

router = APIRouter(tags=["Attainment"])


@router.post(
    "/assessments/{assessment_id}/attainment-calculations", response_model=AttainmentCalculationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Run and persist an attainment calculation",
    description=(
        "Computes question- and CO-level attainment (40% threshold, weighted "
        "average, multi-CO fan-out — unchanged from the original algorithm) "
        "from this Assessment's persisted Questions/CO-mappings and the given "
        "Marks Upload, and persists the full result. Creating a new calculation "
        "never overwrites a previous one — each run is independently traceable "
        "to the Marks Upload and calculation_version that produced it."
    ),
)
def create_attainment_calculation(
    assessment_id: UUID, body: AttainmentCalculationCreate, db: Session = Depends(get_db)
) -> AttainmentCalculationRead:
    calculation = attainment_calc_service.run_and_persist_attainment(
        db, assessment_id=assessment_id, marks_upload_id=body.marks_upload_id,
    )
    db.commit()
    return attainment_calc_service.get_attainment_calculation(db, calculation.id)


@router.get(
    "/assessments/{assessment_id}/attainment-calculations", response_model=list[AttainmentCalculationRead],
    summary="List an assessment's attainment calculations",
    description="Every calculation run for this Assessment, most recent first — full calculation history is preserved.",
)
def list_attainment_calculations(assessment_id: UUID, db: Session = Depends(get_db)) -> list[AttainmentCalculationRead]:
    return attainment_calc_service.list_calculations_for_assessment(db, assessment_id)


@router.get(
    "/attainment-calculations/{calculation_id}", response_model=AttainmentCalculationRead,
    summary="Get an attainment calculation",
    description="Fetches one calculation with its full question- and CO-level results.",
)
def get_attainment_calculation(calculation_id: UUID, db: Session = Depends(get_db)) -> AttainmentCalculationRead:
    return attainment_calc_service.get_attainment_calculation(db, calculation_id)


@router.delete(
    "/attainment-calculations/{calculation_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an attainment calculation",
    description="Deletes an AttainmentCalculation and any Reports generated for it.",
)
def delete_attainment_calculation(calculation_id: UUID, db: Session = Depends(get_db)) -> None:
    attainment_calc_service.delete_attainment_calculation(db, calculation_id)
    db.commit()
