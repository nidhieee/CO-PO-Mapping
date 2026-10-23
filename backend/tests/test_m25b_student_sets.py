"""M2.5b: each student is scored with their own set's CO tags (DEC-112).

The MT 1 paper of test_t32 (Q1(a) CO1, Q1(b)(i) CO2, Q1(b)(ii) CO1, Q2 CO2,
Q3(a) CO1, Q3(b) CO2, Q4 CO1; any 2 of Q2–Q4) gets a Set B with the same
structure and swapped COs, like DM MT-1: Q3(a) CO2, Q3(b) CO1, Q4 CO2.
Four students: S1 and S2 wrote Set A, S3 and S4 Set B.

Thresholds (40%): Q1(a) 0.8, Q1(b)(i)/(ii) 0.6, Q2 2, Q3(a)/(b) 1, Q4 2.

    marks       Q1(a) (i)  (ii)  Q2   Q3(a) Q3(b) Q4    attempts
    S1 (A)      2     1.5  1.5   5    2.5   0     -     Q1 Q2 Q3
    S2 (A)      0     0    1     -    0     2.5   5     Q1 Q3 Q4
    S3 (B)      1     1    0     2    -     -     4     Q1 Q2 Q4
    S4 (B)      2     0.5  1.5   -    2     1     1     Q1 Q3 Q4

Per (question, CO), only the students whose own set tags it:
    CO1: Q1(a) 3/4 = 75, Q1(b)(ii) 3/4 = 75, Q3(a) Set A 1/2 = 50,
         Q3(b) Set B 1/1 = 100, Q4 Set A 1/1 = 100      -> 400/5 = 80
    CO2: Q1(b)(i) 2/4 = 50, Q2 2/2 = 100, Q3(a) Set B 1/1 = 100,
         Q3(b) Set A 1/2 = 50, Q4 Set B 1/2 = 50        -> 350/5 = 70
(Set A's tags for everyone, v3, would give CO1 70.83 and CO2 61.11.)

S4 moved to Set A: CO1 Q1(a) 75, (ii) 75, Q3(a) 2/3, Q4 1/2 -> 66.67;
CO2 (i) 50, Q2 100, Q3(b) 2/3, Q4 Set B (S3) 1/1 -> 79.17; Set B's
Q3(a)/(b) have nobody attempting and drop out.
"""

import io
import os
import sys
from decimal import Decimal

import openpyxl
import pytest
from fastapi.testclient import TestClient
from pycel import ExcelCompiler
from sqlalchemy import func, select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, AuditLog, MarksUpload, Question, QuestionAttainment, Student, StudentMarkSet  # noqa: E402
from modules.attainment import engine  # noqa: E402
from modules.attainment.engine import EngineQuestion  # noqa: E402
from modules.marks import marks_template as tpl  # noqa: E402
from scripts.verify_attainment import exit_code, verify_class  # noqa: E402
from services import class_report_service, report_service  # noqa: E402
from tests.conftest import fill_template, make_assessment, set_review  # noqa: E402
from tests.test_t32_marks_template import COS, LEAVES, MAXES, _download, _post, ws  # noqa: E402, F401

API = "/api/v1"
D = Decimal

SET_B_COS = {"Q3(a)": "CO2", "Q3(b)": "CO1", "Q4": "CO2"}
ROWS = [
    ["60001", "1", "S1", "A", 2, 1.5, 1.5, 5, 2.5, 0, None],
    ["60002", "2", "S2", "A", 0, 0, 1, None, 0, 2.5, 5],
    ["60003", "3", "S3", "B", 1, 1, 0, 2, None, None, 4],
    ["60004", "4", "S4", "B", 2, 0.5, 1.5, None, 2, 1, 1],
]
PLAIN = {"Q1(a)": 75, "Q1(b)(i)": 50, "Q1(b)(ii)": 75, "Q2": 100, "Q3(a)": D(200) / 3, "Q3(b)": D(200) / 3, "Q4": D(200) / 3}
OWN_SET = {"CO1": D(80), "CO2": D(70)}
S4_IN_A = {"CO1": (75 + 75 + D(200) / 3 + 50) / 4, "CO2": (50 + 100 + D(200) / 3 + 100) / 4}


