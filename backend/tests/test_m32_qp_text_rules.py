"""M3.2 / M3.3: the deterministic post-pass on the QP text (qp_text_rules),
the prompt cleanup, Bloom's levels and the optional group created from the
paper's instructions. The lines come from the two MT-1 papers' recorded text
(backend/tests/fixtures/qp/*.recorded.json)."""

import copy
import io
import json
import os
import sys
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, Question  # noqa: E402
from modules.qp.qp_parser_ai import build_qp_prompt  # noqa: E402
from modules.qp.qp_text_rules import find_items, parse_choice_rule, parse_tag_line, post_process  # noqa: E402
from tests.conftest import finish_job, make_class, set_review  # noqa: E402
from tests.test_t21_review_edit import API, _upload_cp  # noqa: E402
from tests.test_t23b_qp_structure import MT1_PAPER  # noqa: E402

FIXTURES = Path(backend_dir) / "tests" / "fixtures" / "qp"


def _recorded(paper: str) -> dict:
    return json.loads((FIXTURES / f"{paper}.recorded.json").read_text(encoding="utf-8"))


# ══════════════════════════════════════════════════════════════════════════════
# Tag lines
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("line, marks, cos, levels", [
    ("CO-1,BL-3[0.5]", 0.5, ["CO1"], [3]),
    ("CO-1,BL-1,3[0.5]", 0.5, ["CO1"], [1, 3]),
    ("CO-2,BL-1[0.5]", 0.5, ["CO2"], [1]),
    ("CO-1, BL-1 [1]", 1.0, ["CO1"], [1]),
    ("CO-2, BL-2,3 [1]", 1.0, ["CO2"], [2, 3]),
    ("CO-1,BL-1,2[1.5]", 1.5, ["CO1"], [1, 2]),
    ("CO-1, BL-1,2,3 [1.5]", 1.5, ["CO1"], [1, 2, 3]),
    ("CO-1, BL-1,2[1.5]", 1.5, ["CO1"], [1, 2]),
    ("Explain X. CO 1, CO2 [5]", 5.0, ["CO1", "CO2"], []),
])
def test_tag_lines(line, marks, cos, levels):
    tag = parse_tag_line(line)
    assert (tag.marks, tag.co_codes, tag.bloom_levels) == (marks, cos, levels)


@pytest.mark.parametrize("line", ["a.)Each question carries 0.5 m", "Q1.) Each question carries 2 marks",
                                  "Total Marks: 10", "p = It is below freezing"])
def test_lines_without_a_tag(line):
    assert parse_tag_line(line) is None


# ══════════════════════════════════════════════════════════════════════════════
# The numbering
# ══════════════════════════════════════════════════════════════════════════════

NUMBERS = [
    "Q1", "Q1(a)", "Q1(a)(i)", "Q1(a)(ii)", "Q1(a)(iii)", "Q1(a)(iv)", "Q1(b)", "Q1(b)(i)", "Q1(b)(ii)",
    "Q2", "Q2(a)", "Q2(b)", "Q3", "Q3(a)", "Q3(b)", "Q4", "Q4(a)", "Q4(b)",
]


@pytest.mark.parametrize("paper", ["MTT1_25_A", "MTT1_25_B"])
def test_every_item_of_both_papers(paper):
    items = find_items(_recorded(paper)["pdf_text"])
    assert [i.number for i in items] == NUMBERS
    by = {i.number: i for i in items}
    # Headings carry no tag; every leaf has one; the instructions are never items
    assert all(by[n].tag is None for n in ("Q1", "Q1(a)", "Q1(b)", "Q2", "Q3", "Q4"))
    assert sum(1 for i in items if i.tag) == 12
    assert sum(i.tag.marks for i in items if i.tag and not i.number.startswith(("Q3", "Q4"))) == 7  # Q1 4 + Q2 3
    assert by["Q1(b)(ii)"].tag.co_codes == ["CO2"] and by["Q1(b)(ii)"].tag.bloom_levels == [2, 3]
    assert by["Q1(b)(ii)"].parent == "Q1(b)" and by["Q1(a)(iv)"].parent == "Q1(a)"


def test_set_b_stem_and_heading_lines():
    by = {i.number: i for i in find_items(_recorded("MTT1_25_B")["pdf_text"])}
    # "Q4.) Let R be …" is Q4's stem, over Q4(a) and Q4(b)
    assert by["Q4"].text.startswith("Let R be the equivalence relation")
    assert by["Q4"].children == ["Q4(a)", "Q4(b)"]
    # "Q1.) Each question carries 2 marks" is a heading, not a mark
    assert by["Q1"].text == "Each question carries 2 marks" and by["Q1"].tag is None


