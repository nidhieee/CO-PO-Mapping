"""Report endpoints.

Each generated report is written to its own uniquely-named file
(`output/reports/<report_id>.xlsx`) and persisted as a Report row
attributed to the exact Assessment/AttainmentCalculation it came from —
see services/report_service.py for why this replaced the previous
globally-shared `output/Attainment_Report.xlsx` path.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.report import ReportRead
from services import report_service
from services.course_policy_service import get_course_policy

router = APIRouter(tags=["Reports"])


@router.post(
    "/attainment-calculations/{calculation_id}/reports", response_model=ReportRead,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and persist a report",
    description=(
        "Builds or reuses the attainment report workbook for one AttainmentCalculation "
        "and persists its metadata, attributed to that specific calculation "
        "and its assessment. Optionally pass `course_policy_id` to include the "
        "Course Details/Mapping sheets; omitted, those sheets render blank. "
        "Pass `regenerate=true` to force creating a new report workbook instead of reusing."
    ),
)
def create_report(
    calculation_id: UUID,
    course_policy_id: UUID | None = None,
    regenerate: bool = False,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> ReportRead:
    report, _ = report_service.generate_and_persist_report(
        db, user,
        calculation_id=calculation_id,
        course_policy_id=course_policy_id,
        regenerate=regenerate,
    )
    db.commit()
    return report_service.get_report(db, user, report.id)


@router.get(
    "/reports/{report_id}", response_model=ReportRead,
    summary="Get report metadata", description="Fetches one Report's metadata by its UUID.",
)
def get_report(report_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ReportRead:
    return report_service.get_report(db, user, report_id)


@router.get(
    "/reports/{report_id}/download",
    summary="Download a report's .xlsx file",
    description="Streams the generated workbook for one specific Report.",
)
def download_report(report_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> FileResponse:
    path = report_service.download_report(db, user, report_id)
    db.commit()  # the download is an audit entry
    return FileResponse(
        path=path, filename=f"Attainment_Report_{report_id}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.delete(
    "/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a report",
    description="Deletes a Report record and its workbook file on disk.",
)
def delete_report(report_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    report_service.delete_report(db, user, report_id)
    db.commit()