@pytest.fixture(autouse=True)
def reports_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(report_service, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(class_report_service, "OUTPUT_DIR", tmp_path)
    return tmp_path


def _close(a, b, tol=1e-2) -> bool:
    if a in (None, "") or b is None:
        return a in (None, "") and b is None
    return abs(float(a) - float(b)) <= tol


def _set_b(db: Session, assessment) -> None:
    """Set B: Set A's structure with Q3(a), Q3(b) and Q4 tagged the other way."""
    group = {"Q2", "Q3(a)", "Q3(b)", "Q4"}
    assessment.qp_sets = [
        {"label": "A", "primary": True, "filename": "mt1_A.pdf"},
        {"label": "B", "primary": False, "filename": "mt1_B.pdf", "questions": [
            {"question_no": no, "marks": m, "co_codes": [SET_B_COS.get(no, co)],
             "choice_group": "Q2-Q4" if no in group else None}
            for no, m, co in zip(LEAVES, MAXES, COS)
        ]},
    ]
    db.commit()


@pytest.fixture
def two_sets(db_session: Session, ws):  # noqa: F811
    _set_b(db_session, db_session.get(Assessment, ws.assessment.id))
    return ws


def _upload(client: TestClient, db_session: Session, aid: str, rows=ROWS) -> str:
    saved = _post(client, aid, fill_template(_download(client, aid), rows), dry_run=False)
    assert saved.status_code == 201, saved.text
    set_review(db_session, assessment_id=aid, marks=True)
    return saved.json()["marks_upload"]["id"]


def _generate(client: TestClient, aid: str, upload_id: str) -> dict:
    calc = client.post(f"{API}/assessments/{aid}/attainment-calculations", json={"marks_upload_id": upload_id})
    assert calc.status_code == 201, calc.text
    return calc.json()


def _cos(calc: dict) -> dict:
    return {c["co_code"]: c["attainment_percentage"] for c in calc["co_attainments"]}


def _compiler(content: bytes, tmp_path, name: str) -> ExcelCompiler:
    path = os.path.join(tmp_path, name)
    with open(path, "wb") as f:
        f.write(content)
    return ExcelCompiler(filename=path)


def _co_summary(sheet) -> dict[str, str]:
    """{CO code: its 'Average % Attainment' cell} from a CO summary block."""
    header = next(r for r in range(1, sheet.max_row + 1) if sheet.cell(r, 3).value == "COs")
    out = {}
    for c in range(4, sheet.max_column + 1):
        code = sheet.cell(header, c).value
        if not code:
            break
        out[code] = f"{openpyxl.utils.get_column_letter(c)}{header + 1}"
    return out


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


def _student(db: Session, ws_, sap: str):
    return db.scalar(select(Student.id).where(Student.class_id == ws_.cls.id, Student.sap_id == sap))


# ══════════════════════════════════════════════════════════════════════════════
# The rule (engine, pure)
# ══════════════════════════════════════════════════════════════════════════════

QS = [
    EngineQuestion(id=no, max_marks=D(str(m)), co_ids=(co,), unit=no.split("(")[0], optional=no[:2] in ("Q2", "Q3", "Q4"))
    for no, m, co in zip(LEAVES, MAXES, COS)
]
A_TAGS = {q.id: q.co_ids for q in QS}
B_TAGS = {no: (SET_B_COS.get(no, co),) for no, co in zip(LEAVES, COS)}


def _cells(row: list) -> dict:
    return {no: (None if v is None else D(str(v))) for no, v in zip(LEAVES, row[4:])}


def test_one_set_gives_the_v3_result():
    counted = engine.attempt_marks(QS, [_cells(r) for r in ROWS])
    plain = engine.assessment_co_percentages(QS, engine.question_results(QS, counted))
    per_set = engine.set_co_percentages(QS, engine.set_co_results(QS, counted, [A_TAGS] * len(ROWS)))
    assert per_set == plain
    assert engine.ENGINE_VERSION == "v4-dld"


def test_each_student_is_scored_with_their_own_sets_cos():
    counted = engine.attempt_marks(QS, [_cells(r) for r in ROWS])
    tags = [A_TAGS if r[3] == "A" else B_TAGS for r in ROWS]
    results = engine.set_co_results(QS, counted, tags)
    assert {k: (r.attempted, r.attained) for k, r in results.items() if k[0] in ("Q3(a)", "Q3(b)", "Q4")} == {
        ("Q3(a)", "CO1"): (2, 1), ("Q3(a)", "CO2"): (1, 1),
        ("Q3(b)", "CO2"): (2, 1), ("Q3(b)", "CO1"): (1, 1),
        ("Q4", "CO1"): (1, 1), ("Q4", "CO2"): (2, 1),
    }
    assert engine.set_co_percentages(QS, results) == OWN_SET
    # S4 in Set A instead
    tags[3] = A_TAGS
    cos = engine.set_co_percentages(QS, engine.set_co_results(QS, counted, tags))
    assert all(_close(cos[co], S4_IN_A[co], 1e-9) for co in S4_IN_A)


# ══════════════════════════════════════════════════════════════════════════════
# Template: the Set column
# ══════════════════════════════════════════════════════════════════════════════

def test_set_column_only_with_several_sets(client: TestClient, db_session: Session, ws):  # noqa: F811
    one = openpyxl.load_workbook(io.BytesIO(_download(client, ws.aid)))["Marks"]
    assert [c.value for c in one[7]][:4] == ["SAP ID", "Roll no", "Name", "Q1(a)"]
    _set_b(db_session, db_session.get(Assessment, ws.assessment.id))
    wb = openpyxl.load_workbook(io.BytesIO(_download(client, ws.aid)))
    sheet = wb["Marks"]
    assert [c.value for c in sheet[7]] == ["SAP ID", "Roll no", "Name", "Set", *LEAVES, "Final"]
    assert "Write each student's set in the Set column" in sheet["A6"].value
    lists = [dv for dv in sheet.data_validations.dataValidation if dv.type == "list"]
    assert any(dv.formula1 == '"A,B"' and "D10" in str(dv.sqref) for dv in lists)
    meta = {wb["_meta"].cell(r, 1).value: wb["_meta"].cell(r, 2).value for r in range(1, wb["_meta"].max_row + 1)}
    assert meta.get("sets") == "A,B"


def test_missing_or_unknown_set_is_a_cell_error(client: TestClient, db_session: Session, two_sets):
    rows = [list(r) for r in ROWS]
    rows[1][3] = None            # S2: marks, no set
    rows[2][3] = "c"             # S3: not a set of the paper
    preview = _post(client, two_sets.aid, fill_template(_download(client, two_sets.aid), rows), dry_run=True).json()["validation"]
    errors = [e["message"] for e in preview["errors"]]
    assert "D11: the set is missing. Write A, B." in errors
    assert 'D12: "C" is not a set of this paper (A, B).' in errors
    refused = _post(client, two_sets.aid, fill_template(_download(client, two_sets.aid), rows), dry_run=False)
    assert refused.status_code == 422


def test_preview_counts_each_set_and_save_stores_them(client: TestClient, db_session: Session, two_sets):
    content = fill_template(_download(client, two_sets.aid), [*ROWS, ["60005", "5", "S5", "b", *[None] * 7]])
    preview = _post(client, two_sets.aid, content, dry_run=True).json()["validation"]
    assert preview["sets"] == {"A": 2, "B": 3}           # lower case read as B
    _upload(client, db_session, two_sets.aid)
    stored = db_session.scalars(
        select(StudentMarkSet.set_label).where(StudentMarkSet.assessment_id == two_sets.assessment.id)
    ).all()
    assert sorted(stored) == ["A", "A", "B", "B"]
    grid = client.get(f"{API}/assessments/{two_sets.aid}/marks").json()
    assert grid["sets"] == ["A", "B"]
    assert sorted(s["set_label"] for s in grid["students"]) == ["A", "A", "B", "B"]


def test_old_single_set_template_still_uploads(client: TestClient, db_session: Session, ws):  # noqa: F811
    rows = [r[:3] + r[4:] for r in ROWS]                  # no Set column
    _upload(client, db_session, ws.aid, rows)
    assert db_session.scalar(select(func.count(StudentMarkSet.id))
                             .where(StudentMarkSet.assessment_id == ws.assessment.id)) == 0
    # A template downloaded before Set B was added is stale, not misread
    old = fill_template(_download(client, ws.aid), rows)
    _set_b(db_session, db_session.get(Assessment, ws.assessment.id))
    set_review(db_session, assessment_id=ws.aid, marks=False)
    refused = _post(client, ws.aid, old, dry_run=True, replace=True)
    assert refused.status_code == 422, refused.text
    assert tpl.SET_COL == 4


# ══════════════════════════════════════════════════════════════════════════════
# Generate, workbooks, verify
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def calculated(client: TestClient, db_session: Session, two_sets):
    upload_id = _upload(client, db_session, two_sets.aid)
    return two_sets, upload_id, _generate(client, two_sets.aid, upload_id)


def test_generate_scores_each_student_with_their_own_set(db_session: Session, calculated):
    _, _, calc = calculated
    assert calc["calculation_version"] == "v4-dld"
    cos = _cos(calc)
    assert all(_close(cos[co], OWN_SET[co], 1e-6) for co in OWN_SET), cos
    # The question table stays the plain per-question % over all students
    rows = {r["question_no"]: r["attainment_percentage"] for r in calc["question_attainments"]}
    assert all(_close(rows[no], PLAIN[no], 1e-6) for no in PLAIN), rows
    numbers = {str(q.id): q.question_no for q in db_session.scalars(
        select(Question).where(Question.assessment_id == calculated[0].assessment.id))}
    stored = {(numbers[i["question_id"]], i["co_code"]): i["percentage"]
              for i in db_session.get(_calc_model(), calc["id"]).input_snapshot["question_co"]}
    assert _close(stored[("Q3(a)", "CO1")], 50) and _close(stored[("Q3(a)", "CO2")], 100)
    assert _close(stored[("Q4", "CO1")], 100) and _close(stored[("Q4", "CO2")], 50)


def _calc_model():
    from models import AttainmentCalculation
    return AttainmentCalculation


def test_both_workbooks_pick_students_by_set(client: TestClient, db_session: Session, calculated, tmp_path):
    ws_, _, calc = calculated
    q_pct = {
        qa.question.question_no: qa.attainment_percentage
        for qa in db_session.scalars(select(QuestionAttainment).where(QuestionAttainment.calculation_id == calc["id"]))
    }

    # Per-assessment report: Set in Marks!D, the questions from E
    content = _report(client, calc["id"], ws_.policy.id)
    wb = openpyxl.load_workbook(io.BytesIO(content))
    marks = wb["Marks"]
    assert [marks.cell(1, c).value for c in range(1, 6)] == ["SAP ID", "Roll no", "Name", "Set", "Q1(a)"]
    qmap = wb["QMap"]
    assert [qmap.cell(r, 1).value for r in range(2, 6)] == ["A", "A", "B", "B"]
    summary = _co_summary(wb["Attainment"])
    formulas = [c.value for row in wb["Workings"].iter_rows() for c in row if isinstance(c.value, str)]
    assert any("COUNTIFS(Marks!$D$4:$D$7,\"A\"" in f for f in formulas) and any("SUMIFS(" in f for f in formulas)
    compiler = _compiler(content, tmp_path, "report.xlsx")
    for code, cell in summary.items():
        assert _close(compiler.evaluate(f"Attainment!{cell}"), OWN_SET[code]), code
    sheet = wb["Attainment"]
    for c in range(3, 3 + len(LEAVES)):
        no = sheet.cell(3, c).value
        letter = openpyxl.utils.get_column_letter(c)
        assert _close(compiler.evaluate(f"Attainment!{letter}7"), q_pct[no]), no

    # Live: S4's set changed to A in the Marks sheet follows through
    s4 = next(r for r in range(2, marks.max_row + 1) if str(marks.cell(r, 1).value) == "60004")
    marks.cell(s4, 4).value = "A"
    buffer = io.BytesIO()
    wb.save(buffer)
    changed = _compiler(buffer.getvalue(), tmp_path, "changed.xlsx")
    for code, cell in summary.items():
        assert _close(changed.evaluate(f"Attainment!{cell}"), S4_IN_A[code]), code

    # Class workbook: Set in Details!C, the per-set table on Workings
    content = _class_report(client, ws_.cls.id)
    wb = openpyxl.load_workbook(io.BytesIO(content))
    details = wb["MT 1(Details & Grades)"]
    header = next(r for r in range(1, details.max_row + 1) if details.cell(r, 1).value == "SAP ID")
    assert details.cell(header, 3).value == "Set"
    summary = _co_summary(details)
    compiler = _compiler(content, tmp_path, "class.xlsx")
    for code, cell in summary.items():
        assert _close(compiler.evaluate(f"'{details.title}'!{cell}"), OWN_SET[code]), code
    labels = {details.cell(r, 2).value: r for r in range(1, details.max_row + 1)}
    q_cols = [c for c in range(3, details.max_column + 1) if details.cell(labels["Question No."], c).value in LEAVES]
    assert len(q_cols) == len(LEAVES)
    for c in q_cols:
        no = details.cell(labels["Question No."], c).value
        letter = openpyxl.utils.get_column_letter(c)
        assert _close(compiler.evaluate(f"'{details.title}'!{letter}{labels['% Attainment']}"), q_pct[no]), no


def test_verify_agrees_and_checks_every_student_has_a_set(client: TestClient, db_session: Session, calculated):
    ws_, upload_id, _ = calculated
    # A second card, as in test_m26 (pycel cannot take a one-row SUMPRODUCT range as an array)
    project = make_assessment(db_session, class_id=ws_.cls.id, name="Mini Project", type="Project", total_marks=20)
    db_session.commit()
    pid = str(project.id)
    _generate(client, pid, _upload(client, db_session, pid, [
        ["60001", "1", "S1", 8], ["60002", "2", "S2", None], ["60003", "3", "S3", "AB"], ["60004", "4", "S4", 15],
    ]))
    result = verify_class(db_session, ws_.cls.id)
    report = result.markdown()
    assert result.differences == 0 and exit_code(result) == 0, report
    items = [c.item for s in result.sections for c in s.checks]
    assert "Every student has a set" in items and "Q3(a) CO2 (own set) %" in items
    assert "60001" not in report and "S1" not in report.split("|")

    # A student without a set is a difference
    db_session.query(StudentMarkSet).filter(
        StudentMarkSet.marks_upload_id == upload_id, StudentMarkSet.student_id == _student(db_session, ws_, "60004"),
    ).delete()
    db_session.commit()
    assert verify_class(db_session, ws_.cls.id, build_workbooks=False).differences > 0


# ══════════════════════════════════════════════════════════════════════════════
# Marks review: the set is editable
# ══════════════════════════════════════════════════════════════════════════════

def test_changing_a_students_set_changes_their_co_contribution(client: TestClient, db_session: Session, calculated):
    ws_, upload_id, _ = calculated
    set_review(db_session, assessment_id=ws_.aid, marks=False)
    s4 = _student(db_session, ws_, "60004")
    url = f"{API}/assessments/{ws_.aid}/students/{s4}"
    assert client.patch(url, json={"set_label": "C"}).status_code == 422
    grid = client.patch(url, json={"set_label": "a"})
    assert grid.status_code == 200, grid.text
    assert next(s for s in grid.json()["students"] if s["id"] == str(s4))["set_label"] == "A"
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "marks.edit", AuditLog.entity_id == ws_.assessment.id)
    ).all()[-1]
    assert entry.after["fields"] == ["set"]
    assert "60004" not in str(entry.after) and "S4" not in str(entry.after) and "S4" not in entry.summary

    set_review(db_session, assessment_id=ws_.aid, marks=True)
    cos = _cos(_generate(client, ws_.aid, upload_id))
    assert all(_close(cos[co], S4_IN_A[co], 1e-6) for co in S4_IN_A), cos


