"""M3.5 (QF-5, NEW-04, NEW-05, NEW-07; DEC-114): POs and the CO-PO mapping
read by code, the LLM only as the fallback; the mapping legend normalised to
3 = High. PSOs are unchanged (no PSO rule in M3.5).

Real inputs: the recorded text and tables of the DM and SQA course policies
(tests/fixtures/cp/*.recorded.json, made by scripts/bench_cp.py --record).
"""

import json
import os
import sys
from pathlib import Path

import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from modules.cp.cp_parser_ai import parse_cp_ai  # noqa: E402
from modules.cp.mapping_table import read_legend, read_mapping_table  # noqa: E402
from modules.cp.po_text import read_pos  # noqa: E402
from services import provenance  # noqa: E402

FIXTURES = Path(backend_dir) / "tests" / "fixtures" / "cp"
API = "/api/v1"


def _recorded(name: str) -> dict:
    path = FIXTURES / f"{name}.recorded.json"
    if not path.exists():
        pytest.skip(f"No recording for {name}: run scripts/bench_cp.py with --record")
    return json.loads(path.read_text(encoding="utf-8"))["extracted"]


# ══════════════════════════════════════════════════════════════════════════════
# POs from the text
# ══════════════════════════════════════════════════════════════════════════════

def test_dm_pos_with_their_titles():
    pos = read_pos(_recorded("DM_CP")["raw_text"])
    assert [p["id"] for p in pos] == [f"PO{i}" for i in range(1, 12)]
    assert pos[0]["description"].startswith("Engineering Knowledge: Apply knowledge of mathematics, natural science")
    assert pos[0]["description"].endswith("solution of complex engineering problems.")
    assert pos[1]["description"].startswith("Problem Analysis:")
    # PO2 runs over a page break: the repeated page header is not part of it
    assert "Course Policy" not in pos[1]["description"] and pos[1]["description"].endswith("sustainable development.")
    # The last PO ends before "CO-PO Mapping"
    assert pos[10]["description"].endswith("in the broadest context of technological change.")


def test_sqa_pos_have_full_descriptions():
    pos = read_pos(_recorded("SQA_CP")["raw_text"])
    assert [p["id"] for p in pos] == [f"PO{i}" for i in range(1, 13)]
    assert pos[0]["description"] == (
        "An ability to apply knowledge of mathematics, science, and engineering for problem solving."
    )
    assert pos[11]["description"] == (
        "An ability to identify and analyze user needs and take them into account in the selection, "
        "creation/integration, evaluation and administration of IT-based solutions."
    )


@pytest.mark.parametrize("line", ["2.2.{n} PO-{n}: Outcome {n}", "PO {n} - Outcome {n}", "PO{n}. Outcome {n}",
                                  "{n}. PO{n}: Title: Outcome {n}", "{n}. PO-{n} Outcome {n}"])
def test_po_forms(line):
    text = "Program Outcomes\n" + "\n".join(line.format(n=n) for n in range(1, 8)) + "\n3. Syllabus\nUnit 1"
    pos = read_pos(text)
    assert [p["id"] for p in pos] == [f"PO{n}" for n in range(1, 8)]
    assert pos[6]["description"].endswith("Outcome 7")


def test_a_gap_or_a_short_list_falls_back():
    assert read_pos("\n".join(f"{n}. PO{n}: Outcome {n}" for n in (1, 2, 3, 4, 5, 6, 7, 9))) == []
    assert read_pos("\n".join(f"{n}. PO{n}: Outcome {n}" for n in range(1, 6))) == []
    # The mapping table's header row is not a list of POs
    assert read_pos("Course Outcome PO1 PO2 PO3 PO4 PO5 PO6 PO7\nPO1 PO2 PO3 PO4 PO5 PO6 PO7") == []


# ══════════════════════════════════════════════════════════════════════════════
# The mapping table
# ══════════════════════════════════════════════════════════════════════════════

def test_dm_mapping_table():
    rec = _recorded("DM_CP")
    found = read_mapping_table(rec["tables"], rec["raw_text"])
    assert found["page"] == 4
    assert found["co_po_mapping"] == {
        "CO1": {"PO1": 3, "PO2": 2}, "CO2": {"PO1": 3, "PO2": 2}, "CO3": {"PO1": 3, "PO2": 3},
        "CO4": {"PO1": 3, "PO2": 3}, "CO5": {"PO1": 3, "PO2": 3},
    }
    assert found["legend"] == {"status": "standard", "text": "Mapping Levels: 3: high, 2: medium, 1: low"}


def test_sqa_mapping_table_with_shifted_rows():
    rec = _recorded("SQA_CP")
    found = read_mapping_table(rec["tables"], rec["raw_text"])
    # CO-3 and CO-4 start one column right in pdfplumber's grid: corrected
    assert found["co_po_mapping"] == {
        "CO1": {"PO6": 1}, "CO2": {"PO11": 1, "PSO1": 3}, "CO3": {"PO5": 3},
        "CO4": {"PO3": 3, "PO11": 2, "PO12": 3},
    }
    assert found["legend"]["status"] == "letters"
    assert {c["raw_value"] for c in found["cells"]} == {"L", "M", "H"}


def _table(rows: list[list]) -> list[dict]:
    return [{"page": 2, "tables": [[["CO", "PO1", "PO2", "PO3", "PSO1"], *rows]]}]


