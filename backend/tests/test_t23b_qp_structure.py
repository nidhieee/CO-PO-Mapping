"""T2.3b: question paper structure on the DM MT-1 pattern — parents linked
and scored through their sub-parts (DEC-67), CO tags matched by number
("CO-1", "CO 1", "co1"), totals from the leaves only, and group suggestions
made of top-level questions only (DEC-68).

The paper (synthetic, same structure as DM MT-1, out of 10):
  Q1 compulsory: Q1(a)(i)–(iv) 0.5 each, Q1(b)(i)–(ii) 1 each      = 4
  "Attempt any two questions from the remaining": Q2, Q3, Q4,
  each Q?(a), Q?(b) 1.5 marks                                     = best 2 of 3 = 6
The pipeline returns the scorable sub-parts only (no parent rows), as it does
for the real paper; Q3's CO is written on its heading, which comes back
without marks.
"""

import copy
import os
import sys
import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, CourseOutcome, Question  # noqa: E402
from services.question_service import co_keys  # noqa: E402
from tests.conftest import make_class, set_review  # noqa: E402
from tests.test_t21_review_edit import API, _upload_cp, _upload_qp  # noqa: E402

CHOICE = "Attempt any two questions from the remaining"


def _q(no, marks, co_ids, choice=None, text=None, compulsory=None):
    return {
        "question_no": no, "text": text or f"Text of {no}", "marks": marks, "section": None,
        "is_compulsory": compulsory, "choice_group": choice, "co_ids": co_ids,
    }


MT1_PAPER = {
    "questions": [
        _q("Q1(a)(i)", 0.5, ["CO-1"], compulsory=True),
        _q("Q1(a)(ii)", 0.5, ["CO 1"], compulsory=True),
        _q("Q1(a)(iii)", 0.5, ["co1"], compulsory=True),
        _q("Q1(a)(iv)", 0.5, ["CO-1"], compulsory=True),
        _q("Q1(b)(i)", 1, ["CO-1"], compulsory=True),
        _q("Q1(b)(ii)", 1, ["CO-2"], compulsory=True),
        _q("Q2(a)", 1.5, ["CO-2"], choice=CHOICE),
        _q("Q2(b)", 1.5, ["CO-2"], choice=CHOICE),
        # Q3's CO sits on its heading, which has no marks of its own
        _q("Q3", None, ["CO-2"], choice=CHOICE, text="Answer the following about graphs."),
        _q("Q3(a)", 1.5, [], choice=CHOICE),
        _q("Q3(b)", 1.5, [], choice=CHOICE),
        _q("Q4(a)", 1.5, ["CO-1"], choice=CHOICE),
        _q("Q4(b)", 1.5, ["CO-2"], choice=CHOICE),
    ]
}


@pytest.fixture
def mt1(client: TestClient, db_session: Session, fake_llm):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id)["course_policy"]
    assessment = (
        db_session.query(Assessment).filter(Assessment.class_id == cls.id).order_by(Assessment.name).first()
    )
    assessment.total_marks = Decimal("10")
    db_session.commit()
    fake_llm.qp_fixture = copy.deepcopy(MT1_PAPER)
    set_review(db_session, class_id=cls.id, cp=True)
    job = _upload_qp(client, assessment.id, policy["id"])
    assert job["status"] == "succeeded", job
    questions = client.get(f"{API}/assessments/{assessment.id}/questions").json()
    return {
        "aid": str(assessment.id), "policy_id": policy["id"], "job": job,
        "q": {q["question_no"]: q for q in questions}, "order": [q["question_no"] for q in questions],
        "co": {c["code"]: c["id"] for c in policy["course_outcomes"]},
    }


def test_co_keys_read_every_spelling():
    assert co_keys("CO-1") == co_keys("CO 1") == co_keys("co1") == co_keys("[CO01]") == ["CO1"]
    assert co_keys("CO1, CO–2") == ["CO1", "CO2"]
    assert co_keys("PO1") == []


def test_parents_are_added_linked_and_scored_through_sub_parts(mt1):
    q, order = mt1["q"], mt1["order"]
    # Each missing parent sits just before its first sub-part
    assert order == [
        "Q1", "Q1(a)", "Q1(a)(i)", "Q1(a)(ii)", "Q1(a)(iii)", "Q1(a)(iv)", "Q1(b)", "Q1(b)(i)", "Q1(b)(ii)",
        "Q2", "Q2(a)", "Q2(b)", "Q3", "Q3(a)", "Q3(b)", "Q4", "Q4(a)", "Q4(b)",
    ]
    parent_of = {no: row["parent_question_id"] for no, row in q.items()}
    assert parent_of["Q1"] is None and parent_of["Q2"] is None
    assert parent_of["Q1(a)"] == q["Q1"]["id"]
    assert parent_of["Q1(a)(iii)"] == q["Q1(a)"]["id"]
    assert parent_of["Q3(b)"] == q["Q3"]["id"]
    # A parent's marks are the sum of its leaves
    assert (q["Q1"]["max_marks"], q["Q1(a)"]["max_marks"], q["Q1(b)"]["max_marks"], q["Q2"]["max_marks"]) == (4, 2, 2, 3)
    # Q3 keeps its heading's text; parents carry no CO
    assert q["Q3"]["question_text"] == "Answer the following about graphs."
    assert all(q[no]["co_codes"] == [] for no in ("Q1", "Q1(a)", "Q1(b)", "Q2", "Q3", "Q4"))
    # The shared choice label reaches the derived parents
    assert q["Q2"]["choice_group"] == CHOICE and q["Q1"]["choice_group"] is None
    # The heading is not reported as a question without marks
    assert "Q3" not in (mt1["job"]["result"]["validation"].get("unpersisted_questions") or [])


