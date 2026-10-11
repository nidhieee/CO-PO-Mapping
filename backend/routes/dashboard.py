"""Dashboard endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from schemas.common import DashboardStats
from services import stats_service

router = APIRouter(tags=["Dashboard"])


@router.get(
    "/dashboard/stats", response_model=DashboardStats,
    summary="Dashboard totals",
    description=(
        "Totals computed from the database: courses, active classes (drafts excluded), "
        "students (sum of active class strength) and assessments of active classes."
    ),
)
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStats:
    return DashboardStats(**stats_service.dashboard_stats(db))
