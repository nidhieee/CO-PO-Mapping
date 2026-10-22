"""M2.2: app bugs from the full-flow test (NEW-11 … NEW-15).

  * NEW-11 an optional group's label is worked out from its members;
  * NEW-13 the paper follows question-number order after an add or renumber;
  * NEW-14 marks validation lists the same issue once;
  * NEW-15 the ICA row of the CP scheme is a total row, and the components
    are checked against it (SCHEME_TOTAL_MISMATCH).

NEW-12 (the extraction notice) is frontend text only.
"""

import os
import sys
from decimal import Decimal
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import CoursePolicy, MarksUpload, QuestionGroup
from modules.cp.assessment_scheme import scheme_total_check
from modules.marks import marks_template as tpl
from services.course_policy_service import scheme_rows
from services.question_numbers import group_label, question_sort_key
from tests.conftest import set_review, template_file
from tests.test_t21_review_edit import ws  # noqa: F401  (fixture)

API = "/api/v1"


def _nos(client: TestClient, aid: str) -> list[str]:
    return [q["question_no"] for q in client.get(f"{API}/assessments/{aid}/questions").json()]


def _add(client: TestClient, aid: str, question_no: str, marks: float = 1, parent: str | None = None) -> str:
    body = {"question_no": question_no, "max_marks": marks}
    if parent:
        body["parent_question_id"] = parent
    response = client.post(f"{API}/assessments/{aid}/questions/manual", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


# ══════════════════════════════════════════════════════════════════════════════
# Natural order and group labels (pure)
# ══════════════════════════════════════════════════════════════════════════════

def test_natural_sort_key():
    assert question_sort_key("Q2") < question_sort_key("Q10")
    assert question_sort_key("Q1(a)(iv)") < question_sort_key("Q1(b)(i)")
    paper = ["Q10", "Q2(a)", "Q1(b)(ii)", "Q1(a)(ii)", "Q1", "Q1(b)(i)", "Q1(a)", "Q1(a)(i)", "Q1(a)(iv)", "Q1(a)(iii)"]
    assert sorted(paper, key=question_sort_key) == [
        "Q1", "Q1(a)", "Q1(a)(i)", "Q1(a)(ii)", "Q1(a)(iii)", "Q1(a)(iv)", "Q1(b)(i)", "Q1(b)(ii)", "Q2(a)", "Q10",
    ]
    # Written differently, same order; a number that is not a question number goes last
    assert sorted(["Bonus", "2", "Q.1"], key=question_sort_key) == ["Q.1", "2", "Bonus"]


def test_group_label_from_members():
    assert group_label(["Q4", "Q2", "Q3"]) == "Q2–Q4"
    assert group_label(["Q3", "Q4"]) == "Q3–Q4"
    assert group_label(["Q4", "Q2"]) == "Q2, Q4"
    assert group_label(["Q10", "Q9"]) == "Q9–Q10"
    assert group_label(["Q2", "Q2(a)"]) == "Q2, Q2(a)"
    assert group_label([]) == ""


# ══════════════════════════════════════════════════════════════════════════════
# NEW-11: optional group labels
# ══════════════════════════════════════════════════════════════════════════════

def test_group_label_is_derived_on_create_update_and_read(client: TestClient, db_session: Session, ws):  # noqa: F811
    base = f"{API}/assessments/{ws.aid}"
    q3 = _add(client, ws.aid, "Q3", 5)
    q4 = _add(client, ws.aid, "Q4", 5)

    # A typed label is ignored: consecutive members -> a range
    created = client.post(f"{base}/question-groups", json={"label": "Q2-Q8", "choose_count": 2, "question_ids": [q4, ws.q["Q2"], q3]})
    assert created.status_code == 201, created.text
    group = created.json()
    assert group["label"] == "Q2–Q4"
    assert group["question_nos"] == ["Q2", "Q3", "Q4"]

    # Members edited: not consecutive any more -> a list
    edited = client.patch(f"{base}/question-groups/{group['id']}", json={"question_ids": [ws.q["Q2"], q4], "choose_count": 1})
    assert edited.status_code == 200, edited.text
    assert edited.json()["label"] == "Q2, Q4"
    assert db_session.get(QuestionGroup, group["id"]).label == "Q2, Q4"

    # A group saved with the extracted label reads with the derived one
    db_session.get(QuestionGroup, group["id"]).label = "Q2-Q8"
    db_session.commit()
    assert client.get(f"{base}/question-groups").json()[0]["label"] == "Q2, Q4"
    validation = client.get(f"{base}/questions/validate").json()
    assert all("Q2-Q8" not in item["message"] for item in validation["errors"] + validation["warnings"])

    # The marks template notes the same label
    set_review(db_session, class_id=ws.cls.id, assessment_id=ws.aid, cp=True, qp=True)
    content = client.get(f"{base}/marks-template.xlsx").content
    sheet = load_workbook(BytesIO(content))[tpl.MARKS_SHEET]
    texts = [str(c.value) for row in sheet.iter_rows(max_row=tpl.HEADER_ROW) for c in row if c.value]
    assert any("Q2, Q4: any 1" in t for t in texts), texts


def test_suggestion_label_is_derived(client: TestClient, db_session: Session, ws):  # noqa: F811
    base = f"{API}/assessments/{ws.aid}"
    q3 = _add(client, ws.aid, "Q3", 5)
    q4 = _add(client, ws.aid, "Q4", 5)
    # The extraction read the choice as "Q2-Q8" on Q3 and Q4 only
    from models import Question
    for qid in (q3, q4):
        question = db_session.get(Question, qid)
        question.choice_group, question.is_compulsory = "Q2-Q8", False
    db_session.commit()

    suggestions = client.get(f"{base}/question-groups/suggestions").json()
    assert len(suggestions) == 1
    assert suggestions[0]["label"] == "Q3–Q4"
    assert suggestions[0]["choice_group"] == "Q2-Q8"


# ══════════════════════════════════════════════════════════════════════════════
# NEW-13: question order
# ══════════════════════════════════════════════════════════════════════════════

def test_hand_added_sub_part_goes_in_number_order(client: TestClient, db_session: Session, ws):  # noqa: F811
    aid = ws.aid
    _add(client, aid, "Q1(b)(i)", 2.5, parent=ws.q["Q1"])
    added = _add(client, aid, "Q1(b)(ii)", 2.5, parent=ws.q["Q1"])
    assert _nos(client, aid) == ["Q1", "Q1(b)(i)", "Q1(b)(ii)", "Q2"]

    questions = client.get(f"{API}/assessments/{aid}/questions").json()
    assert [q["display_order"] for q in questions] == [0, 1, 2, 3]
    co = {"co_ids": [ws.co["CO1"]]}
    for q in questions:
        if q["question_no"].startswith("Q1("):
            client.put(f"{API}/assessments/{aid}/questions/{q['id']}/co-tags", json=co)

    # The marks template columns come out in number order
    set_review(db_session, class_id=ws.cls.id, assessment_id=aid, cp=True, qp=True)
    content = client.get(f"{API}/assessments/{aid}/marks-template.xlsx").content
    sheet = load_workbook(BytesIO(content))[tpl.MARKS_SHEET]
    headers = [sheet.cell(tpl.HEADER_ROW, c).value for c in range(1, sheet.max_column + 1)]
    assert headers[: 3 + 3] == ["SAP ID", "Roll no", "Name", "Q1(b)(i)", "Q1(b)(ii)", "Q2"]
    assert added in [q["id"] for q in questions]


def test_questions_are_always_listed_in_number_order(client: TestClient, db_session: Session, ws):  # noqa: F811
    """NEW-19 (DEC-106, updates DEC-104): a stored manual order no longer
    changes what is listed; the paper is always read in number order."""
    aid = ws.aid
    url = f"{API}/assessments/{aid}/questions"
    assert client.put(f"{url}/reorder", json={"question_ids": [ws.q["Q2"], ws.q["Q1"]]}).status_code == 200
    assert _nos(client, aid) == ["Q1", "Q2"]

    q10 = _add(client, aid, "Q10", 1)
    _add(client, aid, "Q3", 1)
    assert _nos(client, aid) == ["Q1", "Q2", "Q3", "Q10"]

    assert client.patch(f"{url}/{q10}", json={"question_no": "Q0"}).status_code == 200
    assert _nos(client, aid) == ["Q0", "Q1", "Q2", "Q3"]


def test_extraction_saves_in_number_order(client: TestClient, db_session: Session, fake_llm, ws):  # noqa: F811
    from tests.test_t21_review_edit import _upload_qp

    question = lambda no, co: {  # noqa: E731
        "question_no": no, "text": no, "marks": 1.0, "section": None,
        "is_compulsory": True, "choice_group": None, "co_ids": [co],
    }
    fake_llm.qp_fixture = {"questions": [
        question("Q2", "CO2"), question("Q1(b)(ii)", "CO1"), question("Q1(a)", "CO1"), question("Q1(b)(i)", "CO1"),
    ]}
    set_review(db_session, class_id=ws.cls.id, cp=True)
    client.delete(f"{API}/assessments/{ws.aid}/questions")
    job = _upload_qp(client, ws.aid, ws.policy_id)
    assert job["status"] == "succeeded", job
    # Derived parents (Q1, Q1(b)) sit just before their first sub-part
    assert _nos(client, ws.aid) == ["Q1", "Q1(a)", "Q1(b)", "Q1(b)(i)", "Q1(b)(ii)", "Q2"]


# ══════════════════════════════════════════════════════════════════════════════
# NEW-14: no duplicate issues in marks validation
# ══════════════════════════════════════════════════════════════════════════════

def test_marks_validate_lists_each_issue_once(client: TestClient, db_session: Session, ws):  # noqa: F811
    aid = ws.aid
    set_review(db_session, class_id=ws.cls.id, assessment_id=aid, cp=True, qp=True)
    saved = client.post(f"{API}/assessments/{aid}/marks-uploads", files=template_file(client, aid))
    assert saved.status_code in (200, 201), saved.text

    upload = db_session.query(MarksUpload).filter(MarksUpload.assessment_id == ws.assessment.id).one()
    sheet = upload.validation_result[tpl.MARKS_SHEET]
    upload.validation_result = {
        **upload.validation_result,
        tpl.MARKS_SHEET: {**sheet, "warnings": ["SAP 60001: the name is blank."] * 3 + ["SAP 60002: the name is blank."]},
    }
    db_session.commit()

    report = client.get(f"{API}/assessments/{aid}/marks/validate").json()
    keys = [(i["code"], i["message"], str((i["ref"] or {}).get("id"))) for i in report["errors"] + report["warnings"]]
    assert len(keys) == len(set(keys))
    import_warnings = [i["message"] for i in report["warnings"] if i["code"] == "IMPORT_WARNING"]
    assert import_warnings == [
        f"{tpl.MARKS_SHEET}: SAP 60001: the name is blank.", f"{tpl.MARKS_SHEET}: SAP 60002: the name is blank.",
    ]


# ══════════════════════════════════════════════════════════════════════════════
# NEW-15: the ICA row and SCHEME_TOTAL_MISMATCH
# ══════════════════════════════════════════════════════════════════════════════

SCHEME_40 = [
    {"assessment_type": "Class Test-1", "weightage": "10 marks", "rules": ""},
    {"assessment_type": "Class Test-2", "weightage": "10 marks", "rules": ""},
    {"assessment_type": "Presentation based on Application", "weightage": "10 marks", "rules": ""},
    {"assessment_type": "Class Participation", "weightage": "10 marks", "rules": ""},
    {"assessment_type": "Internal Continuous Assessment (ICA)", "weightage": "50 marks", "rules": ""},
    {"assessment_type": "Term End Examination (TEE)", "weightage": "50 marks", "rules": ""},
]
SCHEME_50 = [{"assessment_type": "Tutorial", "weightage": "10 marks", "rules": ""}, *SCHEME_40]


def test_scheme_rows_flag_the_ica_row_as_a_total():
    rows = scheme_rows(SCHEME_40)
    ica = rows[4]
    assert ica["is_total"] is True and ica["cards"] == 0 and ica["in_attainment"] is True
    assert ica["total_marks"] == Decimal("50")
    tee = rows[5]
    assert tee["in_attainment"] is False and tee["is_total"] is False and tee["cards"] == 0
    assert [r["cards"] for r in rows[:4]] == [1, 1, 1, 1] and not any(r["is_total"] for r in rows[:4])


def test_scheme_total_check():
    assert scheme_total_check(SCHEME_40) == {
        "name": "Internal Continuous Assessment (ICA)", "total_marks": Decimal("50"), "components_total": Decimal("40"),
    }
    check = scheme_total_check(SCHEME_50)
    assert check["components_total"] == check["total_marks"] == Decimal("50")
    # Nothing to compare: no ICA row, or a component without marks
    assert scheme_total_check(SCHEME_40[:4]) is None
    assert scheme_total_check([{"assessment_type": "Project", "weightage": "", "rules": ""}, SCHEME_40[4]]) is None


@pytest.mark.parametrize("scheme, fires", [(SCHEME_40, True), (SCHEME_50, False)])
def test_scheme_total_mismatch_warning(client: TestClient, db_session: Session, ws, scheme, fires):  # noqa: F811
    db_session.get(CoursePolicy, ws.policy_id).assessment_scheme = scheme
    db_session.commit()
    report = client.get(f"{API}/course-policies/{ws.policy_id}/validate").json()
    mismatch = [w for w in report["warnings"] if w["code"] == "SCHEME_TOTAL_MISMATCH"]
    assert all(e["code"] != "SCHEME_TOTAL_MISMATCH" for e in report["errors"])
    if fires:
        assert [w["message"] for w in mismatch] == [
            "The components add up to 40 marks but Internal Continuous Assessment (ICA) is 50 marks."
        ]
    else:
        assert mismatch == []