def test_add_student_needs_a_set(client: TestClient, db_session: Session, calculated):
    ws_, _, _ = calculated
    set_review(db_session, assessment_id=ws_.aid, marks=False)
    url = f"{API}/assessments/{ws_.aid}/marks/students"
    assert client.post(url, json={"sap_id": "60009", "name": "New"}).status_code == 422
    added = client.post(url, json={"sap_id": "60009", "name": "New", "set_label": "B"})
    assert added.status_code == 201, added.text
    assert next(s for s in added.json()["students"] if s["identifier"] == "60009")["set_label"] == "B"
    # Removing the student removes their set
    sid = _student(db_session, ws_, "60009")
    assert client.delete(f"{url}/{sid}").status_code == 200
    assert db_session.scalar(select(func.count(StudentMarkSet.id)).where(StudentMarkSet.student_id == sid)) == 0


# ══════════════════════════════════════════════════════════════════════════════
# QP review: another set's CO tags
# ══════════════════════════════════════════════════════════════════════════════

def test_set_co_tags_are_editable_while_unverified(client: TestClient, db_session: Session, two_sets):
    url = f"{API}/assessments/{two_sets.aid}/question-sets"
    # Verified paper: locked
    assert client.put(f"{url}/B/co-tags", json={"question_no": "Q4", "co_codes": ["CO1"]}).status_code == 409
    set_review(db_session, assessment_id=two_sets.aid, qp=False)
    assert client.put(f"{url}/A/co-tags", json={"question_no": "Q4", "co_codes": ["CO1"]}).status_code == 422
    assert client.put(f"{url}/Z/co-tags", json={"question_no": "Q4", "co_codes": ["CO1"]}).status_code == 404
    assert client.put(f"{url}/B/co-tags", json={"question_no": "Q9", "co_codes": ["CO1"]}).status_code == 404
    assert client.put(f"{url}/B/co-tags", json={"question_no": "Q4", "co_codes": ["CO7"]}).status_code == 422

    before = client.get(url).json()["comparisons"][0]["notes"]
    assert "Set B tags Q4 CO2 (Set A: CO1). Each student is scored with their own set's COs." in before
    saved = client.put(f"{url}/B/co-tags", json={"question_no": "q4", "co_codes": ["co1"]})
    assert saved.status_code == 200, saved.text
    notes = saved.json()["comparisons"][0]["notes"]
    assert not any("Q4" in n for n in notes) and len(notes) == len(before) - 1
    stored = next(s for s in db_session.get(Assessment, two_sets.assessment.id).qp_sets if s["label"] == "B")
    assert next(q for q in stored["questions"] if q["question_no"] == "Q4")["co_codes"] == ["CO1"]
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "qp.edit", AuditLog.entity_id == two_sets.assessment.id)
    ).all()[-1]
    assert entry.before == {"set": "B", "question_no": "Q4", "co_codes": ["CO2"]}
    assert entry.after == {"set": "B", "question_no": "Q4", "co_codes": ["CO1"]}


# ══════════════════════════════════════════════════════════════════════════════
# Cascades
# ══════════════════════════════════════════════════════════════════════════════

def _set_rows(db: Session, assessment_id) -> int:
    return db.scalar(select(func.count(StudentMarkSet.id)).where(StudentMarkSet.assessment_id == assessment_id))


def test_deleting_the_marks_or_the_assessment_deletes_the_sets(client: TestClient, db_session: Session, two_sets):
    upload_id = _upload(client, db_session, two_sets.aid)
    assert _set_rows(db_session, two_sets.assessment.id) == 4
    set_review(db_session, assessment_id=two_sets.aid, marks=False)
    assert client.delete(f"{API}/marks-uploads/{upload_id}").status_code == 204
    db_session.expire_all()
    assert _set_rows(db_session, two_sets.assessment.id) == 0
    assert db_session.get(MarksUpload, upload_id) is None

    _upload(client, db_session, two_sets.aid)
    assert _set_rows(db_session, two_sets.assessment.id) == 4
    assert client.delete(f"{API}/assessments/{two_sets.aid}").status_code == 204
    db_session.expire_all()
    assert _set_rows(db_session, two_sets.assessment.id) == 0
