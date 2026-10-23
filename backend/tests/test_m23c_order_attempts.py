"""M2.3c: questions in number order everywhere (NEW-19) and the attempt rule
per top-level question (NEW-20).

NEW-19: a paper saved earlier with its parts out of order (Q1(b)(ii) last)
is listed, templated, calculated and reported in question-number order; the
up / down arrows swap numbers with the neighbouring sibling, sub-parts
included, and marks, CO tags and groups follow the question; a template
downloaded in the old column order still uploads.

NEW-20 (engine v3): absent (AB, no number) is left out; any answered part
makes the question attempted, its blank parts 0; a compulsory question left
blank is attempted with 0; a fully blank optional question is not attempted.
Both workbooks follow the same rule through helper columns (pycel).
"""

import io
import os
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

from models import AuditLog, Question, QuestionAttainment, QuestionCOMapping, QuestionGroup, StudentMark  # noqa: E402
from modules.attainment import engine  # noqa: E402
from modules.attainment.engine import ABSENT, EngineQuestion  # noqa: E402
from modules.marks import marks_template as tpl  # noqa: E402
from services import class_report_service, marks_template_service, report_service  # noqa: E402
from tests.conftest import fill_template, make_assessment, set_review  # noqa: E402
from tests.test_t32_marks_template import LEAVES, _download, _post, _row, ws  # noqa: E402, F401

API = "/api/v1"
D = Decimal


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


def _upload(client: TestClient, db_session: Session, aid: str, rows: list) -> str:
    saved = _post(client, aid, fill_template(_download(client, aid), rows), dry_run=False)
    assert saved.status_code == 201, saved.text
    set_review(db_session, assessment_id=aid, marks=True)
    return saved.json()["marks_upload"]["id"]


def _generate(client: TestClient, aid: str, upload_id: str) -> dict:
    calc = client.post(f"{API}/assessments/{aid}/attainment-calculations", json={"marks_upload_id": upload_id})
    assert calc.status_code == 201, calc.text
    return calc.json()


def _report(client: TestClient, calc_id: str, policy_id) -> bytes:
    created = client.post(
        f"{API}/attainment-calculations/{calc_id}/reports",
        params={"course_policy_id": str(policy_id), "regenerate": "true"},
    )
    assert created.status_code == 201, created.text
    return client.get(f"{API}/reports/{created.json()['id']}/download").content


def _class_report(client: TestClient, class_id) -> bytes:
    assert client.post(f"{API}/classes/{class_id}/report").status_code == 201
    return client.get(f"{API}/classes/{class_id}/report/download").content


def _compiler(content: bytes, tmp_path, name: str) -> ExcelCompiler:
    path = os.path.join(tmp_path, name)
    with open(path, "wb") as f:
        f.write(content)
    return ExcelCompiler(filename=path)


def _nos(client: TestClient, aid: str) -> list[str]:
    return [q["question_no"] for q in client.get(f"{API}/assessments/{aid}/questions").json()]


def _ids(db_session: Session, ws) -> dict[str, object]:
    return {q.question_no: q.id for q in db_session.scalars(select(Question).where(Question.assessment_id == ws.assessment.id))}


# ══════════════════════════════════════════════════════════════════════════════
# NEW-20: the attempt rule (engine, pure)
# ══════════════════════════════════════════════════════════════════════════════

# Q1 compulsory (two parts); Q2 and Q4 optional, Q4 in two parts
QS = [
    EngineQuestion(id="Q1(a)", max_marks=D(2), co_ids=("CO1",), unit="Q1"),
    EngineQuestion(id="Q1(b)", max_marks=D(2), co_ids=("CO1",), unit="Q1"),
    EngineQuestion(id="Q2", max_marks=D(5), co_ids=("CO2",), unit="Q2", optional=True),
    EngineQuestion(id="Q4(a)", max_marks=D(5), co_ids=("CO2",), unit="Q4", optional=True),
    EngineQuestion(id="Q4(b)", max_marks=D(5), co_ids=("CO2",), unit="Q4", optional=True),
]


