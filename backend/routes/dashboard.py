"""Dashboard endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.common import DashboardStats
from services import stats_service

router = APIRouter(tags=["Dashboard"])


@router.get(
    "/dashboard/stats", response_model=DashboardStats,
    summary="Dashboard totals",
    description=(
        "Totals over your courses (all courses for an ADMIN): courses, active classes (drafts excluded), "
        "students (sum of active class strength) and assessments of active classes."
    ),
)
def get_dashboard_stats(db: Session = Depends(get_db), user: User = Depends(current_user)) -> DashboardStats:
    return DashboardStats(**stats_service.dashboard_stats(db, user))
