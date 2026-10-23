"""M3.4 (P0-7, NEW-18, DEC-113): the evaluation scheme read from the PDF table.

The DM and SQA course policies in test_cp/ are read with pdfplumber (no LLM):
each printed column is one component with its marks and group, never merged
with its neighbour; the ICA total and the TEE make no card (DEC-91, DEC-95).
The LLM is only called when no table is found.
"""

import io
import os
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from modules.cp.assessment_scheme import build_assessment_components, map_assessment_type  # noqa: E402
from modules.cp.cp_extractor import extract_cp  # noqa: E402
from modules.cp.cp_parser_ai import parse_cp_ai  # noqa: E402
from modules.cp.scheme_table import printed_name, read_scheme_table, tee_from_text, vocabulary  # noqa: E402
from modules.report.class_workbook_generator import _write_assessment_tools_list  # noqa: E402

ROOT = Path(backend_dir).parent / "test_cp"
DM = ROOT / "CP_Discrete Mathematocs_III_ BTech MBA Tech _AY 2025-26.pdf"
SQA = ROOT / "Course Policy_SQA_SemVI_AY25-26.pdf"


@pytest.fixture(scope="module")
def dm():
    if not DM.exists():
        pytest.skip(f"{DM.name} is not in test_cp/")
    return extract_cp(DM.read_bytes(), DM.name)


@pytest.fixture(scope="module")
def sqa():
    if not SQA.exists():
        pytest.skip(f"{SQA.name} is not in test_cp/")
    return extract_cp(SQA.read_bytes(), SQA.name)


def _rows(extracted) -> list[tuple]:
    found = read_scheme_table(extracted["tables"], extracted["raw_text"])
    assert found is not None
    return [(r["assessment_type"], r["weightage"], r["group"]) for r in found["rows"]]


# ══════════════════════════════════════════════════════════════════════════════
# The real course policies
# ══════════════════════════════════════════════════════════════════════════════

def test_dm_scheme_keeps_every_column_with_its_group(dm):
    found = read_scheme_table(dm["tables"], dm["raw_text"])
    assert found["page"] == 8
    assert _rows(dm) == [
        ("Class Test-1", "10 marks", "Class Tests"),
        ("Class Test-2", "10 marks", "Class Tests"),
        ("Tutorial", "10 marks", "Term-work"),                      # P0-7: not merged into the next column
        ("Class Participation", "10 marks", "Term-work"),
        ("Presentation based on Application", "10 marks", "Term-work"),
        ("Internal Continuous Assessment (ICA)", "50 marks", None),
        ("Term End Examination (TEE)", "100 marks scaled to 50", None),  # from the text (page 9)
    ]
    cards, skipped = build_assessment_components(found["rows"])
    assert [(c["name"], c["type"], c["total_marks"], c["type_flagged"]) for c in cards] == [
        ("Class Test-1", "Mid-Term", Decimal(10), False),
        ("Class Test-2", "Mid-Term", Decimal(10), False),
        ("Tutorial", "Tutorial", Decimal(10), False),
        ("Class Participation", "Class Participation", Decimal(10), False),
        ("Presentation Based On Application", "Presentation", Decimal(10), False),
    ]
    assert skipped == ["Internal Continuous Assessment (ICA)", "Term End Examination (TEE)"]   # DEC-95, DEC-91


def test_sqa_scheme_with_a_weightage_row_and_a_tee_column(sqa):
    assert _rows(sqa) == [
        ("Lab Performance (Report Submissions)", "10 marks", None),
        ("Class Test (Test1)", "10 marks", None),
        ("Mini Project (Review paper writing)(Group activity max 3)", "10 marks", None),
        ("Class Test (Test2)", "10 marks", None),
        # Words broken across lines in the narrow cells are joined again
        ("Class Participation (Group Discussion, Class Assignments)", "5 marks", None),
        ("Case Study Presentation", "5 marks", None),
        ("ICA", "50 marks", None),
        ("TEE", "100 marks scaled to 50", None),
    ]
    found = read_scheme_table(sqa["tables"], sqa["raw_text"])
    cards, skipped = build_assessment_components(found["rows"])
    assert [c["type"] for c in cards] == ["Practical", "Mid-Term", "Project", "Mid-Term", "Class Participation", "Presentation"]
    assert sum(c["total_marks"] for c in cards) == 50 and skipped == ["ICA", "TEE"]


# ══════════════════════════════════════════════════════════════════════════════
# The parser on small tables (pure)
# ══════════════════════════════════════════════════════════════════════════════

def _tables(table: list[list]) -> list[dict]:
    return [{"page": 3, "tables": [table]}]


def test_no_scheme_table_is_none():
    co_po = [["CO", "PO1", "PO2"], ["CO1", "3", "2"], ["CO2", "1", ""]]
    assert read_scheme_table(_tables(co_po)) is None
    assert read_scheme_table([]) is None
    # One component is not a scheme table either
    assert read_scheme_table(_tables([["Assessment Component", "Quiz"], ["Marks", "10"]])) is None