def test_an_answered_part_makes_the_blank_parts_zero():
    out = engine.attempt_marks(QS, [{"Q1(a)": D(2), "Q1(b)": D(1), "Q4(a)": D(4), "Q4(b)": None}])
    assert (out["Q4(a)"], out["Q4(b)"]) == ([D(4)], [D(0)])
    results = {r.question_id: r for r in engine.question_results(QS, out)}
    # Counted on both parts: Q4(b) is attempted with 0, not left out (no inflated %)
    assert (results["Q4(a)"].attempted, results["Q4(b)"].attempted) == (1, 1)
    assert results["Q4(b)"].percentage == 0


def test_a_skipped_optional_question_is_not_attempted():
    out = engine.attempt_marks(QS, [{"Q1(a)": D(1), "Q1(b)": D(1), "Q2": D(5)}])
    assert out["Q4(a)"] == [None] and out["Q4(b)"] == [None]
    assert out["Q2"] == [D(5)]


def test_a_compulsory_question_left_blank_counts_as_zero():
    out = engine.attempt_marks(QS, [{"Q1(a)": None, "Q1(b)": None, "Q4(a)": D(3), "Q4(b)": D(2)}])
    assert (out["Q1(a)"], out["Q1(b)"]) == ([D(0)], [D(0)])


def test_an_absent_student_is_left_out_of_everything():
    every_cell = {q.id: ABSENT for q in QS}
    ab_and_blanks = {"Q1(a)": ABSENT, "Q1(b)": ABSENT}
    out = engine.attempt_marks(QS, [every_cell, ab_and_blanks])
    assert all(values == [None, None] for values in out.values())
    assert engine.is_absent(every_cell.values()) and engine.is_absent([ABSENT, None])
    assert not engine.is_absent([None, None])          # a blank row is present (compulsory = 0)


def test_partly_absent_counts_ab_as_blank():
    cells = {"Q1(a)": D(2), "Q1(b)": ABSENT, "Q4(a)": ABSENT, "Q4(b)": ABSENT}
    assert engine.partly_absent(cells.values()) and not engine.is_absent(cells.values())
    out = engine.attempt_marks(QS, [cells])
    assert out["Q1(b)"] == [D(0)]                       # inside an attempted compulsory question
    assert out["Q4(a)"] == [None]                       # an optional question with no number
    assert not engine.partly_absent([ABSENT, None])


def test_marks_only_blank_counts_as_zero():
    marks = EngineQuestion(id="Marks", max_marks=D(20), co_ids=("CO1",))
    out = engine.attempt_marks([marks], [{"Marks": None}, {"Marks": D(10)}, {"Marks": ABSENT}])
    assert out["Marks"] == [D(0), D(10), None]
    result = engine.question_result(marks, out["Marks"])
    assert (result.attempted, result.attained) == (2, 1)


def test_leaves_of_one_question_share_one_attempting_count():
    students = [
        {"Q1(a)": D(2), "Q1(b)": None, "Q4(a)": D(1)},
        {"Q1(a)": None, "Q1(b)": D(1), "Q2": D(4)},
        {"Q1(a)": ABSENT, "Q1(b)": ABSENT, "Q2": ABSENT, "Q4(a)": ABSENT, "Q4(b)": ABSENT},
        {"Q4(b)": D(5)},
    ]
    results = {r.question_id: r for r in engine.question_results(QS, engine.attempt_marks(QS, students))}
    assert results["Q1(a)"].attempted == results["Q1(b)"].attempted == 3
    assert results["Q4(a)"].attempted == results["Q4(b)"].attempted == 2
    assert results["Q2"].attempted == 1
    assert engine.ENGINE_VERSION == "v4-dld"


# ══════════════════════════════════════════════════════════════════════════════
# NEW-20 through the API and both workbooks
# ══════════════════════════════════════════════════════════════════════════════

# Columns: Q1(a) 2, Q1(b)(i) 1.5, Q1(b)(ii) 1.5, Q2 5, Q3(a) 2.5, Q3(b) 2.5, Q4 5; Q2–Q4 any 2
ROWS = [
    _row("60001", "1", "Asha", 0.8, 0.6, "AB", 5, 1, None, None),       # partial AB; Q3(b) blank in an answered Q3
    _row("60002", "2", "Bala", 0.79, 1.5, 1.5, None, None, None, 4),     # skipped optional Q2 and Q3
    _row("60003", "3", "Chen", None, None, None, 5, 2.5, 1, None),       # left compulsory Q1 blank
    _row("60004", "4", "Devi", "AB", "AB", "AB", "AB", "AB", "AB", "AB"),  # absent
]
# Attempting per top-level question: Q1 3 (Asha, Bala, Chen), Q2 2, Q3 2, Q4 1
ATTEMPTING = {"Q1(a)": 3, "Q1(b)(i)": 3, "Q1(b)(ii)": 3, "Q2": 2, "Q3(a)": 2, "Q3(b)": 2, "Q4": 1}


