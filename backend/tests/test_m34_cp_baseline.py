"""M3.4: the course policy extraction baseline.

When backend/tests/fixtures/cp/<name>.recorded.json exists (made by
`python -m scripts.bench_cp <pdf> --expected <expected.json> --record`), its
recorded PDF text, tables and LLM answers are replayed through the real
pipeline (process_cp; each step takes the answers recorded for it) and
scored against <name>.expected.json with modules/cp/cp_scoring.py, the
bench's own scorer: the overall score must stay >= the CP's
`baseline_score`, and the DM scheme must keep P0-7 fixed.

Without a recording the CP's tests are skipped with the command to make one.
"""

import copy
import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from modules.cp import cp_scoring, llm_client  # noqa: E402
from modules.cp.cp_extractor import extract_cp  # noqa: E402
from scripts.bench_cp import replay_recording  # noqa: E402

# The real generate_json, taken at import time: conftest's autouse fake LLM replaces it during tests
REAL_GENERATE_JSON = llm_client.generate_json

FIXTURES = Path(backend_dir) / "tests" / "fixtures" / "cp"
PDFS = {
    "DM_CP": "CP_Discrete Mathematocs_III_ BTech MBA Tech _AY 2025-26.pdf",
    "SQA_CP": "Course Policy_SQA_SemVI_AY25-26.pdf",
}