def test_a_letter_i_after_h_is_a_part_not_a_roman_numeral():
    text = "Q1.)\nh) First [1]\ni) Second [1]\nQ2.)\na)\ni) Third [2]\nii) Fourth [2]\n"
    assert [i.number for i in find_items(text)] == ["Q1", "Q1(h)", "Q1(i)", "Q2", "Q2(a)", "Q2(a)(i)", "Q2(a)(ii)"]


def test_no_q_numbering_finds_nothing():
    assert find_items("Synthetic QP") == []
    assert find_items("1. Read the instructions.\n2. Answer all questions.") == []


# ══════════════════════════════════════════════════════════════════════════════
# The choice rule
# ══════════════════════════════════════════════════════════════════════════════

def test_choice_rule_of_the_mt1_papers():
    for paper in ("MTT1_25_A", "MTT1_25_B"):
        rule = parse_choice_rule(_recorded(paper)["pdf_text"], [1, 2, 3, 4])
        assert {k: rule[k] for k in ("compulsory", "members", "choose")} == {
            "compulsory": [1], "members": [2, 3, 4], "choose": 2,
        }


@pytest.mark.parametrize("text, tops, expected", [
    ("Attempt any 3 out of 5 questions.", [1, 2, 3, 4, 5], ([], [1, 2, 3, 4, 5], 3)),
    ("Q1 is compulsory. Attempt any 3 out of 5", [1, 2, 3, 4, 5, 6], ([1], [2, 3, 4, 5, 6], 3)),
    ("Answer any two of Q2–Q5.", [1, 2, 3, 4, 5], ([1], [2, 3, 4, 5], 2)),
    ("Answer any two of Q2 to Q4", [1, 2, 3, 4], ([1], [2, 3, 4], 2)),
    ("Question 1 is compulsory. Solve any four questions.", [1, 2, 3, 4, 5, 6], ([1], [2, 3, 4, 5, 6], 4)),
])
def test_choice_rule_variants(text, tops, expected):
    rule = parse_choice_rule(text, tops)
    assert (rule["compulsory"], rule["members"], rule["choose"]) == expected


@pytest.mark.parametrize("text, tops", [
    ("All questions are compulsory.", [1, 2, 3]),
    ("Attempt any five questions.", [1, 2, 3]),          # more than there are: no rule, no guess
    ("Answer the following.", [1, 2]),
])
def test_no_rule_no_guess(text, tops):
    assert parse_choice_rule(text, tops) is None


# ══════════════════════════════════════════════════════════════════════════════
# Merging with the recorded LLM answers
# ══════════════════════════════════════════════════════════════════════════════

def test_post_pass_fixes_the_recorded_set_a_answer():
    recorded = _recorded("MTT1_25_A")
    llm = json.loads(recorded["answers"][0])["questions"]
    questions, rule = post_process(llm, recorded["pdf_text"])
    by = {q["question_no"]: q for q in questions}
    assert [q["question_no"] for q in questions] == NUMBERS
    llm_numbers = {q["question_no"]: q for q in llm}
    # Q1(b)(ii) is there whatever the recording holds; added from the text when the LLM dropped it
    assert by["Q1(b)(ii)"]["marks"] == 1.0
    assert by["Q1(b)(ii)"]["co_ids"] == ["CO2"] and by["Q1(b)(ii)"]["bloom_levels"] == [2, 3]
    if "Q1(b)(ii)" not in llm_numbers:
        assert by["Q1(b)(ii)"]["source_method"] == "regex"
    # Every heading is a heading (marks null); one the LLM gave marks to keeps the LLM's value
    for heading in ("Q1", "Q1(a)", "Q1(b)", "Q2", "Q3", "Q4"):
        assert by[heading]["marks"] is None, heading
        if llm_numbers.get(heading, {}).get("marks") is not None:
            assert by[heading]["llm_original"]["marks"] == llm_numbers[heading]["marks"]
    # The tag line's CO, whatever form the LLM wrote it in
    assert by["Q1(a)(i)"]["co_ids"] == ["CO1"] and by["Q1(a)(i)"]["bloom_levels"] == [3]
    # The choice rule on every question
    assert rule["members"] == [2, 3, 4] and rule["choose"] == 2 and rule["label"] == "Any 2 of Q2–Q4"
    assert by["Q2(a)"]["is_compulsory"] is False and by["Q2(a)"]["choose_count"] == 2
    assert by["Q1(a)(i)"]["is_compulsory"] is True and by["Q1(a)(i)"]["choice_group"] is None