@pytest.fixture
def calculated(client: TestClient, db_session: Session, ws):
    upload_id = _upload(client, db_session, ws.aid, ROWS)
    return ws, _generate(client, ws.aid, upload_id)


def test_generate_counts_attempts_per_top_level_question(calculated):
    _, calc = calculated
    assert calc["calculation_version"] == "v4-dld"
    rows = {r["question_no"]: r for r in calc["question_attainments"]}
    assert {no: r["valid_student_count"] for no, r in rows.items()} == ATTEMPTING
    # Q1(a): Asha 0.8 (= 40% of 2) passes, Bala 0.79 and Chen's blank (0) do not
    assert rows["Q1(a)"]["students_above_threshold"] == 1
    # Q3(b): Asha answered Q3(a) and left Q3(b) blank (0); Chen's 1 = 40% of 2.5 passes
    assert (rows["Q3(b)"]["valid_student_count"], rows["Q3(b)"]["students_above_threshold"]) == (2, 1)


def test_partly_absent_is_a_marks_check_warning(client: TestClient, calculated):
    ws_, _ = calculated
    warnings = client.get(f"{API}/assessments/{ws_.aid}/marks/validate").json()["warnings"]
    partly = [w["message"] for w in warnings if w["code"] == "PARTLY_ABSENT"]
    # Asha has numbers and an AB; Devi (all AB) is absent, not a warning
    assert partly == ["SAP 60001: AB in some questions only."]


def test_marks_only_blank_counts_as_zero_through_the_api(client: TestClient, db_session: Session, ws):
    project = make_assessment(db_session, class_id=ws.cls.id, name="Mini Project", type="Project", total_marks=20)
    db_session.commit()
    pid = str(project.id)
    upload_id = _upload(client, db_session, pid, [
        ["60001", "1", "Asha", 8], ["60002", "2", "Bala", None], ["60003", "3", "Chen", "AB"],
    ])
    calc = _generate(client, pid, upload_id)
    assert {(r["valid_student_count"], r["students_above_threshold"]) for r in calc["question_attainments"]} == {(2, 1)}


