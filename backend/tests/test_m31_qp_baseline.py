"""M3.1: the question paper extraction baseline.

When backend/tests/fixtures/qp/<paper>.recorded.json exists (made by
`python -m scripts.bench_qp <pdf> --expected <expected.json> --record`), its
recorded LLM answers are replayed in order through the real pipeline
(process_qp + the save-time structuring) and scored against
<paper>.expected.json with modules/qp/qp_scoring.py, the bench's own scorer:

  * the overall score must stay >= the paper's `baseline_score`;
  * one test per P0 item and paper; a case still failing is listed in
    KNOWN_FAILURES (xfail(strict=True) for that paper only). After M3.2 /
    M3.3 (the deterministic post-pass) the list is empty.

Without a recording the paper's tests are skipped with the command to make one.
"""

import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from modules.qp import llm_client, qp_scoring  # noqa: E402
from scripts.bench_qp import replay_recording  # noqa: E402

# The real generate_json, taken at import time: conftest's autouse fake LLM replaces it during tests
REAL_GENERATE_JSON = llm_client.generate_json

FIXTURES = Path(backend_dir) / "tests" / "fixtures" / "qp"
PAPERS = ["MTT1_25_A", "MTT1_25_B"]


def _expected(paper: str) -> dict:
    return json.loads((FIXTURES / f"{paper}.expected.json").read_text(encoding="utf-8"))


_scores: dict = {}


def _scored(paper: str) -> qp_scoring.Score:
    recorded_path = FIXTURES / f"{paper}.recorded.json"
    if not recorded_path.exists():
        pytest.skip(
            f"No recording for {paper} yet: from backend/ run "
            f"python -m scripts.bench_qp ../test_qp/{paper}.pdf --expected tests/fixtures/qp/{paper}.expected.json --record"
        )
    if paper not in _scores:
        recorded = json.loads(recorded_path.read_text(encoding="utf-8"))
        run = replay_recording(recorded)
        _scores[paper] = qp_scoring.score(run["output"], _expected(paper))
    return _scores[paper]


# ══════════════════════════════════════════════════════════════════════════════
# The scorer and the measuring hook
# ══════════════════════════════════════════════════════════════════════════════

def _hand_made(expected: dict) -> dict:
    """The expected paper as a perfect output, then a few things broken."""
    questions = [
        {**q, "co_codes": [c.replace("CO", "CO-") for c in q["co_codes"]], "choice_group": None}
        for q in expected["questions"]
    ]
    return {"questions": questions, "groups": [dict(g) for g in expected["groups"]],
            "raw_questions": [{"question_no": q["question_no"]} for q in questions]}


def test_scorer_on_a_hand_made_output():
    expected = _expected("MTT1_25_A")
    perfect = qp_scoring.score(_hand_made(expected), expected)
    assert perfect.percent == 100.0 and all(c.ok for c in perfect.categories.values())

    broken = _hand_made(expected)
    broken["questions"] = [q for q in broken["questions"] if q["question_no"] != "Q1(b)(ii)"]
    for q in broken["questions"]:
        if q["question_no"] == "Q2(a)":
            q["marks"], q["co_codes"] = 2, ["CO2"]
        if q["question_no"] == "Q3(b)":
            q["question_no"] = "3(b)"          # numbered, but not as printed
    broken["raw_questions"] = [{"question_no": q["question_no"]} for q in broken["questions"] if q["marks"] is not None]
    broken["groups"] = [{"members": ["Q2", "Q3", "Q4"], "choose": None}]
    broken["questions"].append({"question_no": "Q5", "parent": None, "marks": 1, "co_codes": [], "bloom_level": None,
                                "compulsory": False})
    s = qp_scoring.score(broken, expected)
    c = s.categories
    assert (c["leaves"].right, c["leaves"].total, s.missing, s.extra) == (11, 12, ["Q1(b)(ii)"], ["Q5"])
    assert c["marks"].wrong == ["Q2(a)"] and c["co_tags"].wrong == ["Q2(a)"]
    assert c["numbering"].wrong == ["Q3(b)"]
    assert (c["parents"].right, c["parents"].total) == (0, 6)     # no heading returned by the LLM
    assert (c["groups"].right, c["choose"].right) == (1, 0)
    assert 0 < s.percent < 100


