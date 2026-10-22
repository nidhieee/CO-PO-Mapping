"""M2.5: Set A / B question papers on one card (D-8 answered (b), DEC-110).

Set A (the primary) is the paper: its questions are the questions rows,
used for marks, the template and attainment. Other sets are stored in
assessments.qp_sets for comparison: a different structure (a question in
one set only, different marks, different optional questions) blocks
verifying (QP_SET_STRUCTURE); different CO tags are an info note in the
Compare panel (M2.5b: each student is scored with their own set's COs). The synthetic paper (tests/fixtures): Q1 5 marks CO1,
Q2 5 marks CO2, on an assessment out of 10.
"""

import io
import os
import sys
from unittest.mock import patch

import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, AuditLog, Question  # noqa: E402
from modules.qp.qp_service import process_qp  # noqa: E402
from modules.qp.qp_sets import detect_label, label_from_filename, next_free_label, split_sets  # noqa: E402
from tests.conftest import finish_job, make_user, set_review  # noqa: E402
from tests.test_t21_review_edit import ws  # noqa: E402, F401

API = "/api/v1"


def _q(no, marks, co, choice=None):
    return {"question_no": no, "text": no, "marks": marks, "section": None, "is_compulsory": choice is None,
            "choice_group": choice, "co_ids": [co]}


SAME = {"questions": [_q("Q1", 5.0, "CO1"), _q("Q2", 5.0, "CO2")]}


def _upload_set(client: TestClient, fake_llm, aid, fixture: dict, text: str = "SET B\nQuestions", name: str = "qp.pdf"):
    fake_llm.qp_fixture = fixture
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": text}):
        files = {"file": (name, io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        response = client.post(f"{API}/assessments/{aid}/question-sets", files=files)
        if response.status_code != 202:
            return response
        return finish_job(client, response)


def _sets(client: TestClient, aid) -> dict:
    return client.get(f"{API}/assessments/{aid}/question-sets").json()


def _issues(client: TestClient, aid, code: str, kind: str = "errors") -> list[str]:
    report = client.get(f"{API}/assessments/{aid}/questions/validate").json()
    return [i["message"] for i in report[kind] if i["code"] == code]


def _ready(db_session: Session, ws_) -> None:  # noqa: F811
    """The course policy verified (the gate of a QP upload); the paper stays a draft."""
    set_review(db_session, class_id=ws_.cls.id, cp=True)


# ══════════════════════════════════════════════════════════════════════════════
# Detecting and splitting sets (pure)
# ══════════════════════════════════════════════════════════════════════════════

def test_set_markers_in_the_text():
    for text, label in [
        ("SET A\nQ1 ...", "A"), ("Set: B", "B"), ("SET-B", "B"), ("Paper Set A", "A"),
        ("Question Paper Set - C", "C"), ("Set No. D", "D"), ("(Set B)", "B"),
    ]:
        assert detect_label(text) == label, text
    # A set in a question is not a marker
    assert detect_label("Q1. Let Set A = {1, 2, 3}.\nSet A of integers is closed under addition, prove it here") is None


def test_set_from_the_file_name():
    assert [label_from_filename(n) for n in ("CT1_A.pdf", "MT-B.pdf", "paper SetA.pdf", "qp_set_b.pdf")] == ["A", "B", "A", "B"]
    assert label_from_filename("QP.pdf") is None and label_from_filename("Data.pdf") is None
    # The text wins over the file name
    assert detect_label("SET B\nQ1", "paper_A.pdf") == "B"
    assert detect_label("Q1 ...", "paper_A.pdf") == "A"


def test_one_pdf_with_two_sets_is_split():
    text = "College header\nSET A\nQ1 ...\nSET A\nQ2 ...\nSET B\nQ1 ...\nQ2 ...\n"
    pieces = split_sets(text)
    assert [label for label, _ in pieces] == ["A", "B"]
    assert pieces[0][1].startswith("College header") and "Q2 ..." in pieces[0][1]
    assert pieces[1][1].startswith("SET B")
    assert split_sets("SET A\nQ1") == [("A", "SET A\nQ1")]
    assert next_free_label(["A", "B"]) == "C" and next_free_label([]) == "A"


def test_process_qp_extracts_each_set(fake_llm):
    fixtures = {"A": {"questions": [_q("Q1", 5.0, "CO1")]}, "B": {"questions": [_q("Q1", 4.0, "CO1")]}}

    def by_set(prompt, schema=None):
        return fixtures["B"] if "SET B" in prompt else fixtures["A"]

    fake_llm.qp_generate_json = by_set
    import modules.qp.qp_parser_ai as parser
    with patch.object(parser, "generate_json", by_set), \
            patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "SET B\nQ1\nSET A\nQ1"}):
        steps: list[str] = []
        result = process_qp(b"x", "qp.pdf", progress=steps.append)
    assert [s["label"] for s in result["sets"]] == ["A", "B"]           # A is the primary
    assert result["parsed_data"]["questions"][0]["marks"] == 5.0
    assert steps == ["Reading PDF", "Questions", "CO tags"]             # QP_STEPS unchanged