def test_both_workbooks_follow_the_attempt_rule(client: TestClient, db_session: Session, calculated, tmp_path):
    ws_, calc = calculated
    q_pct = {
        qa.question.question_no: qa.attainment_percentage
        for qa in db_session.scalars(select(QuestionAttainment).where(QuestionAttainment.calculation_id == calc["id"]))
    }

    # Per-assessment report: Marks holds marks only; the helper columns are on
    # the hidden Workings sheet, one row per student aligned with Marks (M2.4)
    content = _report(client, calc["id"], ws_.policy.id)
    wb = openpyxl.load_workbook(io.BytesIO(content))
    marks = wb["Marks"]
    assert marks.max_column == 10 and marks.max_row == 7      # SAP ID, Roll no, Name, 7 questions; 4 students
    assert [marks.cell(1, c).value for c in range(1, 11)] == ["SAP ID", "Roll no", "Name", *LEAVES]
    workings = wb["Workings"]
    assert workings.sheet_state == "hidden" and wb.sheetnames[-1] == "Workings"
    assert [workings.cell(1, c).value for c in range(1, 7)] == [
        "SAP ID", "Absent", "Attempted Q1", "Attempted Q2", "Attempted Q3", "Attempted Q4",
    ]
    assert [workings.cell(2, c).value for c in range(1, 7)] == ["Compulsory (1/0)", None, 1, 0, 0, 0]
    sheet = wb["Attainment"]
    for c in range(3, 10):
        assert sheet.cell(6, c).value.startswith("=SUM('Workings'!$"), sheet.cell(6, c).value
    compiler = _compiler(content, tmp_path, "report.xlsx")
    for c in range(3, 10):
        no = sheet.cell(3, c).value
        letter = openpyxl.utils.get_column_letter(c)
        assert compiler.evaluate(f"Attainment!{letter}6") == ATTEMPTING[no], no
        assert _close(compiler.evaluate(f"Attainment!{letter}7"), q_pct[no]), no
    assert [compiler.evaluate(f"Workings!B{r}") for r in range(4, 8)] == [0, 0, 0, 1]   # Devi absent
    # Aligned: Workings row r is the student on Marks row r
    assert [compiler.evaluate(f"Workings!A{r}") for r in range(4, 8)] == [marks.cell(r, 1).value for r in range(4, 8)]

    # Class workbook: Details sheets hold marks only; one hidden Workings sheet, a block per card
    content = _class_report(client, ws_.cls.id)
    wb = openpyxl.load_workbook(io.BytesIO(content))
    details = wb["MT 1(Details & Grades)"]
    header = next(r for r in range(1, details.max_row + 1) if details.cell(r, 1).value == "SAP ID")
    heads = [details.cell(header, c).value for c in range(1, details.max_column + 1)]
    assert "Absent" not in heads and not any(str(h).startswith("Attempted") for h in heads)
    workings = wb["Workings"]
    assert workings.sheet_state == "hidden" and wb.sheetnames[-1] == "Workings"
    assert workings["A1"].value == "MT 1(Details & Grades)"
    assert [workings.cell(2, c).value for c in range(1, 7)] == [
        "SAP ID", "Absent", "Attempted Q1", "Attempted Q2", "Attempted Q3", "Attempted Q4",
    ]
    labels = {details.cell(r, 2).value: r for r in range(1, details.max_row + 1)}
    compiler = _compiler(content, tmp_path, "class.xlsx")
    q_row, att_row, pct_row = (
        labels["Question No."], labels["Students attempting the Question"], labels["% Attainment"],
    )
    for c in range(3, 10):
        no = details.cell(q_row, c).value
        letter = openpyxl.utils.get_column_letter(c)
        assert compiler.evaluate(f"'{details.title}'!{letter}{att_row}") == ATTEMPTING[no], no
        assert _close(compiler.evaluate(f"'{details.title}'!{letter}{pct_row}"), q_pct[no]), no


# ══════════════════════════════════════════════════════════════════════════════
# NEW-19: number order everywhere
# ══════════════════════════════════════════════════════════════════════════════

def test_a_paper_saved_out_of_order_is_read_in_number_order(
    client: TestClient, db_session: Session, ws, tmp_path,
):
    # Saved before M2.2's re-sort: Q1(b)(ii) last, Q1(a) after Q2
    ids = _ids(db_session, ws)
    db_session.get(Question, ids["Q1(b)(ii)"]).display_order = 99
    db_session.get(Question, ids["Q1(a)"]).display_order = 50
    db_session.commit()

    assert _nos(client, ws.aid) == [
        "Q1", "Q1(a)", "Q1(b)", "Q1(b)(i)", "Q1(b)(ii)", "Q2", "Q3", "Q3(a)", "Q3(b)", "Q4",
    ]
    template = openpyxl.load_workbook(io.BytesIO(_download(client, ws.aid)))["Marks"]
    assert [template.cell(tpl.HEADER_ROW, c).value for c in range(4, 11)] == LEAVES
    assert template.cell(6, 1).value == tpl.FILL_IN_NOTE

    upload_id = _upload(client, db_session, ws.aid, ROWS)
    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    assert [q["question_no"] for q in grid["questions"]] == LEAVES
    calc = _generate(client, ws.aid, upload_id)

    report = openpyxl.load_workbook(io.BytesIO(_report(client, calc["id"], ws.policy.id)))
    assert [report["Marks"].cell(1, c).value for c in range(4, 11)] == LEAVES
    assert [report["Attainment"].cell(3, c).value for c in range(3, 10)] == LEAVES
    details = openpyxl.load_workbook(io.BytesIO(_class_report(client, ws.cls.id)))["MT 1(Details & Grades)"]
    header = next(r for r in range(1, details.max_row + 1) if details.cell(r, 1).value == "SAP ID")
    assert [details.cell(header, c).value for c in range(3, 10)] == LEAVES