def test_groups_span_their_columns_and_marks_in_brackets_are_dropped():
    table = [
        ["Internal Continuous Assessment (ICA) (40 Marks)", None, None, None, "TEE (60 Marks)"],
        ["", "Quizzes (10 Marks)", None, "Lab (30 Marks)", None],
        ["Assessment Component", "Quiz 1", "Quiz 2", "Lab Journal", ""],
        ["Max Marks", "05", "5", "30", ""],
    ]
    found = read_scheme_table(_tables(table))
    assert [(r["assessment_type"], r["weightage"], r["group"]) for r in found["rows"]] == [
        ("Quiz 1", "5 marks", "Quizzes"), ("Quiz 2", "5 marks", "Quizzes"), ("Lab Journal", "30 marks", "Lab"),
        ("Internal Continuous Assessment (ICA)", "40 marks", None), ("TEE", "60 marks", None),
    ]


def test_printed_names():
    words = vocabulary("Class Participation and group discussion")
    assert printed_name("Class\nTest-\n2") == "Class Test-2"
    assert printed_name("Presentation\nbased on\nApplication", words) == "Presentation based on Application"
    assert printed_name("Class\nParticip\nation\n(Group\nDiscussi\non)", words) == "Class Participation (Group Discussion)"
    assert printed_name("Mini Project\n(Review paper\nwriting\n)") == "Mini Project (Review paper writing)"


def test_tee_from_the_text():
    assert tee_from_text("Term End Examination (TEE) – (100 marks scaled down to 50)\nTEE conducted") == {
        "assessment_type": "Term End Examination (TEE)", "weightage": "100 marks scaled to 50", "rules": "", "group": None,
    }
    assert tee_from_text("No exam here.") is None


def test_type_rules():
    assert map_assessment_type("CT-1") == ("Mid-Term", False)
    assert map_assessment_type("CT 2") == ("Mid-Term", False)
    assert map_assessment_type("Tutorial") == ("Tutorial", False)
    assert map_assessment_type("Class Participation") == ("Class Participation", False)
    assert map_assessment_type("Mini Project") == ("Project", False)


# ══════════════════════════════════════════════════════════════════════════════
# The "Assessment scheme" step
# ══════════════════════════════════════════════════════════════════════════════

def _scheme_calls(fake_llm) -> int:
    return sum(1 for c in fake_llm.calls if c["schema"] and "assessment_scheme" in c["schema"].get("properties", {}))


def test_the_table_is_used_and_the_llm_is_not_called(dm, fake_llm):
    steps: list[str] = []
    parsed = parse_cp_ai(dm, progress=steps.append)
    assert steps == ["Course details", "Course outcomes", "Program outcomes", "CO-PO mapping", "Assessment scheme"]
    assert _scheme_calls(fake_llm) == 0
    assert parsed["assessment_scheme_source"] == {"source": "table", "page": 8}
    assert [r.get("group") for r in parsed["assessment_scheme"]][:5] == ["Class Tests"] * 2 + ["Term-work"] * 3


def test_without_a_table_the_llm_reads_the_scheme(fake_llm):
    fake_llm.cp_fixture = {"assessment_scheme": [{"assessment_type": "Quiz", "weightage": "10 marks", "rules": ""}]}
    parsed = parse_cp_ai({"raw_text": "A policy with no scheme table.", "tables": []})
    assert _scheme_calls(fake_llm) == 1
    assert parsed["assessment_scheme"] == [{"assessment_type": "Quiz", "weightage": "10 marks", "rules": ""}]
    assert parsed["assessment_scheme_source"] == {"source": "llm"}


def test_class_workbook_lists_the_category():
    wb = openpyxl.Workbook()
    _write_assessment_tools_list(wb, scheme=[
        {"tool": "Tutorial", "category": "Term-work", "marks": "10 marks"},
        {"tool": "TEE", "category": "", "marks": "100 marks scaled to 50"},
    ])
    buffer = io.BytesIO()
    wb.save(buffer)
    sheet = openpyxl.load_workbook(io.BytesIO(buffer.getvalue()))["Assessment Tools(List)"]
    assert [c.value for c in sheet[1]] == ["Sr. No.", "Assessment Tool", "Category", "Marks"]
    assert [c.value for c in sheet[2]] == [1, "Tutorial", "Term-work", "10 marks"]
    assert sheet["C3"].value in (None, "")


# ══════════════════════════════════════════════════════════════════════════════
# Editing a row's group (the review's row editor)
# ══════════════════════════════════════════════════════════════════════════════

from tests.test_t21_review_edit import ws  # noqa: E402, F401


def test_group_is_editable_and_audited(client, db_session, ws):  # noqa: F811
    from sqlalchemy import select

    from models import AuditLog

    url = f"/api/v1/course-policies/{ws.policy_id}/assessment-scheme"
    saved = client.patch(f"{url}/0", json={"group": "Term-work"})
    assert saved.status_code == 200, saved.text
    assert saved.json()[0]["group"] == "Term-work"
    added = client.post(url, json={"assessment_type": "Quiz 3", "weightage": "5 marks", "group": "Quizzes"})
    assert added.status_code in (200, 201), added.text
    assert added.json()[-1]["group"] == "Quizzes"
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "cp.edit").order_by(AuditLog.occurred_at)
    ).all()
    assert any((e.after or {}).get("group") == "Term-work" for e in entry)
