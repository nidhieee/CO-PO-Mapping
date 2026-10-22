"""T4.2: Class attainment workbook (DLD template format) and UX fixes.

Tests:
1. Generation gate: 409 Conflict with pending list if any assessment card is not calculated.
2. Ownership: 404 for non-owner/non-admin.
3. 5 sheets generated: "Course Details", "Mapping (POs+SOs)", "Assessment Tools(List)",
   "<Assessment>(Details & Grades)" per card, "CO Attainment Analysis". No survey sheets.
4. Consolidated rows: union of distinct students, handling student missing from one assessment.
5. pycel formula evaluation: assert final CO %, PO %, and question % match engine numbers.
6. Student counts: assessment card student_count matches its marks, class student_count matches
   distinct SAP IDs across uploads. Assessment co_percentage matches CO attainment.
7. Template protection: wb.security.lockStructure is True; copied-into-new-workbook rejected
   with exact standardized message.
8. Audit trail: report.class_generate and report.class_download recorded.
"""

import io
import os
import re
import sys
import uuid
from decimal import Decimal
from typing import Dict, List

import openpyxl
import pytest
from fastapi.testclient import TestClient
from pycel import ExcelCompiler
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import (  # noqa: E402
    Assessment,
    AssessmentCourseOutcome,
    AttainmentCalculation,
    AuditLog,
    COAttainment,
    COPOMapping,
    CourseOutcome,
    CoursePolicy,
    Document,
    MarksUpload,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    QuestionAttainment,
    QuestionCOMapping,
)
from modules.attainment import engine  # noqa: E402
from modules.attainment.engine import ATTAINMENT_THRESHOLD, EngineQuestion  # noqa: E402
from tests.conftest import fill_template, make_assessment, make_user, set_review  # noqa: E402
from tests.test_t32_marks_template import _download, _post, _row, ws  # noqa: E402, F401

API = "/api/v1"
D = Decimal


def _close(val1, val2, tol=1e-2) -> bool:
    if val1 is None or val2 is None:
        return val1 == val2
    try:
        return abs(float(val1) - float(val2)) <= tol
    except (ValueError, TypeError):
        return False


def _upload_marks(client: TestClient, db_session: Session, aid: str, rows: list) -> str:
    template_bytes = _download(client, aid)
    filled = fill_template(template_bytes, rows)
    res = _post(client, aid, filled, dry_run=False)
    assert res.status_code == 201, res.text
    set_review(db_session, assessment_id=aid, marks=True)
    return res.json()["marks_upload"]["id"]


def _generate_attainment(client: TestClient, aid: str, upload_id: str):
    res = client.post(
        f"{API}/assessments/{aid}/attainment-calculations",
        json={"marks_upload_id": upload_id},
    )
    assert res.status_code == 201, res.text
    return res.json()


# ══════════════════════════════════════════════════════════════════════════════
# 1. Gate Validation and Status
# ══════════════════════════════════════════════════════════════════════════════

def test_class_report_gate_when_uncalculated(client: TestClient, db_session: Session, ws):
    """Report button gate: 409 Conflict with pending assessments if any card is not calculated."""
    # ws has one assessment (MT 1), uncalculated
    status = client.get(f"{API}/classes/{ws.cls.id}/report/status").json()
    assert status["can_generate"] is False
    assert status["has_report"] is False
    assert "MT 1" in status["pending_assessments"]

    # Try to generate class report
    res = client.post(f"{API}/classes/{ws.cls.id}/report")
    assert res.status_code == 409
    body = res.json()
    assert body["error"]["type"] == "ConflictError"
    assert "pending" in body["error"]["details"]
    assert "MT 1" in body["error"]["details"]["pending"]

    # Add a second assessment (Mini Project)
    proj = make_assessment(db_session, class_id=ws.cls.id, name="Mini Project", type="Project", total_marks=20)
    db_session.commit()

    status = client.get(f"{API}/classes/{ws.cls.id}/report/status").json()
    assert status["can_generate"] is False
    assert set(status["pending_assessments"]) == {"MT 1", "Mini Project"}


