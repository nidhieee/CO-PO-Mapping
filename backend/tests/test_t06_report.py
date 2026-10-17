import os
import sys
from io import BytesIO
import openpyxl
import pytest

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from modules.report.report_generator import (
    ReportContext,
    ReportOutcome,
    generate_report,
)


def test_report_mapping_sheet_and_single_row_per_question():
    """Verify B-08 and B-14:
    1. ReportContext fields (codes, strengths, Program Name) populate Mapping sheet.
    2. Each question appears exactly once in the Question Attainment sheet,
       listing all its COs consolidated in one cell.
    """
    context = ReportContext(
        program_name="Computer Science & Engineering",
        course_name="Data Structures",
        course_code="CS201",
        semester="IV",
        academic_year="2025-2026",
        instructor="Dr. Alan Turing",
        course_outcomes=[
            ReportOutcome(code="CO1", description="Understand ADTs"),
            ReportOutcome(code="CO2", description="Analyze algorithms"),
            ReportOutcome(code="CO3", description="Implement trees and graphs"),
        ],
        program_outcomes=[
            ReportOutcome(code="PO1", description="Engineering knowledge"),
            ReportOutcome(code="PO2", description="Problem analysis"),
        ],
        program_specific_outcomes=[
            ReportOutcome(code="PSO1", description="Software development"),
        ],
        co_po_mapping={
            "CO1": {"PO1": 3, "PSO1": 2},
            "CO2": {"PO2": 2},
            "CO3": {"PO1": 1, "PO2": 3, "PSO1": 3},
        },
    )

    co_attainment = [
        {"co": "CO1", "attainment_pct": 75.0},
        {"co": "CO2", "attainment_pct": 80.0},
        {"co": "CO3", "attainment_pct": 65.5},
    ]

    # Q1 is mapped to CO1 and CO3 (two separate items in raw calculation output)
    # Q2 is mapped to CO2
    question_attainment = [
        {
            "question_no": "1",
            "co_ids": ["CO1"],
            "max_marks": 10.0,
            "threshold_marks": 4.0,
            "students_above_threshold": 45,
            "total_students": 50,
            "attainment_pct": 90.0,
        },
        {
            "question_no": "1",
            "co_ids": ["CO3"],
            "max_marks": 10.0,
            "threshold_marks": 4.0,
            "students_above_threshold": 45,
            "total_students": 50,
            "attainment_pct": 90.0,
        },
        {
            "question_no": "2",
            "co_ids": ["CO2"],
            "max_marks": 15.0,
            "threshold_marks": 6.0,
            "students_above_threshold": 40,
            "total_students": 50,
            "attainment_pct": 80.0,
        },
    ]

    report_bytes = generate_report(
        cp_parsed=context,
        co_attainment=co_attainment,
        question_attainment=question_attainment,
    )

    wb = openpyxl.load_workbook(BytesIO(report_bytes))

    # ── Check Sheet 1: Course Details (Program Name filled) ──
    ws_details = wb["Course Details"]
    assert ws_details["A1"].value == "Program Name:"
    assert ws_details["B1"].value == "Computer Science & Engineering"
    assert ws_details["A2"].value == "Course Name:"
    assert ws_details["B2"].value == "Data Structures"

    # ── Check Sheet 2: Mapping (POs+SOs) ──
    ws_mapping = wb["Mapping (POs+SOs)"]

    # Verify POs list includes PO1, PO2, PSO1
    po_cells = [ws_mapping.cell(row=r, column=1).value for r in range(1, 15)]
    assert "PO1" in po_cells
    assert "PO2" in po_cells
    assert "PSO1" in po_cells

    # Find the mapping grid header row for "Mapping of COs to\nPOs & PSOs"
    mapping_header_row = None
    for r in range(1, 15):
        val = ws_mapping.cell(row=r, column=4).value
        if val and "Mapping of COs" in str(val):
            mapping_header_row = r
            break
    assert mapping_header_row is not None, "Mapping header not found in column D"

    # Target headers in columns E, F, G (col 5, 6, 7)
    headers = [ws_mapping.cell(row=mapping_header_row, column=c).value for c in range(5, 8)]
    assert headers == ["PO1", "PO2", "PSO1"]

    # Rows for CO1, CO2, CO3
    co_rows = {}
    for r in range(mapping_header_row + 1, mapping_header_row + 5):
        co_val = ws_mapping.cell(row=r, column=4).value
        if co_val:
            co_rows[co_val] = r

    assert "CO1" in co_rows
    assert "CO2" in co_rows
    assert "CO3" in co_rows

    # Check cell values equal input strengths (H/M/L per T4.4)
    # CO1: PO1=3, PSO1=2
    r_co1 = co_rows["CO1"]
    assert ws_mapping.cell(row=r_co1, column=5).value == "H"
    assert ws_mapping.cell(row=r_co1, column=6).value in ("", None)
    assert ws_mapping.cell(row=r_co1, column=7).value == "M"

    # CO2: PO2=2
    r_co2 = co_rows["CO2"]
    assert ws_mapping.cell(row=r_co2, column=5).value in ("", None)
    assert ws_mapping.cell(row=r_co2, column=6).value == "M"
    assert ws_mapping.cell(row=r_co2, column=7).value in ("", None)

    # CO3: PO1=1, PO2=3, PSO1=3
    r_co3 = co_rows["CO3"]
    assert ws_mapping.cell(row=r_co3, column=5).value == "L"
    assert ws_mapping.cell(row=r_co3, column=6).value == "H"
    assert ws_mapping.cell(row=r_co3, column=7).value == "H"

    # ── Check Sheet 4: Question Attainment (B-14) ──
    ws_qa = wb["Question Attainment"]
    rows = list(ws_qa.iter_rows(values_only=True))
    assert rows[0][0] == "Question No."
    assert rows[0][1] == "CO(s)"

    # Total data rows must be 2 (Question 1 and Question 2), each question appearing once
    data_rows = rows[1:]
    assert len(data_rows) == 2, f"Expected 2 question rows, got {len(data_rows)}"

    q1_row = data_rows[0]
    assert str(q1_row[0]) == "1"
    # Q1 was mapped to CO1 and CO3: must both appear in CO(s) cell
    assert "CO1" in q1_row[1]
    assert "CO3" in q1_row[1]

    q2_row = data_rows[1]
    assert str(q2_row[0]) == "2"
    assert q2_row[1] == "CO2"