def test_an_old_template_in_another_column_order_still_uploads(client: TestClient, db_session: Session, ws):
    """A template downloaded while the paper was in another order: columns are
    matched by the question ids in _meta, not by position."""
    paper = marks_template_service._paper(db_session, ws.assessment)
    order = [6, 0, 1, 2, 3, 4, 5]                      # Q4 first, as an older order had it
    spec = paper.spec
    spec.columns = [spec.columns[i] for i in order]
    content = tpl.build_template(spec, marks_template_service._signing_key())
    marks = [0.8, 0.6, 1.5, 5, 1, None, 4]           # in the paper's (number) order
    filled = fill_template(content, [["60001", "1", "Asha", *[marks[i] for i in order]]])
    saved = _post(client, ws.aid, filled, dry_run=False)
    assert saved.status_code == 201, saved.text

    ids = _ids(db_session, ws)
    stored = {
        qid: mark for qid, mark in db_session.execute(
            select(StudentMark.question_id, StudentMark.marks).where(StudentMark.assessment_id == ws.assessment.id)
        )
    }
    for no, mark in zip(LEAVES, marks):
        assert _close(stored[ids[no]], mark), no


def test_the_arrows_swap_numbers_with_sub_parts(client: TestClient, db_session: Session, ws):
    upload_id = _upload(client, db_session, ws.aid, ROWS)
    assert upload_id
    before = _ids(db_session, ws)
    url = f"{API}/assessments/{ws.aid}/questions"

    # Verified: locked like any number edit
    assert client.post(f"{url}/{before['Q3']}/move", json={"direction": "up"}).status_code == 409
    set_review(db_session, assessment_id=ws.aid, qp=False)
    # Q1 is already first at the top level; Q1(a) is first among Q1's parts
    assert client.post(f"{url}/{before['Q1']}/move", json={"direction": "up"}).status_code == 422
    assert client.post(f"{url}/{before['Q1(a)']}/move", json={"direction": "up"}).status_code == 422

    moved = client.post(f"{url}/{before['Q3']}/move", json={"direction": "up"})
    assert moved.status_code == 200, moved.text
    assert [q["question_no"] for q in moved.json()] == [
        "Q1", "Q1(a)", "Q1(b)", "Q1(b)(i)", "Q1(b)(ii)", "Q2", "Q2(a)", "Q2(b)", "Q3", "Q4",
    ]
    db_session.expire_all()
    after = {q.id: q.question_no for q in db_session.scalars(select(Question).where(Question.assessment_id == ws.assessment.id))}
    assert (after[before["Q3"]], after[before["Q3(a)"]], after[before["Q3(b)"]], after[before["Q2"]]) == (
        "Q2", "Q2(a)", "Q2(b)", "Q3",
    )
    # CO tags, group and marks are keyed by id: they follow the question
    codes = {
        m.question_id: m.course_outcome.code
        for m in db_session.scalars(select(QuestionCOMapping).where(QuestionCOMapping.question_id.in_([before["Q3(a)"], before["Q2"]])))
    }
    assert codes == {before["Q3(a)"]: "CO1", before["Q2"]: "CO2"}
    group = db_session.scalar(select(QuestionGroup).where(QuestionGroup.assessment_id == ws.assessment.id))
    members = {q.id for q in db_session.scalars(select(Question).where(Question.group_id == group.id))}
    assert members == {before["Q2"], before["Q3"], before["Q4"]} and group.label == "Q2–Q4"
    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    asha = next(s for s in grid["students"] if s["identifier"] == "60001")
    by_no = dict(zip([q["question_no"] for q in grid["questions"]], asha["marks"]))
    assert (by_no["Q2(a)"], by_no["Q3"]) == (1, 5)          # her Q3(a) 1 and Q2 5, renamed

    entries = list(db_session.scalars(
        select(AuditLog).where(AuditLog.action == "qp.edit", AuditLog.entity_id == ws.assessment.id)
    ))
    assert len(entries) == 1 and entries[0].summary == "Moved Q3 up: Q3 and Q2 swapped numbers"

    # And back down
    back = client.post(f"{url}/{before['Q3']}/move", json={"direction": "down"})
    assert back.status_code == 200
    db_session.expire_all()
    assert db_session.get(Question, before["Q3(b)"]).question_no == "Q3(b)"