def test_every_co_spelling_is_saved_and_a_heading_co_reaches_its_sub_parts(mt1):
    q = mt1["q"]
    assert q["Q1(a)(i)"]["co_codes"] == ["CO1"]
    assert q["Q1(a)(ii)"]["co_codes"] == ["CO1"]  # "CO 1"
    assert q["Q1(a)(iii)"]["co_codes"] == ["CO1"]  # "co1"
    assert q["Q1(b)(ii)"]["co_codes"] == ["CO2"]  # "CO-2"
    assert q["Q3(a)"]["co_codes"] == q["Q3(b)"]["co_codes"] == ["CO2"]  # from the Q3 heading
    assert not mt1["job"]["result"]["validation"].get("unmapped_co_tags")


def test_course_policy_codes_written_with_a_hyphen_still_match(client: TestClient, db_session: Session, fake_llm):
    """A course policy whose COs were saved as "CO-1" / "CO-2" (as printed)."""
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id)["course_policy"]
    for co in db_session.query(CourseOutcome).filter(CourseOutcome.class_id == cls.id):
        co.code = co.code.replace("CO", "CO-")
    assessment = db_session.query(Assessment).filter(Assessment.class_id == cls.id).first()
    db_session.commit()
    fake_llm.qp_fixture = {"questions": [_q("Q1", 5, ["CO1"]), _q("Q2", 5, ["co 2"])]}
    set_review(db_session, class_id=cls.id, cp=True)
    assert _upload_qp(client, assessment.id, policy["id"])["status"] == "succeeded"
    saved = {x["question_no"]: x["co_codes"] for x in client.get(f"{API}/assessments/{assessment.id}/questions").json()}
    assert saved == {"Q1": ["CO-1"], "Q2": ["CO-2"]}


def test_parents_need_no_co_and_totals_count_leaves_only(client: TestClient, mt1):
    base = f"{API}/assessments/{mt1['aid']}"
    report = client.get(f"{base}/questions/validate").json()
    # No CO needed on Q1, Q1(a), Q2 …; every leaf is tagged
    assert report["errors"] == []
    # Without the group: 4 + 3 + 3 + 3 = 13, leaves only (parents' own marks not added again)
    mismatch = [w for w in report["warnings"] if w["code"] == "TOTAL_MARKS_MISMATCH"]
    assert mismatch and "add up to 13 marks" in mismatch[0]["message"]

    q = mt1["q"]
    created = client.post(f"{base}/question-groups", json={
        "label": "Q2–Q4", "choose_count": 2, "question_ids": [q["Q2"]["id"], q["Q3"]["id"], q["Q4"]["id"]],
    })
    assert created.status_code == 201, created.text
    report = client.get(f"{base}/questions/validate").json()
    # 4 + best 2 of {3, 3, 3} = 10: the assessment's total
    assert report["errors"] == []
    assert "TOTAL_MARKS_MISMATCH" not in [w["code"] for w in report["warnings"]]
    assert client.post(f"{base}/questions/approve").status_code == 200


def test_groups_are_made_of_top_level_questions(client: TestClient, mt1):
    base = f"{API}/assessments/{mt1['aid']}"
    q = mt1["q"]
    refused = client.post(f"{base}/question-groups", json={
        "label": "a or b", "choose_count": 1, "question_ids": [q["Q2(a)"]["id"], q["Q2(b)"]["id"]],
    })
    assert refused.status_code == 422
    assert "not sub-parts" in refused.json()["error"]["message"]
    refused = client.put(f"{base}/questions/{q['Q2']['id']}/co-tags", json={"co_ids": [mt1["co"]["CO1"]]})
    assert refused.status_code == 422


def test_one_top_level_group_is_suggested_for_the_mt1_paper(client: TestClient, mt1):
    base = f"{API}/assessments/{mt1['aid']}"
    suggestions = client.get(f"{base}/question-groups/suggestions")
    assert suggestions.status_code == 200, suggestions.text
    data = suggestions.json()
    # One suggestion: Q2, Q3, Q4 — not Q1 (compulsory), never a sub-part, never twice
    assert len(data) == 1
    assert data[0]["question_nos"] == ["Q2", "Q3", "Q4"]
    assert data[0]["choice_group"] == CHOICE

    # Once confirmed, nothing is suggested any more
    client.post(f"{base}/question-groups", json={
        "label": "Q2–Q4", "choose_count": 2, "question_ids": data[0]["question_ids"],
    })
    assert client.get(f"{base}/question-groups/suggestions").json() == []


def test_suggestions_skip_sub_parts_on_a_paper_saved_without_parents(
    client: TestClient, db_session: Session, mt1
):
    """A paper saved before T2.3b: flat rows, no parent links."""
    for row in db_session.query(Question).filter(Question.assessment_id == uuid.UUID(mt1["aid"])):
        if row.parent_question_id is not None:
            row.parent_question_id = None
    for no in ("Q1", "Q1(a)", "Q1(b)", "Q2", "Q3", "Q4"):
        db_session.query(Question).filter(Question.id == uuid.UUID(mt1["q"][no]["id"])).delete()
    db_session.commit()
    assert client.get(f"{API}/assessments/{mt1['aid']}/question-groups/suggestions").json() == []


def test_other_faculty_get_404_on_suggestions(client_for, db_session: Session, mt1):
    from tests.conftest import make_user

    other = client_for(make_user(db_session, full_name="Other Teacher"))
    assert other.get(f"{API}/assessments/{mt1['aid']}/question-groups/suggestions").status_code == 404