def _expected(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.expected.json").read_text(encoding="utf-8"))


def _perfect(expected: dict) -> dict:
    """The expected CP as process_cp's parsed_data."""
    mapping: dict = {}
    for cell in expected["mapping"]:
        mapping.setdefault(cell["co"].replace("CO", "CO-"), {})[cell["po"]] = cell["strength"]
    return {
        "metadata": {"course_name": expected["course"]["name"], "course_code": expected["course"]["code"]},
        "course_outcomes": [{"id": co["code"], "description": co["text_starts"] + " …"} for co in expected["cos"]],
        "program_outcomes": [{"id": code, "description": ""} for code in expected["pos"]],
        "program_specific_outcomes": [{"id": code, "description": ""} for code in expected["psos"]],
        "co_po_mapping": mapping,
        "assessment_scheme": [
            {"assessment_type": row["name"],
             "weightage": "100 marks scaled to 50" if row["type"] == "Final Exam" else f"{row['marks']} marks",
             "rules": "", **({"group": row["group"]} if row["group"] else {})}
            for row in expected["scheme"]
        ],
        "assessment_co_table": [
            {"component": row["component"], "co_numbers": [int(c[2:]) for c in row["co_codes"]], "page": 9}
            for row in expected.get("co_map") or []
        ],
    }


# ══════════════════════════════════════════════════════════════════════════════
# The scorer and the measuring hook
# ══════════════════════════════════════════════════════════════════════════════

def test_scorer_on_a_hand_made_output():
    expected = _expected("DM_CP")
    perfect = cp_scoring.score(_perfect(expected), expected)
    assert perfect.percent == 100.0, "\n".join(cp_scoring.markdown(perfect))

    # The P0-7 failure: Tutorial merged into Class Participation (20 marks, one row), groups lost
    broken = _perfect(expected)
    scheme = [r for r in broken["assessment_scheme"] if r["assessment_type"] != "Tutorial"]
    for row in scheme:
        row.pop("group", None)
        if row["assessment_type"] == "Class Participation":
            row["weightage"] = "20 marks"
    broken["assessment_scheme"] = scheme
    broken["co_po_mapping"]["CO-1"]["PO2"] = 3                      # a wrong cell
    broken["co_po_mapping"]["CO-1"]["PO5"] = 1                      # an extra cell
    broken["program_outcomes"].append({"id": "PO-12", "description": ""})
    s = cp_scoring.score(broken, expected)
    c = s.categories
    assert c["scheme"].wrong[:3] == [
        "Class Test-1 (group —)", "Class Test-2 (group —)", "Tutorial (missing)",
    ]
    assert "Class Participation (marks 20, group —)" in c["scheme"].wrong
    assert c["mapping"].wrong == ["CO1-PO2", "extra CO1-PO5"]
    assert c["pos"].wrong == ["extra PO12"]
    assert 0 < s.percent < 100


def test_metrics_hook_records_ollama_counts_and_changes_nothing():
    answer = {"message": {"content": '```json\n{"metadata": {}}\n```'},
              "prompt_eval_count": 7012, "eval_count": 88, "total_duration": 41_000_000_000}
    response = MagicMock(ok=True)
    response.json.return_value = answer
    with patch.object(llm_client.requests, "post", return_value=response) as post:
        assert REAL_GENERATE_JSON("p") == {"metadata": {}}          # off: nothing collected
        with llm_client.collect_metrics() as metrics:
            metrics.step = "Course details"
            assert REAL_GENERATE_JSON("p") == {"metadata": {}}
    assert metrics.calls == [{"step": "Course details", "prompt_tokens": 7012, "output_tokens": 88, "seconds": 41.0,
                              "answer": '```json\n{"metadata": {}}\n```'}]
    assert post.call_args_list[0] == post.call_args_list[1]


def test_replay_runs_the_pipeline_offline():
    """The real DM PDF's text and tables with perfect LLM answers, one per
    step: the scheme and the CO × assessment table come from the tables
    (no answer recorded for them), everything scores 100%."""
    pdf = Path(backend_dir).parent / "test_cp" / PDFS["DM_CP"]
    if not pdf.exists():
        pytest.skip(f"{pdf.name} is not in test_cp/")
    expected = _expected("DM_CP")
    perfect = _perfect(expected)
    extracted = extract_cp(pdf.read_bytes(), pdf.name)
    answers = [
        {"step": "Course details", "answer": json.dumps({"metadata": perfect["metadata"]})},
        {"step": "Course outcomes", "answer": json.dumps({"course_outcomes": perfect["course_outcomes"]})},
        {"step": "Program outcomes", "answer": json.dumps({
            "program_outcomes": perfect["program_outcomes"],
            "program_specific_outcomes": perfect["program_specific_outcomes"]})},
        {"step": "CO-PO mapping", "answer": json.dumps({"co_po_mapping": perfect["co_po_mapping"]})},
    ]
    run = replay_recording({"filename": pdf.name, "extracted": extracted, "answers": copy.deepcopy(answers)})
    s = cp_scoring.score(run["output"], expected)
    for name in ("course", "cos", "mapping", "scheme", "co_map"):
        assert s.categories[name].ok, (name, s.categories[name].wrong)
    assert [step for step, _ in run["steps"]] == [
        "Reading PDF", "Course details", "Course outcomes", "Program outcomes", "CO-PO mapping", "Assessment scheme",
    ]
    assert "Assessment scheme" not in {call["step"] for call in run["calls"]}


# ══════════════════════════════════════════════════════════════════════════════
# The recorded course policies
# ══════════════════════════════════════════════════════════════════════════════

_scores: dict = {}


def _scored(name: str) -> cp_scoring.Score:
    recorded_path = FIXTURES / f"{name}.recorded.json"
    if not recorded_path.exists():
        pytest.skip(
            f"No recording for {name} yet: from backend/ run "
            f"python -m scripts.bench_cp \"../test_cp/{PDFS[name]}\" --expected tests/fixtures/cp/{name}.expected.json --record"
        )
    if name not in _scores:
        run = replay_recording(json.loads(recorded_path.read_text(encoding="utf-8")))
        _scores[name] = cp_scoring.score(run["output"], _expected(name))
    return _scores[name]


@pytest.mark.parametrize("name", list(PDFS))
def test_score_does_not_drop_below_the_baseline(name):
    s = _scored(name)
    baseline = _expected(name).get("baseline_score")
    if baseline is None:
        pytest.skip(f"{name}: no baseline_score yet (the bench's --record fills it)")
    assert round(s.percent, 1) >= baseline, "\n".join(cp_scoring.markdown(s))


@pytest.mark.parametrize("name", list(PDFS))
def test_p0_7_scheme_rows_types_and_groups(name):
    s = _scored(name)
    assert s.categories["scheme"].ok, "\n".join(cp_scoring.markdown(s))
