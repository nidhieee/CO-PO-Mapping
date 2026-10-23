"""M2.7b: class workbook format — Details sheets scroll (NEW-26), each card's
block of the consolidated table in its own colour, and an overall CO table
with two charts on "CO Attainment Analysis". Nothing else changes (the
other class-report tests cover the rest).

The class of test_m26: MT 1 (the T3.2 paper) and Mini Project (marks only).
"""

import io
import os
import sys

import openpyxl
import pytest
from fastapi.testclient import TestClient
from openpyxl.utils import get_column_letter
from pycel import ExcelCompiler
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from modules.report.class_workbook_generator import BLOCK_COLOURS  # noqa: E402
from services import class_report_service, report_service  # noqa: E402
from tests.test_m26_verify import _class  # noqa: E402
from tests.test_t32_marks_template import ws  # noqa: E402, F401

API = "/api/v1"
SHEET = "CO Attainment Analysis"


@pytest.fixture(autouse=True)
def reports_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(report_service, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(class_report_service, "OUTPUT_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def workbook(client: TestClient, db_session: Session, ws):  # noqa: F811
    _class(client, db_session, ws)
    assert client.post(f"{API}/classes/{ws.cls.id}/report").status_code == 201
    content = client.get(f"{API}/classes/{ws.cls.id}/report/download").content
    return ws, content, openpyxl.load_workbook(io.BytesIO(content))


def _fill(cell) -> str:
    return (cell.fill.fgColor.rgb or "")[-6:] if cell.fill and cell.fill.fill_type else ""


def _row_of(sheet, text: str, col: int = 1) -> int:
    return next(r for r in range(1, sheet.max_row + 1) if sheet.cell(r, col).value == text)


def test_details_sheets_freeze_only_the_header(workbook):
    _, _, wb = workbook
    details = [name for name in wb.sheetnames if "(Details & Grades)" in name]
    assert details == ["MT 1(Details & Grades)", "Mini Project(Details & Grades)"]   # paper and marks-only
    for name in details:
        sheet = wb[name]
        assert sheet.freeze_panes == "A3", name
        assert not sheet.protection.sheet, name
        assert not any(dim.hidden for dim in sheet.row_dimensions.values()), name


def test_each_card_block_has_its_own_colour(workbook):
    _, _, wb = workbook
    sheet = wb[SHEET]
    students = [r for r in range(5, sheet.max_row + 1) if sheet.cell(r, 1).value and str(sheet.cell(r, 1).value).isdigit()]
    last = max(students)
    # The blocks: MT 1 = 7 leaves (C..I), Mini Project = 1 column (J)
    assert sheet.cell(1, 3).value == "MT 1" and sheet.cell(1, 10).value == "Mini Project"
    blocks = {"MT 1": range(3, 10), "Mini Project": range(10, 11)}
    seen = []
    for name, cols in blocks.items():
        # Row 1 is the merged name header: its top-left cell carries the fill
        colours = {_fill(sheet.cell(1, cols[0]))}
        colours |= {_fill(sheet.cell(r, c)) for r in range(2, last + 1) for c in cols}
        assert len(colours) == 1, (name, colours)
        seen.append(colours.pop())
    assert seen == [BLOCK_COLOURS[0], BLOCK_COLOURS[1]]        # green, then yellow
    assert seen[0] != seen[1]
    # SAP ID / Name columns keep their style
    assert _fill(sheet.cell(4, 1)) == "D9EAD3" and _fill(sheet.cell(5, 1)) == "FFF2CC"
    # The rows under the table keep theirs too
    attempting = _row_of(sheet, "Students attempting", 2)
    assert _fill(sheet.cell(attempting, 3)) == "FFF2CC"


def test_overall_co_table_links_the_weighted_row(client: TestClient, workbook, tmp_path):
    ws_, content, wb = workbook
    sheet = wb[SHEET]
    weighted = _row_of(sheet, "Weighted average % Attainment")
    header = _row_of(sheet, "Course Outcome")
    assert header > _row_of(sheet, "ICA: all assessments") and header > weighted
    assert sheet.cell(header, 2).value == "CO Attainment %"
    codes = [sheet.cell(header + 1 + i, 1).value for i in range(2)]
    assert codes == ["CO1", "CO2"] and sheet.cell(header + 3, 1).value in (None, "")
    cos_header = _row_of(sheet, "Assessment")
    path = os.path.join(tmp_path, "class.xlsx")
    with open(path, "wb") as f:
        f.write(content)
    compiler = ExcelCompiler(filename=path)
    dashboard = {c["code"]: c["percentage"] for c in client.get(f"{API}/classes/{ws_.cls.id}/attainment").json()["course_outcomes"]}
    for i, code in enumerate(codes):
        cell = sheet.cell(header + 1 + i, 2)
        col = next(c for c in range(3, sheet.max_column + 1) if sheet.cell(cos_header, c).value == code)
        assert cell.value == f"={get_column_letter(col)}${weighted}"
        assert cell.number_format == "0.00" and _fill(cell) == "9DC3E6"
        value = compiler.evaluate(f"'{SHEET}'!B{header + 1 + i}")
        assert abs(float(value) - float(dashboard[code])) <= 0.01, (code, value, dashboard[code])


def test_two_charts(workbook):
    _, _, wb = workbook
    sheet = wb[SHEET]
    charts = sheet._charts
    assert len(charts) == 2

    def title(chart) -> str:
        return "".join(run.t for p in chart.title.tx.rich.p for run in (p.r or []))

    overall, direct = charts
    assert title(overall) == "CO Attainment" and title(direct) == "CO Attainment through Direct Access Tool"
    assert (overall.y_axis.scaling.min, overall.y_axis.scaling.max) == (0, 100) and overall.legend is None
    assert len(overall.series) == 1
    assert (direct.y_axis.scaling.min, direct.y_axis.scaling.max) == (0, 120)
    assert direct.legend.position == "b"
    # One series per CO, the assessments as categories
    header = _row_of(sheet, "Assessment")
    first, last = header + 1, _row_of(sheet, "Weighted average % Attainment") - 1
    assert len(direct.series) == 2
    def ref(text: str) -> str:
        return text.replace("$", "")

    assert [ref(s.tx.strRef.f) for s in direct.series] == [f"'{SHEET}'!C{header}", f"'{SHEET}'!D{header}"]
    assert [ref(s.val.numRef.f) for s in direct.series] == [f"'{SHEET}'!C{first}:C{last}", f"'{SHEET}'!D{first}:D{last}"]
    for s in direct.series:
        cat = s.cat.strRef or s.cat.numRef
        assert ref(cat.f) == f"'{SHEET}'!A{first}:A{last}"
    overall_header = _row_of(sheet, "Course Outcome")
    assert ref(overall.series[0].val.numRef.f) == f"'{SHEET}'!B{overall_header + 1}:B{overall_header + 2}"
    assert [sheet.cell(r, 1).value for r in range(first, last + 1)] == ["MT 1", "Mini Project"]
