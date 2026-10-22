"""M2.3: reports with live formulas, outcomes in natural order, no PSO block
when the course policy has none (NEW-16, NEW-17).

The per-assessment report is generated through the API on the T3.2 paper
(Q1(a), Q1(b)(i), Q1(b)(ii), Q2, Q3(a), Q3(b), Q4; optional group Q2–Q4)
with Q4 tagged CO1 and CO2, and marks with blanks and AB. pycel evaluates
the workbook and the results are compared with the engine's stored ones.
"""

import io
import os
import re
import sys
from decimal import Decimal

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
    AttainmentCalculation,
    COAttainment,
    COPOMapping,
    CourseOutcome,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    QuestionAttainment,
    QuestionCOMapping,
)
from modules.report.class_workbook_generator import generate_class_attainment_workbook  # noqa: E402
from modules.report.report_generator import NO_PSOS_NOTE, ReportContext, ReportOutcome, generate_report  # noqa: E402
from services import class_report_service, report_service  # noqa: E402
from services.question_numbers import outcome_sort_key  # noqa: E402
from tests.conftest import fill_template, set_review  # noqa: E402
from tests.test_t32_marks_template import _download, _post, _row, ws  # noqa: E402, F401

API = "/api/v1"

# Columns: Q1(a) 2, Q1(b)(i) 1.5, Q1(b)(ii) 1.5, Q2 5, Q3(a) 2.5, Q3(b) 2.5, Q4 5
ROWS = [
    _row("60001", "1", "Asha", 0.8, 0.6, "AB", 5, 1, None, None),
    _row("60002", "2", "Bala", 0.79, 1.5, 1.5, None, None, None, 4),
    _row("60003", "3", "Chen", 2, 0.5, 0.6, None, 2.5, None, 1.9),
    _row("60004", "4", "Devi", "AB", "AB", "AB", None, None, None, None),
]