def test_class_report_ownership_404(client_for, db_session: Session, ws):
    """Non-owner faculty gets 404 for class report endpoints."""
    other_user = make_user(db_session, email="stranger@example.com", role="FACULTY")
    stranger = client_for(other_user)

    res = stranger.get(f"{API}/classes/{ws.cls.id}/report/status")
    assert res.status_code == 404

    res = stranger.post(f"{API}/classes/{ws.cls.id}/report")
    assert res.status_code == 404

    res = stranger.get(f"{API}/classes/{ws.cls.id}/report/download")
    assert res.status_code == 404


# ══════════════════════════════════════════════════════════════════════════════
# 2. Generation, Sheets, and Consolidated Rows
# ══════════════════════════════════════════════════════════════════════════════

def test_class_report_workbook_generation_and_sheets(client: TestClient, db_session: Session, ws):
    """Generates workbook with all 5 sheets, no survey sheets, and verifies student counts & audit."""
    # Set up PO and PSO on course policy
    po1 = ProgramOutcome(course_policy_id=ws.policy.id, code="PO1", description="Engineering Knowledge")
    pso1 = ProgramSpecificOutcome(course_policy_id=ws.policy.id, code="PSO1", description="Software Systems")
    db_session.add_all([po1, pso1])
    db_session.flush()

    db_session.add_all([
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO1"].id, po_id=po1.id, strength=3),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, po_id=po1.id, strength=2),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, pso_id=pso1.id, strength=2),
    ])

    # Tag Q4 with CO2 as well
    q4 = db_session.scalar(select(Question).where(Question.assessment_id == ws.assessment.id, Question.question_no == "Q4"))
    db_session.add(QuestionCOMapping(question_id=q4.id, co_id=ws.cos["CO2"].id, class_id=ws.cls.id))

    # Add second assessment (Mini Project, marks-only)
    proj = make_assessment(db_session, class_id=ws.cls.id, name="Mini Project", type="Project", total_marks=10)
    db_session.commit()

    # Upload marks for MT 1: Asha (60001) and Bala (60002)
    rows_mt1 = [
        _row("60001", "1", "Asha", 0.8, 0.5, "AB", 5, 1, None, None),
        _row("60002", "2", "Bala", 0.79, 1.5, 1.5, None, None, None, 4),
    ]
    up1 = _upload_marks(client, db_session, ws.aid, rows_mt1)
    _generate_attainment(client, ws.aid, up1)

    # Upload marks for Mini Project: Asha (60001) and Chen (60003) -> Chen missing from MT1, Bala missing from Mini Project
    rows_proj = [
        ["60001", "1", "Asha", 8],
        ["60003", "3", "Chen", 9],
    ]
    up2 = _upload_marks(client, db_session, str(proj.id), rows_proj)
    _generate_attainment(client, str(proj.id), up2)

    # Both are calculated -> Status can_generate is True
    status = client.get(f"{API}/classes/{ws.cls.id}/report/status").json()
    assert status["can_generate"] is True
    assert status["pending_assessments"] == []

    # Generate Class Report
    gen_res = client.post(f"{API}/classes/{ws.cls.id}/report")
    assert gen_res.status_code == 201, gen_res.text
    gen_data = gen_res.json()
    assert gen_data["class_id"] == str(ws.cls.id)
    assert gen_data["file_name"].endswith(".xlsx")
    assert gen_data["file_size"] > 0

    # Download Class Report
    down_res = client.get(f"{API}/classes/{ws.cls.id}/report/download")
    assert down_res.status_code == 200
    assert "spreadsheetml.sheet" in down_res.headers["content-type"]
    wb_bytes = down_res.content

    # Inspect with openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(wb_bytes), data_only=False)
    sheet_names = wb.sheetnames

    # Check required sheets
    expected_sheets = [
        "Course Details",
        "Mapping (POs+SOs)",
        "Assessment Tools(List)",
        "MT 1(Details & Grades)",
        "Mini Project(Details & Grades)",
        "CO Attainment Analysis",
    ]
    for s in expected_sheets:
        assert s in sheet_names, f"Missing sheet: {s}"

    # Assert no survey sheets exist
    assert "Survey Questions Mapping to COs" not in sheet_names
    assert "Course feedback survey analysis" not in sheet_names

    # Check student union in "CO Attainment Analysis"
    co_analysis = wb["CO Attainment Analysis"]
    # Column A has SAP IDs starting at row 5 for the 3 distinct students
    sap_ids = [str(co_analysis.cell(row=r, column=1).value) for r in (5, 6, 7)]
    # All 3 students should be present: Asha, Bala, Chen
    assert set(sap_ids) == {"60001", "60002", "60003"}

    # Check student counts on class and assessment cards
    cls_res = client.get(f"{API}/classes/{ws.cls.id}").json()
    assert cls_res["student_count"] == 3
    assert cls_res["strength"] == 3

    card1 = client.get(f"{API}/assessments/{ws.aid}").json()
    assert card1["student_count"] == 2
    assert card1["co_percentage"] is not None

    card2 = client.get(f"{API}/assessments/{proj.id}").json()
    assert card2["student_count"] == 2
    assert card2["co_percentage"] is not None

    # Check audit log
    audit_entries = db_session.scalars(
        select(AuditLog).where(
            AuditLog.class_id == ws.cls.id,
            AuditLog.action.in_(["report.class_generate", "report.class_download"]),
        )
    ).all()
    actions = {e.action for e in audit_entries}
    assert "report.class_generate" in actions
    assert "report.class_download" in actions