def test_metrics_hook_records_ollama_counts_and_changes_nothing():
    answer = {"message": {"content": '```json\n{"questions": []}\n```'},
              "prompt_eval_count": 812, "eval_count": 95, "total_duration": 3_500_000_000}
    response = MagicMock(ok=True)
    response.json.return_value = answer
    with patch.object(llm_client.requests, "post", return_value=response) as post:
        assert REAL_GENERATE_JSON("p") == {"questions": []}          # off: nothing collected
        with llm_client.collect_metrics() as metrics:
            metrics.step = "Questions"
            assert REAL_GENERATE_JSON("p") == {"questions": []}
    assert metrics.calls == [{"step": "Questions", "prompt_tokens": 812, "output_tokens": 95, "seconds": 3.5,
                              "answer": '```json\n{"questions": []}\n```'}]
    # The request is the same with and without the collector
    assert post.call_args_list[0] == post.call_args_list[1]


def test_replay_runs_the_pipeline_offline():
    """A recording made of one perfect answer replays through process_qp and
    the structuring: every leaf, parent link, mark and CO comes back. (The
    text here has no tag lines or instructions, so BL and k stay empty.)"""
    expected = _expected("MTT1_25_A")
    answer = {"questions": [
        {"question_no": q["question_no"], "text": "", "marks": q["marks"], "section": None,
         "is_compulsory": q["compulsory"], "choice_group": None if q["compulsory"] else "any two",
         "co_ids": [c.replace("CO", "CO-") for c in q["co_codes"]]}
        for q in expected["questions"]
    ]}
    run = replay_recording({"filename": "MTT1_25_A.pdf", "course_outcomes": expected["course_outcomes"],
                            "pdf_text": "Set A\nQ1.)", "answers": [json.dumps(answer)]})
    s = qp_scoring.score(run["output"], expected)
    for name in ("leaves", "parents", "parent_links", "numbering", "marks", "co_tags", "compulsory", "groups"):
        assert s.categories[name].ok, (name, s.categories[name].wrong)
    assert [name for name, _ in run["steps"]] == ["Reading PDF", "Questions", "CO tags", "Structuring"]


# ══════════════════════════════════════════════════════════════════════════════
# The recorded papers
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("paper", PAPERS)
def test_score_does_not_drop_below_the_baseline(paper):
    s = _scored(paper)
    baseline = _expected(paper).get("baseline_score")
    if baseline is None:
        pytest.skip(f"{paper}: no baseline_score yet (the bench's --record fills it)")
    assert round(s.percent, 1) >= baseline, "\n".join(qp_scoring.markdown(s))


# A P0 item that still fails on one paper: (test name, paper) -> reason. Each
# listed case is xfail(strict=True) for that paper only, so a fix makes it
# XPASS and fails until it is removed here. After M3.2 / M3.3 every P0 item
# passes on both recorded papers: the table is empty.
KNOWN_FAILURES: dict[tuple[str, str], str] = {}


def _papers(test: str) -> list:
    return [
        pytest.param(paper, marks=pytest.mark.xfail(strict=True, reason=KNOWN_FAILURES[(test, paper)]))
        if (test, paper) in KNOWN_FAILURES else paper
        for paper in PAPERS
    ]


@pytest.mark.parametrize("paper", _papers("p0_1"))
def test_p0_1_parents(paper):
    s = _scored(paper)
    assert s.categories["parents"].ok and s.categories["parent_links"].ok, "\n".join(qp_scoring.markdown(s))


@pytest.mark.parametrize("paper", _papers("p0_2"))
def test_p0_2_co_tags(paper):
    assert _scored(paper).categories["co_tags"].ok


@pytest.mark.parametrize("paper", _papers("p0_3"))
def test_p0_3_all_leaves(paper):
    s = _scored(paper)
    assert s.categories["leaves"].ok and "Q1(b)(ii)" not in s.missing


@pytest.mark.parametrize("paper", _papers("p0_4"))
def test_p0_4_numbering(paper):
    assert _scored(paper).categories["numbering"].ok


@pytest.mark.parametrize("paper", _papers("p0_5"))
def test_p0_5_choice_group_and_k(paper):
    s = _scored(paper)
    assert s.categories["groups"].ok and s.categories["choose"].ok


@pytest.mark.parametrize("paper", _papers("p0_6"))
def test_p0_6_bloom_level(paper):
    s = _scored(paper)
    assert s.categories["bloom"].ok and s.bloom_lists.ok