def test_post_pass_leaves_an_unnumbered_text_alone():
    llm = copy.deepcopy(MT1_PAPER["questions"])
    questions, rule = post_process(llm, "Synthetic QP")
    assert questions == llm and rule is None


def test_prompt_example_has_no_co_and_asks_for_scorable_items_only():
    """The headings come from the post-pass, not the model (fewer output tokens)."""
    prompt = build_qp_prompt("TEXT", [{"id": "CO1"}, {"id": "CO2"}])
    example = prompt[prompt.index('"questions": ['):]
    assert '"CO1"' not in example and '"co_ids": []' in example
    assert '"marks": null' not in example                     # no heading in the example
    assert "Return EVERY heading" not in prompt
    assert "Do not return a heading" in prompt and '"Q1(a)(i)"' in prompt


# ══════════════════════════════════════════════════════════════════════════════
# Saving: the stated group is created; BL levels; no rule -> suggestions
# ══════════════════════════════════════════════════════════════════════════════

def _upload(client: TestClient, db_session: Session, fake_llm, answer: dict, text: str):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id)["course_policy"]
    assessment = db_session.query(Assessment).filter(Assessment.class_id == cls.id).order_by(Assessment.name).first()
    assessment.total_marks = Decimal("10")
    db_session.commit()
    set_review(db_session, class_id=cls.id, cp=True)
    fake_llm.qp_fixture = answer
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": text}):
        files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        job = finish_job(client, client.post(
            f"{API}/assessments/{assessment.id}/questions", files=files,
            params={"course_policy_id": policy["id"], "replace": "false"},
        ))
    assert job["status"] == "succeeded", job
    return str(assessment.id)


def test_the_stated_group_is_created_on_upload(client: TestClient, db_session: Session, fake_llm):
    recorded = _recorded("MTT1_25_A")
    aid = _upload(client, db_session, fake_llm, json.loads(recorded["answers"][0]), recorded["pdf_text"])
    questions = {q["question_no"]: q for q in client.get(f"{API}/assessments/{aid}/questions").json()}
    assert list(questions) == NUMBERS
    groups = client.get(f"{API}/assessments/{aid}/question-groups").json()
    assert [(g["label"], g["choose_count"], g["question_nos"]) for g in groups] == [("Q2–Q4", 2, ["Q2", "Q3", "Q4"])]
    assert questions["Q1"]["is_compulsory"] is True and questions["Q2"]["is_compulsory"] is False
    # Nothing left to suggest: the group exists
    assert client.get(f"{API}/assessments/{aid}/question-groups/suggestions").json() == []
    # Bloom's levels on the leaves, as printed
    assert questions["Q1(a)(ii)"]["bloom_levels"] == [1, 3] and questions["Q1"]["bloom_levels"] is None
    # The leaf the LLM missed came from the text
    added = db_session.get(Question, questions["Q1(b)(ii)"]["id"])
    assert added.provenance["method"] == "regex"
    # The paper adds up: Q1 4 + best two of Q2-Q4 (3 each) = 10
    report = client.get(f"{API}/assessments/{aid}/questions/validate").json()
    assert not [w for w in report["warnings"] if w["code"] == "TOTAL_MARKS_MISMATCH"]


def test_no_stated_rule_creates_no_group_and_suggests_as_before(client: TestClient, db_session: Session, fake_llm):
    aid = _upload(client, db_session, fake_llm, copy.deepcopy(MT1_PAPER), "Synthetic QP")
    assert client.get(f"{API}/assessments/{aid}/question-groups").json() == []
    suggestions = client.get(f"{API}/assessments/{aid}/question-groups/suggestions").json()
    assert [s["question_nos"] for s in suggestions] == [["Q2", "Q3", "Q4"]]


def test_bloom_levels_are_editable(client: TestClient, db_session: Session, fake_llm):
    recorded = _recorded("MTT1_25_A")
    aid = _upload(client, db_session, fake_llm, json.loads(recorded["answers"][0]), recorded["pdf_text"])
    qid = next(q["id"] for q in client.get(f"{API}/assessments/{aid}/questions").json() if q["question_no"] == "Q2(a)")
    url = f"{API}/assessments/{aid}/questions/{qid}"
    edited = client.patch(url, json={"bloom_levels": [3, 1, 3]})
    assert edited.status_code == 200, edited.text
    assert edited.json()["bloom_levels"] == [1, 3]
    assert client.patch(url, json={"bloom_levels": [7]}).status_code == 422
    assert client.patch(url, json={"bloom_levels": []}).json()["bloom_levels"] is None