@pytest.fixture(autouse=True)
def reports_dir(tmp_path, monkeypatch):
    """Report files go to a temporary folder, not backend/output/reports."""
    monkeypatch.setattr(report_service, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(class_report_service, "OUTPUT_DIR", tmp_path)
    return tmp_path


def _close(a, b, tol=1e-2) -> bool:
    if a in (None, "") or b is None:
        return a in (None, "") and b is None
    return abs(float(a) - float(b)) <= tol


def _calculate(client: TestClient, db_session: Session, aid: str, rows: list) -> str:
    response = _post(client, aid, fill_template(_download(client, aid), rows), dry_run=False)
    assert response.status_code == 201, response.text
    set_review(db_session, assessment_id=aid, marks=True)
    upload_id = response.json()["marks_upload"]["id"]
    calc = client.post(f"{API}/assessments/{aid}/attainment-calculations", json={"marks_upload_id": upload_id})
    assert calc.status_code == 201, calc.text
    return calc.json()["id"]


def _report_bytes(client: TestClient, calc_id: str, policy_id) -> bytes:
    created = client.post(
        f"{API}/attainment-calculations/{calc_id}/reports",
        params={"course_policy_id": str(policy_id), "regenerate": "true"},
    )
    assert created.status_code == 201, created.text
    download = client.get(f"{API}/reports/{created.json()['id']}/download")
    assert download.status_code == 200
    return download.content


def _compiler(content: bytes, tmp_path, name: str = "report.xlsx") -> ExcelCompiler:
    path = os.path.join(tmp_path, name)
    with open(path, "wb") as f:
        f.write(content)
    return ExcelCompiler(filename=path)


@pytest.fixture
def generated(client: TestClient, db_session: Session, ws):
    """The T3.2 paper with Q4 tagged CO1 and CO2, an untested CO3, POs saved out of order
    (PO10, PO2, PO1) and no PSOs, marks with blanks and AB, calculated."""
    q4 = db_session.scalar(select(Question).where(Question.assessment_id == ws.assessment.id, Question.question_no == "Q4"))
    db_session.add(QuestionCOMapping(question_id=q4.id, co_id=ws.cos["CO2"].id, class_id=ws.cls.id))
    # A CO of the course policy the paper does not test: no column in its CO summary
    db_session.add(CourseOutcome(course_policy_id=ws.policy.id, class_id=ws.cls.id, code="CO3", description="CO3"))
    pos = {}
    for order, code in enumerate(("PO10", "PO2", "PO1")):
        pos[code] = ProgramOutcome(course_policy_id=ws.policy.id, code=code, description=code, display_order=order)
        db_session.add(pos[code])
    db_session.flush()
    db_session.add_all([
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO1"].id, po_id=pos["PO1"].id, strength=3),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, po_id=pos["PO10"].id, strength=2),
    ])
    db_session.commit()
    calc_id = _calculate(client, db_session, ws.aid, ROWS)
    return ws, calc_id


def _engine(db_session: Session, calc_id: str) -> tuple[dict, dict]:
    """(question_no -> %, CO code -> %) as the engine stored them."""
    question_pct = {
        qa.question.question_no: qa.attainment_percentage
        for qa in db_session.scalars(select(QuestionAttainment).where(QuestionAttainment.calculation_id == calc_id))
    }
    co_pct = {
        ca.course_outcome.code: ca.attainment_percentage
        for ca in db_session.scalars(select(COAttainment).where(COAttainment.calculation_id == calc_id))
    }
    return question_pct, co_pct


# ══════════════════════════════════════════════════════════════════════════════
# NEW-16a / M2.3b: the per-assessment report — DLD layout, live formulas
# ══════════════════════════════════════════════════════════════════════════════

BLOCK_LABELS = [
    "Question No.", "COs", "Students passing the Question", "Students attempting the Question", "% Attainment",
]
QUESTION_COLS = "CDEFGHI"  # Q1(a), Q1(b)(i), Q1(b)(ii), Q2, Q3(a), Q3(b), Q4
PASSING, ATTEMPTING, PCT, AVERAGE_ROW = 5, 6, 7, 11


def _formulas(wb) -> list[str]:
    return [c.value for sheet in wb.worksheets for row in sheet.iter_rows() for c in row if c.data_type == "f"]


def assert_no_template_formula(wb) -> None:
    """Nothing copied from the DLD template: no constant cut-off (">=0.8"),
    no hard-coded divisor (/7) and no 0.4 inside a formula."""
    for formula in _formulas(wb):
        assert not re.search(r'">=\s*\d', formula), formula
        assert not re.search(r"/\s*\d", formula), formula
        assert "0.4" not in formula, formula


def test_per_assessment_report_sheets_and_formulas(client: TestClient, db_session: Session, generated):
    ws_, calc_id = generated
    wb = openpyxl.load_workbook(io.BytesIO(_report_bytes(client, calc_id, ws_.policy.id)))
    assert wb.sheetnames == ["Course Details", "Mapping (POs+SOs)", "Attainment", "Marks", "QMap", "Settings", "Workings"]
    assert wb["Workings"].sheet_state == "hidden"
    # One threshold cell, named
    assert wb["Settings"]["B1"].value == 0.4
    assert "Threshold" in wb.defined_names

    marks = wb["Marks"]
    assert [c.value for c in marks[1]][:10] == [
        "SAP ID", "Roll no", "Name", "Q1(a)", "Q1(b)(i)", "Q1(b)(ii)", "Q2", "Q3(a)", "Q3(b)", "Q4",
    ]
    assert [marks.cell(2, c).value for c in range(4, 11)] == [2, 1.5, 1.5, 5, 2.5, 2.5, 5]
    assert marks.cell(3, 10).value == "CO1, CO2"
    # As stored: a number, AB or blank
    assert [marks.cell(4, c).value for c in range(1, 11)] == ["60001", "1", "Asha", 0.8, 0.6, "AB", 5, 1, None, None]
    assert [marks.cell(7, c).value for c in range(4, 8)] == ["AB", "AB", "AB", None]

    # QMap: one row per CO, the questions across in the Attainment column order
    qmap = wb["QMap"]
    assert [c.value for c in qmap[1]] == ["CO \\ Question", "Q1(a)", "Q1(b)(i)", "Q1(b)(ii)", "Q2", "Q3(a)", "Q3(b)", "Q4"]
    assert [c.value for c in qmap[2]] == ["CO1", 1, 0, 1, 0, 1, 0, 1]
    assert [c.value for c in qmap[3]] == ["CO2", 0, 1, 0, 1, 0, 1, 1]

    sheet = wb["Attainment"]
    # Question block: labels in column B in this order, one column per question from C
    assert [sheet.cell(r, 2).value for r in range(3, 8)] == BLOCK_LABELS
    assert [sheet[f"{c}3"].value for c in QUESTION_COLS] == [
        "Q1(a)", "Q1(b)(i)", "Q1(b)(ii)", "Q2", "Q3(a)", "Q3(b)", "Q4",
    ]
    assert sheet["I4"].value == "CO1, CO2"
    for col in QUESTION_COLS:
        for row in (PASSING, ATTEMPTING, PCT):
            assert sheet[f"{col}{row}"].data_type == "f", f"{col}{row} = {sheet[f'{col}{row}'].value!r}"
        assert "Settings!$B$1" in sheet[f"{col}{PASSING}"].value
        assert sheet[f"{col}{PCT}"].number_format == "0.00"
    # CO summary: the name in capitals, only the COs the paper tests (not the CP's CO3)
    assert sheet["C9"].value == "MT 1"
    assert [sheet.cell(10, c).value for c in range(3, 7)] == ["COs", "CO1", "CO2", None]
    assert sheet["C11"].value == "Average % Attainment"
    for col in "DE":
        assert sheet[f"{col}{AVERAGE_ROW}"].data_type == "f" and sheet[f"{col}{AVERAGE_ROW}"].number_format == "0.00"
    assert_no_template_formula(wb)


def test_per_assessment_report_matches_the_engine_and_follows_the_marks(
    client: TestClient, db_session: Session, generated, tmp_path,
):
    ws_, calc_id = generated
    content = _report_bytes(client, calc_id, ws_.policy.id)
    question_pct, co_pct = _engine(db_session, calc_id)
    compiler = _compiler(content, tmp_path)

    sheet = openpyxl.load_workbook(io.BytesIO(content))["Attainment"]
    for col in QUESTION_COLS:
        no = sheet[f"{col}3"].value
        value = compiler.evaluate(f"Attainment!{col}{PCT}")
        assert _close(value, question_pct.get(no)), (no, value, question_pct.get(no))
    for col, code in (("D", "CO1"), ("E", "CO2")):
        assert _close(compiler.evaluate(f"Attainment!{col}{AVERAGE_ROW}"), co_pct[code]), code

    # Q1(b)(i): 0.6 >= 0.4 x 1.5 (rounding), 1.5, 0.5 -> 2 of 3 (Devi, AB only, is absent);
    # Q3(b): Asha and Chen answered Q3(a) and left Q3(b) blank -> attempted with 0 (M2.3c)
    assert _close(compiler.evaluate(f"Attainment!D{PCT}"), Decimal(200) / 3)
    assert compiler.evaluate(f"Attainment!H{ATTEMPTING}") == 2
    assert _close(compiler.evaluate(f"Attainment!H{PCT}"), 0)

    # One mark changed in Marks: Asha's Q1(a) 0.8 -> 0 drops Q1(a) from 2 of 3 to 1 of 3
    wb = openpyxl.load_workbook(io.BytesIO(content))
    wb["Marks"]["D4"] = 0
    buffer = io.BytesIO()
    wb.save(buffer)
    changed = _compiler(buffer.getvalue(), tmp_path, "changed.xlsx")
    assert _close(compiler.evaluate(f"Attainment!C{PCT}"), Decimal(200) / 3)
    assert _close(changed.evaluate(f"Attainment!C{PCT}"), Decimal(100) / 3)
    before_co1 = compiler.evaluate(f"Attainment!D{AVERAGE_ROW}")
    after_co1 = changed.evaluate(f"Attainment!D{AVERAGE_ROW}")
    co1_questions = ["Q1(a)", "Q1(b)(ii)", "Q3(a)", "Q4"]
    expected = [Decimal(100) / 3 if no == "Q1(a)" else question_pct[no] for no in co1_questions]
    assert not _close(before_co1, after_co1)
    assert _close(after_co1, sum(expected) / len(expected))


# ══════════════════════════════════════════════════════════════════════════════
# NEW-17: natural PO order, no PSO block when there are none
# ══════════════════════════════════════════════════════════════════════════════

def test_pos_in_natural_order_in_reports_and_the_api(client: TestClient, db_session: Session, generated):
    ws_, calc_id = generated
    expected = ["PO1", "PO2", "PO10"]

    policy = client.get(f"{API}/course-policies/{ws_.policy.id}").json()
    assert [p["code"] for p in policy["program_outcomes"]] == expected
    attainment = client.get(f"{API}/classes/{ws_.cls.id}/attainment").json()
    assert [p["code"] for p in attainment["program_outcomes"]] == expected

    mapping = openpyxl.load_workbook(io.BytesIO(_report_bytes(client, calc_id, ws_.policy.id)))["Mapping (POs+SOs)"]
    header_row = next(r for r in range(1, 30) if str(mapping.cell(r, 4).value or "").startswith("Mapping of COs"))
    assert [mapping.cell(header_row, c).value for c in range(5, 8)] == expected
    assert [mapping.cell(header_row + i, 1).value for i in range(3)] == expected

    assert client.post(f"{API}/classes/{ws_.cls.id}/report").status_code == 201
    workbook = openpyxl.load_workbook(io.BytesIO(client.get(f"{API}/classes/{ws_.cls.id}/report/download").content))
    class_mapping = workbook["Mapping (POs+SOs)"]
    assert [class_mapping.cell(2, c).value for c in range(5, 8)] == expected
    analysis = workbook["CO Attainment Analysis"]
    po_rows = [analysis.cell(r, 1).value for r in range(1, analysis.max_row + 1)]
    start = po_rows.index("PO1")
    assert po_rows[start:start + 3] == expected


def test_outcome_sort_key():
    codes = ["PO10", "PO2", "PO-3", "PO1", "PO12", "PO11", "PSO2", "PSO1"]
    assert sorted(codes, key=outcome_sort_key) == ["PO1", "PO2", "PO-3", "PO10", "PO11", "PO12", "PSO1", "PSO2"]


def _context(psos: list[ReportOutcome]) -> ReportContext:
    return ReportContext(
        course_name="DM",
        course_outcomes=[ReportOutcome("CO1", "c1"), ReportOutcome("CO2", "c2")],
        program_outcomes=[ReportOutcome("PO1", "p1"), ReportOutcome("PO2", "p2")],
        program_specific_outcomes=psos,
        co_po_mapping={"CO1": {"PO1": 3, "PSO1": 2}, "CO2": {"PO2": 1}},
    )


def _texts(sheet) -> list[str]:
    return [str(c.value) for row in sheet.iter_rows() for c in row if c.value is not None]


def test_per_assessment_report_pso_block():
    marks = {"questions": [], "students": [], "co_codes": []}
    without = openpyxl.load_workbook(io.BytesIO(generate_report(_context([]), [], [], marks=marks)))["Mapping (POs+SOs)"]
    assert without["A1"].value == NO_PSOS_NOTE
    others = [t for t in _texts(without) if t != NO_PSOS_NOTE]
    assert not any("Student Outcomes" in t or "Mapping of SOs" in t or "PSO" in t for t in others)

    with_psos = openpyxl.load_workbook(
        io.BytesIO(generate_report(_context([ReportOutcome("PSO1", "s1")]), [], [], marks=marks))
    )["Mapping (POs+SOs)"]
    texts = _texts(with_psos)
    assert NO_PSOS_NOTE not in texts
    assert with_psos["A1"].value == "Program Specific Outcomes:" and with_psos["A2"].value == "PSO1"
    assert with_psos["D2"].value == "Mapping of PSOs" and with_psos["E2"].value == "PSO1"
    assert with_psos["E3"].value == "M"  # CO1 -> PSO1 = 2


def _class_workbook(psos: list[dict]) -> openpyxl.Workbook:
    content = generate_class_attainment_workbook(
        program_name="CE", course_name="DM", semester="3", academic_year="2025-26", instructor="T",
        course_outcomes=[{"code": "CO1", "description": "c1"}],
        program_outcomes=[{"code": "PO1", "description": "p1"}],
        program_specific_outcomes=psos,
        co_po_mappings={"CO1": {"PO1": 3, "PSO1": 2}},
        assessment_scheme=[], assessments_data=[], all_students=[],
    )
    return openpyxl.load_workbook(io.BytesIO(content))


def test_class_workbook_pso_rows():
    without = _class_workbook([])
    for name in ("Mapping (POs+SOs)", "CO Attainment Analysis"):
        texts = _texts(without[name])
        assert NO_PSOS_NOTE in texts, name
        assert not any("PSO" in t for t in texts if t != NO_PSOS_NOTE), name

    with_psos = _class_workbook([{"code": "PSO1", "description": "s1"}])
    for name in ("Mapping (POs+SOs)", "CO Attainment Analysis"):
        texts = _texts(with_psos[name])
        assert NO_PSOS_NOTE not in texts and "PSO1" in texts, name