def test_legend_standard_letters_reversed_missing():
    rows = [["CO1", "3", "", "1", ""], ["CO2", "", "2", "", "1"]]
    standard = read_mapping_table(_table(rows), "Mapping Levels: 3: high, 2: medium, 1: low")
    assert standard["co_po_mapping"] == {"CO1": {"PO1": 3, "PO3": 1}, "CO2": {"PO2": 2, "PSO1": 1}}
    assert standard["legend"]["status"] == "standard"

    reversed_ = read_mapping_table(_table(rows), "Legend: 1- High, 2-Medium, 3-Low")
    assert reversed_["co_po_mapping"] == {"CO1": {"PO1": 1, "PO3": 3}, "CO2": {"PO2": 2, "PSO1": 3}}
    assert reversed_["legend"] == {"status": "reversed", "text": "Legend: 1- High, 2-Medium, 3-Low"}
    assert {(c["co"], c["target"]): c["raw_value"] for c in reversed_["cells"]}[("CO1", "PO1")] == "3"

    missing = read_mapping_table(_table(rows), "No legend in this document.")
    assert missing["co_po_mapping"] == standard["co_po_mapping"] and missing["legend"]["status"] == "missing"

    letters = read_mapping_table(_table([["CO-1", "H", "-", "L", ""], ["CO-2", "", "m", "", ""]]), "")
    assert letters["co_po_mapping"] == {"CO1": {"PO1": 3, "PO3": 1}, "CO2": {"PO2": 2}}
    assert letters["legend"]["status"] == "letters"          # letters need no legend: no warning


def test_a_shifted_row_and_unreadable_values():
    shifted = [["CO1", "3", "", "", ""], ["", "CO2", "", "2", "", ""]]
    assert read_mapping_table(_table(shifted), "")["co_po_mapping"] == {"CO1": {"PO1": 3}, "CO2": {"PO2": 2}}
    # A tick is not read here: the LLM reads the table instead
    assert read_mapping_table(_table([["CO1", "✓", "", "", ""]]), "") is None
    assert read_mapping_table(_table([["CO1", "", "", "", ""]]), "") is None      # no value at all
    assert read_mapping_table([], "") is None


def test_read_legend_word_first():
    assert read_legend("High (3), Medium (2), Low (1)")["digits"] == "standard"
    assert read_legend("High - 1, Low - 3")["digits"] == "reversed"


# ══════════════════════════════════════════════════════════════════════════════
# The pipeline steps and provenance
# ══════════════════════════════════════════════════════════════════════════════

def _schema_calls(fake_llm, key: str) -> int:
    return sum(1 for c in fake_llm.calls if c["schema"] and key in c["schema"].get("properties", {}))


@pytest.mark.parametrize("name", ["DM_CP", "SQA_CP"])
def test_po_and_mapping_calls_are_skipped(name, fake_llm):
    steps: list[str] = []
    parsed = parse_cp_ai(_recorded(name), progress=steps.append)
    assert steps == ["Course details", "Course outcomes", "Program outcomes", "CO-PO mapping", "Assessment scheme"]
    assert _schema_calls(fake_llm, "program_outcomes") == 0
    assert _schema_calls(fake_llm, "co_po_mapping") == 0
    assert parsed["program_outcomes_source"] == "text"
    assert parsed["mapping_source"]["source"] == "table"
    assert len(parsed["program_outcomes"]) == (11 if name == "DM_CP" else 12)
    assert parsed["program_specific_outcomes"] == []          # PSOs as before: no PSO definition list in either


def test_without_a_po_list_or_table_the_llm_reads_them(fake_llm):
    parsed = parse_cp_ai({"raw_text": "A course policy without outcomes.", "tables": []})
    assert _schema_calls(fake_llm, "program_outcomes") == 1
    assert _schema_calls(fake_llm, "co_po_mapping") == 1
    assert parsed["mapping_legend"] is None and parsed["mapping_source"] == {"source": "llm"}


def test_reversed_legend_in_cell_provenance():
    methods = {"cells": {("CO1", "PO1"): {"page": 4, "raw_value": "1"}},
               "legend": {"status": "reversed", "text": "1- High, 2-Medium, 3-Low"}}
    p = provenance.for_mapping_cell(methods, "CO1", "PO1", 3)
    assert p["method"] == "table" and p["original_value"] == "1" and p["page"] == 4
    assert p["source_text"] == "CO1: PO1 = 1 (legend: 1- High, 2-Medium, 3-Low; stored as 3 = High)"


# ══════════════════════════════════════════════════════════════════════════════
# Review checks
# ══════════════════════════════════════════════════════════════════════════════

from tests.test_t21_review_edit import ws  # noqa: E402, F401


@pytest.mark.parametrize("status, code, message", [
    ("reversed", "MAPPING_LEGEND_REVERSED",
     "This course policy's legend says 1 = High. AttainX uses 3 = High, so the levels were flipped "
     "— check the CO-PO mapping step."),
    ("missing", "MAPPING_LEGEND_MISSING", "No mapping legend found; levels read as 3 = High."),
])
def test_legend_review_warnings(client, db_session, ws, status, code, message):  # noqa: F811
    from models import CoursePolicy

    policy = db_session.get(CoursePolicy, ws.policy_id)
    policy.raw_extraction = {**(policy.raw_extraction or {}), "mapping_legend": {"status": status, "text": "1- High"}}
    db_session.commit()
    warnings = client.get(f"{API}/course-policies/{ws.policy_id}/validate").json()["warnings"]
    assert [w["message"] for w in warnings if w["code"] == code] == [message]
    assert not [w for w in warnings if w["code"].startswith("MAPPING_LEGEND") and w["code"] != code]
