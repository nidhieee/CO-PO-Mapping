"""Report persistence — calls the existing report generator
(modules/report/report_generator.generate_report) against a persisted
AttainmentCalculation and attributes the result to that specific
calculation/assessment.

Fixes the previous global-shared-file bug: main.py's old `/attainment`
flow wrote every generated report to the single fixed path
`output/Attainment_Report.xlsx`, so concurrent requests (or even two
sequential different assessments) would overwrite each other and
`/attainment/report` had no way to know which report it was serving.
Here, the file is written to `output/reports/<report_id>.xlsx` — a path
unique to this specific Report row — and the Report row's `id` is the
only thing a caller needs to fetch the right file back. `storage_path`
on the Document row holds that path today; swapping it for a real
Supabase Storage key later is a one-line change in this module, nothing
else needs to move.
"""

import os
from uuid import UUID

from sqlalchemy.orm import Session

from models import Document, Report
from modules.report.report_generator import generate_report
from services.attainment_calc_service import get_attainment_calculation
from services.errors import NotFoundError, ReportGenerationError

OUTPUT_DIR = os.path.join("output", "reports")


def _report_path(report_id: UUID) -> str:
    return os.path.join(OUTPUT_DIR, f"{report_id}.xlsx")


def generate_and_persist_report(
    db: Session, *, calculation_id: UUID, cp_parsed: dict | None = None
) -> tuple[Report, bytes]:
    """Generates the report for one AttainmentCalculation and persists its
    metadata. `cp_parsed` is optional context (Course Details/Mapping
    sheets render blank without it) — callers that have a CoursePolicy's
    raw_extraction handy should pass it; this module doesn't fetch it
    itself to avoid picking an arbitrary policy when a Class has more
    than one.
    """
    calculation = get_attainment_calculation(db, calculation_id)

    co_attainment = [
        {"co": qa.course_outcome.code if qa.course_outcome else str(qa.co_id), "attainment_pct": float(qa.attainment_percentage)}
        for qa in calculation.co_attainments
    ]
    question_attainment = [
        {
            "question_no": qa.question.question_no if qa.question else str(qa.question_id),
            "co_ids": [qa.course_outcome.code] if qa.course_outcome else [],
            "max_marks": float(qa.max_marks),
            "threshold_marks": float(qa.threshold_marks),
            "students_above_threshold": qa.students_above_threshold,
            "total_students": qa.valid_student_count,
            "attainment_pct": float(qa.attainment_percentage),
        }
        for qa in calculation.question_attainments
    ]

    report_bytes = generate_report(
        cp_parsed=cp_parsed, co_attainment=co_attainment, question_attainment=question_attainment,
    )

    report = Report(
        assessment_id=calculation.assessment_id,
        calculation_id=calculation.id,
        report_type="ATTAINMENT_SUMMARY",
        status="GENERATED",
    )
    db.add(report)
    db.flush()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = _report_path(report.id)
    try:
        with open(path, "wb") as f:
            f.write(report_bytes)
    except OSError as exc:
        raise ReportGenerationError(f"Could not write report file to disk: {exc}") from exc

    document = Document(
        class_id=calculation.assessment.class_id,
        document_type="REPORT",
        file_name=f"{report.id}.xlsx",
        storage_path=path,
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        file_size=len(report_bytes),
    )
    db.add(document)
    db.flush()
    report.document_id = document.id
    db.flush()
    db.refresh(report)

    return report, report_bytes


def get_report(db: Session, report_id: UUID) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise NotFoundError(f"Report {report_id} not found.")
    return report


def get_report_file_path(db: Session, report_id: UUID) -> str:
    report = get_report(db, report_id)
    path = _report_path(report.id)
    if not os.path.exists(path):
        raise NotFoundError(f"Report {report_id}'s file is not available on disk.")
    return path