# ══════════════════════════════════════════════════════════════════════════════
# 3. Formula Evaluation via Pycel (Engine Parity)
# ══════════════════════════════════════════════════════════════════════════════

def test_pycel_formula_evaluation_matches_engine(client: TestClient, db_session: Session, ws):
    """Evaluates workbook formulas with pycel and asserts final CO %, PO %, and question % match engine numbers."""
    po1 = ProgramOutcome(course_policy_id=ws.policy.id, code="PO1", description="PO1")
    pso1 = ProgramSpecificOutcome(course_policy_id=ws.policy.id, code="PSO1", description="PSO1")
    db_session.add_all([po1, pso1])
    db_session.flush()

    db_session.add_all([
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO1"].id, po_id=po1.id, strength=3),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, po_id=po1.id, strength=1),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, pso_id=pso1.id, strength=2),
    ])

    proj = make_assessment(db_session, class_id=ws.cls.id, name="Mini Project", type="Project", total_marks=10)
    db_session.commit()

    # Upload MT 1
    rows_mt1 = [
        _row("60001", "1", "Asha", 0.8, 0.5, "AB", 5, 1, None, None),
        _row("60002", "2", "Bala", 0.79, 1.5, 1.5, None, None, None, 4),
    ]
    up1 = _upload_marks(client, db_session, ws.aid, rows_mt1)
    calc1 = _generate_attainment(client, ws.aid, up1)

    # Upload Mini Project
    rows_proj = [
        ["60001", "1", "Asha", 8],
        ["60002", "2", "Bala", 2],
    ]
    up2 = _upload_marks(client, db_session, str(proj.id), rows_proj)
    calc2 = _generate_attainment(client, str(proj.id), up2)

    # Generate Class Report
    res = client.post(f"{API}/classes/{ws.cls.id}/report")
    assert res.status_code == 201

    down_res = client.get(f"{API}/classes/{ws.cls.id}/report/download")
    wb_bytes = down_res.content

    # Save to temp file for pycel
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        f.write(wb_bytes)
        temp_path = f.name

    try:
        compiler = ExcelCompiler(filename=temp_path)

        wb_check = openpyxl.load_workbook(temp_path, data_only=False)

        # 1. Check MT 1 sheet formulas
        sheet_mt1 = "MT 1(Details & Grades)"
        ws_mt1 = wb_check[sheet_mt1]

        r_passing_mt1 = None
        r_attempting_mt1 = None
        r_pct_mt1 = None
        col_q1a_letter = "C"

        for r in range(1, 50):
            val = ws_mt1.cell(row=r, column=2).value
            if val == "Students passing the Question":
                r_passing_mt1 = r
            elif val == "Students attempting the Question":
                r_attempting_mt1 = r
            elif val == "% Attainment":
                r_pct_mt1 = r
            # Check for Q1(a) column in headers
            for c in range(3, 15):
                if ws_mt1.cell(row=r, column=c).value == "Q1(a)":
                    col_q1a_letter = openpyxl.utils.get_column_letter(c)

        assert r_passing_mt1 is not None, "Students passing row not found in MT 1"
        assert r_attempting_mt1 is not None, "Students attempting row not found in MT 1"
        assert r_pct_mt1 is not None, "% Attainment row not found in MT 1"

        # Question Q1(a): Asha mark 0.8 >= 0.8 (attained), Bala mark 0.79 < 0.8 (not attained)
        # Attempted = 2, Passing = 1, % = 50.0
        q1a_passing = compiler.evaluate(f"'{sheet_mt1}'!{col_q1a_letter}{r_passing_mt1}")
        q1a_attempting = compiler.evaluate(f"'{sheet_mt1}'!{col_q1a_letter}{r_attempting_mt1}")
        q1a_pct = compiler.evaluate(f"'{sheet_mt1}'!{col_q1a_letter}{r_pct_mt1}")

        assert q1a_attempting == 2
        assert q1a_passing == 1
        assert _close(q1a_pct, 50.0)

        # 2. Check CO Attainment Analysis sheet formulas
        sheet_analysis = "CO Attainment Analysis"
        ws_an = wb_check[sheet_analysis]

        # Find the ICA table's weighted row (M2.3b)
        r_final = None
        for r in range(1, 40):
            if ws_an.cell(row=r, column=1).value == "Weighted average % Attainment":
                r_final = r
                break
        assert r_final is not None, "Weighted average % Attainment row not found"

        # Evaluate Final CO1 and CO2
        # CO1 is in column C (column 3), CO2 is in column D (column 4)
        final_co1_val = compiler.evaluate(f"'{sheet_analysis}'!C{r_final}")
        final_co2_val = compiler.evaluate(f"'{sheet_analysis}'!D{r_final}")

        # Compute engine class attainment
        class_res = client.get(f"{API}/classes/{ws.cls.id}/attainment").json()
        class_cos = {c["code"]: c["percentage"] for c in class_res["course_outcomes"]}

        assert _close(final_co1_val, class_cos["CO1"])
        assert _close(final_co2_val, class_cos["CO2"])

        # Find rows for PO1 and PSO1 in PO/PSO table
        r_po1 = None
        r_pso1 = None
        for r in range(r_final + 1, 50):
            val = ws_an.cell(row=r, column=1).value
            if val == "PO1":
                r_po1 = r
            elif val == "PSO1":
                r_pso1 = r

        assert r_po1 is not None, "PO1 row not found"
        assert r_pso1 is not None, "PSO1 row not found"

        po1_val = compiler.evaluate(f"'{sheet_analysis}'!B{r_po1}")
        pso1_val = compiler.evaluate(f"'{sheet_analysis}'!B{r_pso1}")

        class_pos = {p["code"]: p["percentage"] for p in class_res["program_outcomes"]}
        class_psos = {p["code"]: p["percentage"] for p in class_res["program_specific_outcomes"]}

        assert _close(po1_val, class_pos["PO1"])
        assert _close(pso1_val, class_psos["PSO1"])

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