# ══════════════════════════════════════════════════════════════════════════════
# Add another set
# ══════════════════════════════════════════════════════════════════════════════

def test_add_set_saves_to_qp_sets_only(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    before = sorted(str(i) for i in db_session.scalars(select(Question.id).where(Question.assessment_id == ws.assessment.id)))
    job = _upload_set(client, fake_llm, ws.aid, SAME)
    assert job["status"] == "succeeded", job
    assert job["result"]["set_labels"] == ["B"]
    after = sorted(str(i) for i in db_session.scalars(select(Question.id).where(Question.assessment_id == ws.assessment.id)))
    assert after == before

    # Same marker again (a clash) -> the next free letter; no marker and a plain file name -> next too
    assert _upload_set(client, fake_llm, ws.aid, SAME)["result"]["set_labels"] == ["C"]
    assert _upload_set(client, fake_llm, ws.aid, SAME, text="Questions only")["result"]["set_labels"] == ["D"]
    sets = _sets(client, ws.aid)["sets"]
    assert [(s["label"], s["primary"], s["question_count"]) for s in sets] == [
        ("A", True, 2), ("B", False, 2), ("C", False, 2), ("D", False, 2),
    ]

    entries = list(db_session.scalars(
        select(AuditLog).where(AuditLog.action == "qp.set_add", AuditLog.entity_id == ws.assessment.id)
        .order_by(AuditLog.occurred_at)
    ))
    assert len(entries) == 3 and entries[0].after["labels"] == ["B"]


def test_add_set_needs_a_paper_and_is_404_for_other_faculty(client: TestClient, client_for, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    stranger = client_for(make_user(db_session, full_name="Other Teacher"))
    files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
    assert stranger.post(f"{API}/assessments/{ws.aid}/question-sets", files=files).status_code == 404
    assert stranger.get(f"{API}/assessments/{ws.aid}/question-sets").status_code == 404
    client.delete(f"{API}/assessments/{ws.aid}/questions")
    refused = _upload_set(client, fake_llm, ws.aid, SAME)
    assert refused.status_code == 409 and "Upload the question paper first" in refused.json()["error"]["message"]


# ══════════════════════════════════════════════════════════════════════════════
# Comparing the sets
# ══════════════════════════════════════════════════════════════════════════════

def test_equal_structure_has_no_error_and_co_difference_is_a_note(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    _upload_set(client, fake_llm, ws.aid, {"questions": [_q("Q1", 5.0, "CO1"), _q("Q2", 5.0, "CO1")]})
    assert _issues(client, ws.aid, "QP_SET_STRUCTURE") == []
    # M2.5b: no validation warning, an info note in the Compare panel
    report = client.get(f"{API}/assessments/{ws.aid}/questions/validate").json()
    assert not [i for i in report["warnings"] if i["code"] == "QP_SET_CO_DIFF"]
    comparison = _sets(client, ws.aid)["comparisons"][0]
    assert comparison["notes"] == [
        "Set B tags Q2 CO1 (Set A: CO2). Each student is scored with their own set's COs.",
    ]
    row = next(r for r in comparison["rows"] if r["question_no"] == "Q2")
    assert row["co_mismatch"] and not row["structure_mismatch"]


def test_structure_mismatch_blocks_verify(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    _upload_set(client, fake_llm, ws.aid, {"questions": [_q("Q1", 5.0, "CO1"), _q("Q2", 4.0, "CO2"), _q("Q3", 2.0, "CO2")]})
    assert _issues(client, ws.aid, "QP_SET_STRUCTURE") == [
        "Set B: Q2 is 4 marks, Set A has 5.", "Set B: Q3 is not in Set A.",
    ]
    approve = client.post(f"{API}/assessments/{ws.aid}/questions/approve")
    assert approve.status_code == 409
    assert any(e["code"] == "QP_SET_STRUCTURE" for e in approve.json()["error"]["details"]["errors"])


def test_missing_question_and_optional_groups_differ(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    _upload_set(client, fake_llm, ws.aid, {"questions": [_q("Q1", 5.0, "CO1", "Q1 or Q2"), _q("Q2", 5.0, "CO2", "Q1 or Q2")]})
    assert _issues(client, ws.aid, "QP_SET_STRUCTURE") == [
        "Set B: the optional questions are Q1, Q2; Set A has none.",
    ]
    client.delete(f"{API}/assessments/{ws.aid}/question-sets/B")
    _upload_set(client, fake_llm, ws.aid, {"questions": [_q("Q1", 5.0, "CO1")]})
    assert _issues(client, ws.aid, "QP_SET_STRUCTURE") == ["Set B: Q2 is missing (Set A has it)."]


def test_editing_the_primary_to_match_clears_the_error(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    _upload_set(client, fake_llm, ws.aid, {"questions": [_q("Q1", 5.0, "CO1"), _q("Q2", 4.0, "CO2")]})
    assert _issues(client, ws.aid, "QP_SET_STRUCTURE") == ["Set B: Q2 is 4 marks, Set A has 5."]
    assert client.patch(f"{API}/assessments/{ws.aid}/questions/{ws.q['Q2']}", json={"max_marks": 4}).status_code == 200
    assert _issues(client, ws.aid, "QP_SET_STRUCTURE") == []


# ══════════════════════════════════════════════════════════════════════════════
# Remove, replace, lock; template and report
# ══════════════════════════════════════════════════════════════════════════════

def test_remove_lock_and_replace(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    _upload_set(client, fake_llm, ws.aid, SAME)
    _upload_set(client, fake_llm, ws.aid, SAME, text="SET C")
    url = f"{API}/assessments/{ws.aid}/question-sets"
    assert client.delete(f"{url}/A").status_code == 422           # the primary
    assert client.delete(f"{url}/Z").status_code == 404
    assert client.delete(f"{url}/C").status_code == 204
    assert [s["label"] for s in _sets(client, ws.aid)["sets"]] == ["A", "B"]
    removed = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "qp.set_remove", AuditLog.entity_id == ws.assessment.id)
    ).one()
    assert removed.before == {"label": "C", "question_count": 2}

    # Verified: locked (add and remove)
    set_review(db_session, assessment_id=ws.aid, qp=True)
    assert client.delete(f"{url}/B").status_code == 409
    assert _upload_set(client, fake_llm, ws.aid, SAME).status_code == 409
    set_review(db_session, assessment_id=ws.aid, qp=False)

    # Replacing the question paper clears the sets
    fake_llm.qp_fixture = SAME
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Questions"}):
        files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        job = finish_job(client, client.post(
            f"{API}/assessments/{ws.aid}/questions", files=files,
            params={"course_policy_id": ws.policy_id, "replace": "true"},
        ))
    assert job["status"] == "succeeded", job
    assert _sets(client, ws.aid)["sets"] == []


def test_one_upload_holding_both_sets(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)

    def by_set(prompt, schema=None):
        marks = 4.0 if "SET B" in prompt else 5.0
        return {"questions": [_q("Q1", 5.0, "CO1"), _q("Q2", marks, "CO2")]}

    import modules.qp.qp_parser_ai as parser
    with patch.object(parser, "generate_json", by_set), \
            patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "SET A\nQ1 Q2\nSET B\nQ1 Q2"}):
        files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        job = finish_job(client, client.post(
            f"{API}/assessments/{ws.aid}/questions", files=files,
            params={"course_policy_id": ws.policy_id, "replace": "true"},
        ))
    assert job["status"] == "succeeded", job
    sets = _sets(client, ws.aid)
    assert [(s["label"], s["primary"]) for s in sets["sets"]] == [("A", True), ("B", False)]
    # Set A's questions are the paper
    marks = {q["question_no"]: q["max_marks"] for q in client.get(f"{API}/assessments/{ws.aid}/questions").json()}
    assert marks == {"Q1": 5.0, "Q2": 5.0}
    assert sets["comparisons"][0]["errors"] == ["Set B: Q2 is 4 marks, Set A has 5."]


def test_template_note_lists_the_sets(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    _ready(db_session, ws)
    # The template of the paper alone, for its columns
    set_review(db_session, assessment_id=ws.aid, qp=True)
    plain_file = client.get(f"{API}/assessments/{ws.aid}/marks-template.xlsx").content
    plain = openpyxl.load_workbook(io.BytesIO(plain_file))["Marks"]
    assert "Sets:" not in plain["A6"].value
    set_review(db_session, assessment_id=ws.aid, qp=False)
    _upload_set(client, fake_llm, ws.aid, SAME)
    set_review(db_session, assessment_id=ws.aid, qp=True)
    response = client.get(f"{API}/assessments/{ws.aid}/marks-template.xlsx")
    assert response.status_code == 200, response.text
    sheet = openpyxl.load_workbook(io.BytesIO(response.content))["Marks"]
    assert sheet["A6"].value.endswith(
        "Sets: A, B (same structure). Write each student's set in the Set column; "
        "each student is scored with their own set's COs."
    )
    # M2.5b: a Set column after the name; the question columns move one right
    plain_cols = [c.value for c in plain[7]]
    assert [c.value for c in sheet[7]] == plain_cols[:3] + ["Set"] + plain_cols[3:]
    assert db_session.get(Assessment, ws.assessment.id).qp_sets[1]["label"] == "B"