# ══════════════════════════════════════════════════════════════════════════════
# 4. Template Protection and Rejection Message
# ══════════════════════════════════════════════════════════════════════════════

def test_every_computed_cell_is_a_formula_and_matches_the_engine(
    client: TestClient, db_session: Session, ws, tmp_path, monkeypatch,
):
    """NEW-16b: every cell the engine computes is a formula (threshold from the
    Settings cell, never a constant), and pycel gives the engine's numbers for
    each question %, each assessment's CO %, the final CO % and the PO / PSO %."""
    from services import class_report_service
    monkeypatch.setattr(class_report_service, "OUTPUT_DIR", tmp_path)

    po1 = ProgramOutcome(course_policy_id=ws.policy.id, code="PO1", description="PO1")
    po2 = ProgramOutcome(course_policy_id=ws.policy.id, code="PO2", description="PO2")  # unmapped
    pso1 = ProgramSpecificOutcome(course_policy_id=ws.policy.id, code="PSO1", description="PSO1")
    db_session.add_all([po1, po2, pso1])
    db_session.flush()
    db_session.add_all([
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO1"].id, po_id=po1.id, strength=3),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, po_id=po1.id, strength=1),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, pso_id=pso1.id, strength=2),
    ])
    proj = make_assessment(db_session, class_id=ws.cls.id, name="Mini Project", type="Project", total_marks=10)
    # The Mini Project tests CO1 only: CO2 is MT 1's alone, in its CO table and the weighted average
    db_session.add(AssessmentCourseOutcome(assessment_id=proj.id, co_id=ws.cos["CO1"].id, class_id=ws.cls.id))
    db_session.commit()

    calc_mt1 = _generate_attainment(client, ws.aid, _upload_marks(client, db_session, ws.aid, [
        _row("60001", "1", "Asha", 0.8, 0.6, "AB", 5, 1, None, None),
        _row("60002", "2", "Bala", 0.79, 1.5, 1.5, None, None, None, 4),
        _row("60003", "3", "Chen", 2, 0.5, 0.6, None, 2.5, None, 1.9),
    ]))
    calc_proj = _generate_attainment(client, str(proj.id), _upload_marks(client, db_session, str(proj.id), [
        ["60001", "1", "Asha", 8], ["60002", "2", "Bala", 3.9], ["60004", "4", "Devi", "AB"],
    ]))
    assert client.post(f"{API}/classes/{ws.cls.id}/report").status_code == 201
    content = client.get(f"{API}/classes/{ws.cls.id}/report/download").content
    path = os.path.join(tmp_path, "class.xlsx")
    with open(path, "wb") as f:
        f.write(content)
    wb = openpyxl.load_workbook(path)
    compiler = ExcelCompiler(filename=path)

    assert wb["Settings"]["B1"].value == 0.4
    # Nothing copied from the DLD template: no constant cut-off, hard-coded divisor or 0.4
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    where = f"{sheet.title}!{cell.coordinate}: {cell.value}"
                    assert "0.4" not in cell.value, where
                    assert not re.search(r'">=\s*\d', cell.value), where
                    assert not re.search(r"/\s*\d", cell.value), where

    def engine_values(calc_id):
        q_pct = {
            qa.question.question_no: qa.attainment_percentage
            for qa in db_session.scalars(select(QuestionAttainment).where(QuestionAttainment.calculation_id == calc_id))
        }
        co_pct = {
            ca.course_outcome.code: ca.attainment_percentage
            for ca in db_session.scalars(select(COAttainment).where(COAttainment.calculation_id == calc_id))
        }
        return q_pct, co_pct

    for sheet_name, calc in (("MT 1(Details & Grades)", calc_mt1), ("Mini Project(Details & Grades)", calc_proj)):
        sheet = wb[sheet_name]
        q_pct, co_pct = engine_values(calc["id"])
        labels = {sheet.cell(r, 2).value: r for r in range(1, sheet.max_row + 1)}
        header = next(r for r in range(1, sheet.max_row + 1) if sheet.cell(r, 1).value == "SAP ID")
        columns = [
            c for c in range(3, sheet.max_column + 1)
            if sheet.cell(header, c).value not in (None, "Total", "Absent")
            and not str(sheet.cell(header, c).value).startswith("Attempted ")
        ]
        assert columns, sheet_name
        for c in columns:
            for label in ("Students passing the Question", "Students attempting the Question", "% Attainment"):
                cell = sheet.cell(labels[label], c)
                assert cell.data_type == "f", f"{sheet_name} {label} {cell.coordinate}"
            assert sheet.cell(labels["% Attainment"], c).number_format == "0.00"
            question_no = sheet.cell(header, c).value
            value = compiler.evaluate(f"'{sheet_name}'!{sheet.cell(labels['% Attainment'], c).coordinate}")
            assert _close(value if value != "" else None, q_pct.get(question_no)), (sheet_name, question_no, value)
        # The question block's labels, in order, in column B
        q_row = labels["Question No."]
        assert [sheet.cell(q_row + i, 2).value for i in range(5)] == [
            "Question No.", "COs", "Students passing the Question", "Students attempting the Question", "% Attainment",
        ]
        # CO summary (horizontal): the name in capitals, 'COs', 'Average % Attainment'
        average_row = next(r for r in range(1, sheet.max_row + 1) if sheet.cell(r, 3).value == "Average % Attainment")
        assert sheet.cell(average_row - 2, 3).value == sheet_name.split("(")[0].upper()
        assert sheet.cell(average_row - 1, 3).value == "COs"
        shown = {}
        for c in range(4, sheet.max_column + 1):
            code = sheet.cell(average_row - 1, c).value
            if code:
                shown[code] = sheet.cell(average_row, c)
        # Only the COs the card tests
        assert sorted(shown) == sorted(co_pct), (sheet_name, sorted(shown), sorted(co_pct))
        for code, cell in shown.items():
            assert cell.data_type == "f" and cell.number_format == "0.00"
            assert _close(compiler.evaluate(f"'{sheet_name}'!{cell.coordinate}"), co_pct[code]), (sheet_name, code)
    assert "CO2" not in [c.value for c in wb["Mini Project(Details & Grades)"][average_row - 1]]

    # Marks-only max marks is the card's, not its weight: 3.9 >= 0.4 x 10 is not
    proj_sheet = wb["Mini Project(Details & Grades)"]
    max_row = next(r for r in range(1, proj_sheet.max_row + 1) if proj_sheet.cell(r, 2).value == "Max Marks")
    assert proj_sheet.cell(max_row, 3).value == 10

    analysis = wb["CO Attainment Analysis"]
    rows = {analysis.cell(r, 1).value: r for r in range(1, analysis.max_row + 1)}
    # ICA: all assessments — one row per card, the CO % linked, blank where not tested
    header = rows["ICA: all assessments"] + 1
    assert [analysis.cell(header, c).value for c in range(1, 5)] == ["Assessment", "Weight (marks)", "CO1", "CO2"]
    assert analysis[f"B{rows['Mini Project']}"].value == 10
    assert analysis[f"C{rows['Mini Project']}"].data_type == "f"
    assert analysis[f"D{rows['Mini Project']}"].value is None
    for col in ("C", "D"):
        weighted = analysis[f"{col}{rows['Weighted average % Attainment']}"]
        assert weighted.data_type == "f" and "$B$" in weighted.value and weighted.number_format == "0.00"
    for code in ("PO1", "PO2", "PSO1"):
        assert analysis[f"B{rows[code]}"].data_type == "f", code
    class_res = client.get(f"{API}/classes/{ws.cls.id}/attainment").json()
    expected = {o["code"]: o["percentage"] for o in [
        *class_res["course_outcomes"], *class_res["program_outcomes"], *class_res["program_specific_outcomes"],
    ]}
    assert _close(compiler.evaluate(f"'CO Attainment Analysis'!C{rows['Weighted average % Attainment']}"), expected["CO1"])
    assert _close(compiler.evaluate(f"'CO Attainment Analysis'!D{rows['Weighted average % Attainment']}"), expected["CO2"])
    assert _close(compiler.evaluate(f"'CO Attainment Analysis'!B{rows['PO1']}"), expected["PO1"])
    assert _close(compiler.evaluate(f"'CO Attainment Analysis'!B{rows['PSO1']}"), expected["PSO1"])
    assert compiler.evaluate(f"'CO Attainment Analysis'!B{rows['PO2']}") in ("", None) and expected["PO2"] is None


def test_template_lock_structure_and_rejection_message(client: TestClient, ws):
    """Verifies lockStructure=True and standardized rejection message on copy."""
    # Download template
    res = client.get(f"{API}/assessments/{ws.aid}/marks-template.xlsx")
    assert res.status_code == 200

    wb = openpyxl.load_workbook(io.BytesIO(res.content))
    # Structure must be locked
    assert wb.security.lockStructure is True

    # Create a fresh workbook without the signed meta sheet
    fake_wb = openpyxl.Workbook()
    ws_sheet = fake_wb.active
    ws_sheet.title = "Marks"
    ws_sheet.append(["SAP ID", "Roll No", "Student Name", "Marks"])
    ws_sheet.append(["60001", "1", "Asha", 15])

    fake_bytes = io.BytesIO()
    fake_wb.save(fake_bytes)
    fake_bytes.seek(0)

    # Upload fresh workbook
    upload_res = _post(client, ws.aid, fake_bytes.getvalue(), dry_run=False)
    assert upload_res.status_code == 422
    err_msg = upload_res.json()["error"]["message"]
    assert err_msg == "Use the template downloaded from AttainX for this assessment and upload the same file after filling it in."
