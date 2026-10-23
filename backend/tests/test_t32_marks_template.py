"""T3.2 / T3.3: marks template download and strict template upload
(DEC-79–DEC-82), plus the database connect timeout answering 503."""

import io
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc, select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import (  # noqa: E402
    AuditLog, CourseOutcome, CoursePolicy, MarksUpload, Question, QuestionCOMapping, QuestionGroup,
    Student, StudentMark,
)
from modules.marks import marks_template as tpl  # noqa: E402
from tests.conftest import (  # noqa: E402
    TEST_TEMPLATE_SIGNING_KEY, fill_template, make_assessment, make_class, make_course, template_file,
)

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NOT_TEMPLATE = "Use the template downloaded from AttainX for this assessment and upload the same file after filling it in."
STALE = "Use the template downloaded from AttainX for this assessment and upload the same file after filling it in."
VERIFIED_AT = datetime(2026, 10, 16, 9, 30, tzinfo=timezone.utc)

# Leaves in paper order -> columns D..J, Final in K. Q2–Q4: any 2.
LEAVES = ["Q1(a)", "Q1(b)(i)", "Q1(b)(ii)", "Q2", "Q3(a)", "Q3(b)", "Q4"]
MAXES = [2, 1.5, 1.5, 5, 2.5, 2.5, 5]
COS = ["CO1", "CO2", "CO1", "CO2", "CO1", "CO2", "CO1"]


def _add(db: Session, row):
    db.add(row)
    db.flush()
    return row


def _paper(db: Session, assessment, cos: dict) -> None:
    """Q1 -> Q1(a), Q1(b) -> Q1(b)(i), Q1(b)(ii); Q2; Q3 -> Q3(a), Q3(b); Q4.
    Optional group: any 2 of Q2, Q3, Q4. QP verified."""
    order = iter(range(100))

    def q(no, marks, parent=None, co=None, group=None):
        question = _add(db, Question(
            assessment_id=assessment.id, class_id=assessment.class_id, question_no=no,
            max_marks=Decimal(str(marks)), display_order=next(order),
            parent_question_id=parent.id if parent else None, group_id=group.id if group else None,
        ))
        if co:
            _add(db, QuestionCOMapping(question_id=question.id, co_id=cos[co].id, class_id=assessment.class_id))
        return question

    group = _add(db, QuestionGroup(assessment_id=assessment.id, label="Q2-Q4", choose_count=2))
    q1 = q("Q1", 5)
    q("Q1(a)", 2, q1, "CO1")
    q1b = q("Q1(b)", 3, q1)
    q("Q1(b)(i)", 1.5, q1b, "CO2")
    q("Q1(b)(ii)", 1.5, q1b, "CO1")
    q("Q2", 5, None, "CO2", group)
    q3 = q("Q3", 5, None, None, group)
    q("Q3(a)", 2.5, q3, "CO1")
    q("Q3(b)", 2.5, q3, "CO2")
    q("Q4", 5, None, "CO1", group)
    assessment.qp_review_status = "APPROVED"
    assessment.qp_reviewed_at = VERIFIED_AT
    db.flush()


@pytest.fixture
def ws(db_session: Session):
    course = make_course(db_session, code="CS301", name="Discrete Mathematics")
    cls = make_class(db_session, course_id=course.id, class_name="B.Tech CE", abbreviation="CE-A", division="A")
    policy = _add(db_session, CoursePolicy(
        class_id=cls.id, academic_year=cls.academic_year, course_name=course.name, status="VALID",
        review_status="APPROVED", reviewed_at=VERIFIED_AT,
    ))
    cos = {
        code: _add(db_session, CourseOutcome(course_policy_id=policy.id, class_id=cls.id, code=code, description=code))
        for code in ("CO1", "CO2")
    }
    assessment = make_assessment(db_session, class_id=cls.id, name="MT 1", type="Mid-Term", total_marks=15)
    _paper(db_session, assessment, cos)
    db_session.commit()
    return SimpleNamespace(course=course, cls=cls, policy=policy, cos=cos, assessment=assessment, aid=str(assessment.id))


def _download(client: TestClient, aid) -> bytes:
    response = client.get(f"{API}/assessments/{aid}/marks-template.xlsx")
    assert response.status_code == 200, response.text
    return response.content


def _post(client: TestClient, aid, content: bytes, *, dry_run: bool, replace: bool = False):
    return client.post(
        f"{API}/assessments/{aid}/marks-uploads",
        params={"dry_run": str(dry_run).lower(), "replace": str(replace).lower()},
        files={"file": ("marks.xlsx", content, XLSX)},
    )


def _row(sap, roll, name, *marks):
    return [sap, roll, name, *marks]


FULL = [2, 1.5, 1.5, 5, 2.5, 2.5, None]  # Q2 and Q3 attempted: 5 + 5 + 5 = 15


# ══════════════════════════════════════════════════════════════════════════════
# 1. Template layout
# ══════════════════════════════════════════════════════════════════════════════

def test_template_layout(client: TestClient, ws):
    response = client.get(f"{API}/assessments/{ws.aid}/marks-template.xlsx")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(XLSX)
    assert 'filename="AttainX_CS301_CE-A_MT-1.xlsx"' in response.headers["content-disposition"]

    wb = openpyxl.load_workbook(io.BytesIO(response.content))
    ws_ = wb["Marks"]
    # Header block
    assert [ws_.cell(r, 1).value for r in range(1, 6)] == ["Exam", "Course", "Class", "Total marks", "Optional questions"]
    assert ws_["B1"].value == "MT 1"
    assert ws_["B2"].value == "Discrete Mathematics (CS301)"
    assert ws_["B3"].value == "B.Tech CE · Div A · Sem 5 · 2026-27"
    assert ws_["B4"].value == 15
    assert ws_["B5"].value == "Q2–Q4: any 2"
    # Table header: leaves in paper order, then Final; Max marks and CO rows
    assert [c.value for c in ws_[7]] == ["SAP ID", "Roll no", "Name", *LEAVES, "Final"]
    assert [ws_.cell(8, c).value for c in range(1, 12)] == ["Max marks", None, None, *MAXES, 15]
    assert [ws_.cell(9, c).value for c in range(4, 11)] == COS
    assert ws_["A9"].value == "CO"
    assert "Optional: Q2–Q4, any 2" in ws_["G7"].comment.text
    assert ws_["D7"].comment is None
    # 200 blank rows: editable cells unlocked, Final a locked formula; header locked
    assert ws_.protection.sheet is True
    assert ws_["A10"].value is None and ws_["A10"].protection.locked is False
    assert ws_["D209"].protection.locked is False and ws_["C209"].protection.locked is False
    assert ws_["D7"].protection.locked is True and ws_["B1"].protection.locked is True
    assert ws_["K10"].protection.locked is True
    assert ws_["K10"].value.startswith("=IF(COUNTA(D10:J10)=0")
    assert "SUM(D10,E10,F10)" in ws_["K10"].value and "LARGE(CHOOSE({1,2,3},SUM(G10),SUM(H10,I10),SUM(J10)),2)" in ws_["K10"].value
    assert ws_["K209"].value.startswith("=") and ws_["K210"].value is None
    # Validation: SAP ID digits, every marks column 0..max or AB
    rules = {str(dv.sqref): dv for dv in ws_.data_validations.dataValidation}
    assert "A10:A209" in rules
    assert rules["E10:E209"].formula1 == 'OR(AND(ISNUMBER(E10),E10>=0,E10<=1.5),UPPER(TRIM(E10))="AB")'
    assert len(rules) == 1 + len(LEAVES)

    # Signed, very hidden _meta
    meta = wb["_meta"]
    assert meta.sheet_state == "veryHidden"
    read = tpl.read_template(response.content)
    assert read.meta["assessment_id"] == ws.aid
    assert read.meta["version"] == tpl.TEMPLATE_VERSION
    assert read.meta["verified_at"] == VERIFIED_AT.isoformat()
    ids = read.meta["question_ids"].split(",")
    questions = {str(q.id): q.question_no for q in ws.assessment.questions}
    assert [questions[i] for i in ids] == LEAVES
    assert tpl.signature_ok(read, TEST_TEMPLATE_SIGNING_KEY)
    assert not tpl.signature_ok(read, "another key")


def test_template_needs_a_verified_question_paper(client: TestClient, db_session: Session, ws):
    ws.assessment.qp_review_status = "DRAFT"
    db_session.commit()
    response = client.get(f"{API}/assessments/{ws.aid}/marks-template.xlsx")
    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Verify the question paper first."


def test_template_is_owner_or_admin_only(client_for, db_session: Session, ws):
    from tests.conftest import make_user

    other = make_user(db_session)
    assert client_for(other).get(f"{API}/assessments/{ws.aid}/marks-template.xlsx").status_code == 404


def test_marks_only_template_has_one_marks_column(client: TestClient, db_session: Session, ws):
    project = make_assessment(db_session, class_id=ws.cls.id, name="Mini Project", type="Project", total_marks=25)
    db_session.commit()
    content = _download(client, project.id)
    sheet = openpyxl.load_workbook(io.BytesIO(content))["Marks"]
    assert [c.value for c in sheet[7]] == ["SAP ID", "Roll no", "Name", "Marks", "Final"]
    assert sheet["D8"].value == 25 and sheet["E8"].value == 25
    assert tpl.read_template(content).meta["question_ids"] == "marks"
    assert tpl.read_template(content).meta["verified_at"] == VERIFIED_AT.isoformat()

    saved = _post(client, project.id, fill_template(content, [_row("70001", "1", "Asha", 21.5), _row("70002", "2", "Ben", "AB")]), dry_run=False)
    assert saved.status_code == 201, saved.text
    grid = client.get(f"{API}/assessments/{project.id}/marks").json()
    assert [q["question_no"] for q in grid["questions"]] == ["Marks"]
    assert {s["identifier"]: (s["marks"], s["final"]) for s in grid["students"]} == {
        "70001": ([21.5], 21.5), "70002": (["AB"], 0.0),
    }


def test_marks_only_needs_the_course_policy_and_max_marks(client: TestClient, db_session: Session, ws):
    project = make_assessment(db_session, class_id=ws.cls.id, name="Lab", type="Lab Exam", total_marks=0)
    db_session.commit()
    refused = client.get(f"{API}/assessments/{project.id}/marks-template.xlsx")
    assert refused.status_code == 409 and "max marks" in refused.json()["error"]["message"]
    ws.policy.review_status = "DRAFT"
    db_session.commit()
    refused = client.get(f"{API}/assessments/{project.id}/marks-template.xlsx")
    assert refused.json()["error"]["message"] == "Verify the course policy first."


# ══════════════════════════════════════════════════════════════════════════════
# 2. Only this assessment's current template is accepted
# ══════════════════════════════════════════════════════════════════════════════

def _plain_xlsx(rows) -> bytes:
    workbook = openpyxl.Workbook()
    for row in rows:
        workbook.active.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


@pytest.mark.parametrize("dry_run", [True, False])
def test_a_non_template_file_is_rejected(client: TestClient, ws, dry_run):
    response = _post(client, ws.aid, _plain_xlsx([["SAP ID", "Name", "Q1"], ["600", "A", 3]]), dry_run=dry_run)
    assert response.status_code == 422
    assert response.json()["error"]["message"] == NOT_TEMPLATE
    assert response.json()["error"]["details"]["code"] == "NOT_TEMPLATE"


def test_a_bad_signature_is_rejected(client: TestClient, ws):
    wb = openpyxl.load_workbook(io.BytesIO(_download(client, ws.aid)))
    wb["_meta"]["B4"] = wb["_meta"]["B4"].value.split(",")[0]  # drop columns from the signed list
    out = io.BytesIO()
    wb.save(out)
    response = _post(client, ws.aid, out.getvalue(), dry_run=True)
    assert response.status_code == 422
    assert response.json()["error"]["details"]["code"] == "BAD_SIGNATURE"
    assert "Use the template downloaded from AttainX" in response.json()["error"]["message"]


def test_another_assessments_template_is_rejected(client: TestClient, db_session: Session, ws):
    other = make_assessment(db_session, class_id=ws.cls.id, name="MT 2", type="Mid-Term", total_marks=15)
    _paper(db_session, other, ws.cos)
    db_session.commit()
    response = _post(client, ws.aid, fill_template(_download(client, other.id), [_row("1", "1", "A", *FULL)]), dry_run=True)
    assert response.status_code == 422
    assert response.json()["error"]["details"]["code"] == "OTHER_ASSESSMENT"


def test_a_template_made_before_the_paper_was_last_verified_is_rejected(client: TestClient, db_session: Session, ws):
    content = fill_template(_download(client, ws.aid), [_row("1", "1", "A", *FULL)])
    ws.assessment.qp_reviewed_at = VERIFIED_AT + timedelta(hours=2)  # unlocked, edited, verified again
    db_session.commit()
    response = _post(client, ws.aid, content, dry_run=True)
    assert response.status_code == 422
    assert response.json()["error"]["message"] == STALE


def test_missing_signing_key_is_a_clear_503(client: TestClient, monkeypatch, ws):
    monkeypatch.setenv("TEMPLATE_SIGNING_KEY", "")
    response = client.get(f"{API}/assessments/{ws.aid}/marks-template.xlsx")
    assert response.status_code == 503
    assert "TEMPLATE_SIGNING_KEY" in response.json()["error"]["message"]


# ══════════════════════════════════════════════════════════════════════════════
# 3. Row checks: every problem with its cell
# ══════════════════════════════════════════════════════════════════════════════

def test_every_problem_is_reported_with_its_cell(client: TestClient, db_session: Session, ws):
    rows = [
        _row("60001", "1", "Alice", *FULL),                              # 10 fine
        _row(None, "2", "Bob", 1),                                       # 11 marks, no SAP ID
        _row("60A03", "3", "Chen", 1),                                   # 12 not digits
        _row("60001", "4", "Dup", 1),                                    # 13 duplicate of row 10
        _row("60005", "5", None, 1),                                     # 14 name blank (warning)
        _row("60006", "6", "Eve", 3),                                    # 15 more than max 2
        _row("60007", "7", "Finn", -1),                                  # 16 less than 0
        _row("60008", "8", "Gita", "x"),                                 # 17 not a mark
        _row("60009", "9", "Hari", 2, 1.5, 1.5, 5, 2.5, 2.5, 4),          # 18 3 of Q2–Q4 (warning)
        _row(None, None, "Only a name"),                                 # 19 ignored
    ]
    response = _post(client, ws.aid, fill_template(_download(client, ws.aid), rows), dry_run=True)
    assert response.status_code == 200, response.text
    assert response.json()["marks_upload"] is None
    preview = response.json()["validation"]
    assert [e["message"] for e in preview["errors"]] == [
        "A11: the SAP ID is missing.",
        'A12: SAP ID "60A03" can only contain digits.',
        "A13: SAP ID 60001 is also on row 10.",
        "D15: 3 is more than the max 2.",
        "D16: -1 is less than 0.",
        'D17: "x" is not a mark. Enter a number, AB (absent) or leave it blank.',
    ]
    assert [w["message"] for w in preview["warnings"]] == [
        "C14: the name is blank.",
        "Row 18: attempted 3 of Q2–Q4 (any 2); the best 2 count.",
    ]
    assert preview["errors"][3]["cell"] == "D15"
    assert preview["can_save"] is False
    assert preview["ignored_rows"] == 1

    # Errors block the commit: 422 with the list, nothing saved
    saved = _post(client, ws.aid, fill_template(_download(client, ws.aid), rows), dry_run=False)
    assert saved.status_code == 422
    assert len(saved.json()["error"]["details"]["errors"]) == 6
    assert db_session.scalar(select(MarksUpload).where(MarksUpload.assessment_id == ws.assessment.id)) is None


def test_a_moved_header_is_an_error(client: TestClient, ws):
    wb = openpyxl.load_workbook(io.BytesIO(_download(client, ws.aid)))
    wb["Marks"]["D7"] = "Q9"
    out = io.BytesIO()
    wb.save(out)
    preview = _post(client, ws.aid, out.getvalue(), dry_run=True).json()["validation"]
    assert preview["errors"][0]["message"].startswith('D7: this column should be "Q1(a)"')


# ══════════════════════════════════════════════════════════════════════════════
# 4. Dry run vs commit; blank / 0 / AB; Final; students by SAP ID
# ══════════════════════════════════════════════════════════════════════════════

def test_dry_run_then_commit_with_blank_zero_and_ab(client: TestClient, db_session: Session, ws):
    rows = [
        _row("60001", "1", "Alice", *FULL),
        _row(60002, 2, "Bob", *(["AB"] * 7)),
        _row("60003", "3", "Chen", 0, None, None, None, None, None, " ab "),
        _row("60004", "4", "Dev", 2, 1.5, 1.5, 4, 2.5, 2.5, 5),  # 3 of the group: best 2 (5 + 5)
    ]
    content = fill_template(_download(client, ws.aid), rows)
    # The file's own Final is ignored
    wb = openpyxl.load_workbook(io.BytesIO(content))
    wb["Marks"]["K10"] = 999
    out = io.BytesIO()
    wb.save(out)
    content = out.getvalue()

    dry = _post(client, ws.aid, content, dry_run=True)
    assert dry.status_code == 200, dry.text
    preview = dry.json()["validation"]
    assert preview["errors"] == [] and preview["can_save"] is True
    assert (preview["students_found"], preview["new_students"], preview["existing_students"]) == (4, 4, 0)
    # Attempted by the engine's rule (M2.4b): Chen's 0 on Q1(a) makes all of Q1 attempted; Bob (all AB) is absent
    assert [(q["label"], q["attempted"], q["absent"]) for q in preview["questions"]] == [
        ("Q1(a)", 3, 1), ("Q1(b)(i)", 3, 1), ("Q1(b)(ii)", 3, 1), ("Q2", 2, 1),
        ("Q3(a)", 2, 1), ("Q3(b)", 2, 1), ("Q4", 1, 2),
    ]
    assert db_session.scalar(select(MarksUpload).where(MarksUpload.assessment_id == ws.assessment.id)) is None
    assert db_session.scalars(select(Student).where(Student.class_id == ws.cls.id)).all() == []

    saved = _post(client, ws.aid, content, dry_run=False)
    assert saved.status_code == 201, saved.text
    upload = saved.json()["marks_upload"]
    assert upload["template_version"] == "1" and upload["file_hash"]
    assert saved.json()["validation"]["marks_saved"] == 28
    db_session.expire_all()
    assert db_session.get(type(ws.assessment), ws.assessment.id).marks_review_status == "DRAFT"

    def cells(sap):
        student = db_session.scalar(select(Student).where(Student.class_id == ws.cls.id, Student.sap_id == sap))
        rows_ = db_session.execute(
            select(Question.question_no, StudentMark.marks, StudentMark.absent)
            .join(Question, Question.id == StudentMark.question_id)
            .where(StudentMark.student_id == student.id)
        ).all()
        return {r.question_no: (None if r.marks is None else float(r.marks), r.absent) for r in rows_}

    assert cells("60002")["Q2"] == (None, True)                 # AB = absent
    assert cells("60003")["Q1(a)"] == (0.0, False)              # 0 = attempted, scored 0
    assert cells("60003")["Q2"] == (None, False)                # blank = not attempted
    assert cells("60003")["Q4"] == (None, True)
    student = db_session.scalar(select(Student).where(Student.sap_id == "60002"))
    assert (student.student_identifier, student.roll_no, student.name) == ("60002", "2", "Bob")

    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    finals = {s["identifier"]: s["final"] for s in grid["students"]}
    assert finals == {"60001": 15.0, "60002": 0.0, "60003": 0.0, "60004": 15.0}
    assert [s["marks"][3] for s in grid["students"] if s["identifier"] == "60002"] == ["AB"]

    entry = db_session.scalar(select(AuditLog).where(AuditLog.action == "marks.upload", AuditLog.entity_id == ws.assessment.id))
    assert entry.after["students"] == 4 and entry.after["marks"] == 28
    assert "Alice" not in str(entry.after) and "60001" not in str(entry.after)


def test_second_commit_needs_replace(client: TestClient, ws):
    content = fill_template(_download(client, ws.aid), [_row("60001", "1", "Alice", *FULL)])
    assert _post(client, ws.aid, content, dry_run=False).status_code == 201
    again = _post(client, ws.aid, content, dry_run=False)
    assert again.status_code == 409
    preview = _post(client, ws.aid, content, dry_run=True).json()["validation"]
    assert preview["replaces_existing"] is True and preview["existing_students"] == 1
    assert _post(client, ws.aid, content, dry_run=False, replace=True).status_code == 201


def test_students_are_keyed_by_sap_id_across_assessments(client: TestClient, db_session: Session, ws):
    other = make_assessment(db_session, class_id=ws.cls.id, name="MT 2", type="Mid-Term", total_marks=15)
    _paper(db_session, other, ws.cos)
    # An older student whose identifier is their SAP ID but who has no sap_id yet
    _add(db_session, Student(class_id=ws.cls.id, student_identifier="60003", name="Old Name"))
    db_session.commit()

    first = [_row("60001", "1", "Alice", *FULL), _row("60002", "2", "Bob", *FULL)]
    assert _post(client, ws.aid, fill_template(_download(client, ws.aid), first), dry_run=False).status_code == 201

    second = [_row("60001", "1", "Alice", *FULL), _row("60002", "12", "Bob K", *FULL), _row("60003", "3", "Chen", *FULL),
              _row("60004", "4", "Dev", *FULL)]
    preview = _post(client, other.id, fill_template(_download(client, other.id), second), dry_run=True).json()["validation"]
    assert (preview["new_students"], preview["existing_students"]) == (1, 3)
    saved = _post(client, other.id, fill_template(_download(client, other.id), second), dry_run=False)
    assert saved.status_code == 201, saved.text
    assert saved.json()["validation"]["updated_students"] == 2

    db_session.expire_all()
    students = {s.student_identifier: s for s in db_session.scalars(select(Student).where(Student.class_id == ws.cls.id))}
    assert sorted(students) == ["60001", "60002", "60003", "60004"]
    assert (students["60002"].roll_no, students["60002"].name) == ("12", "Bob K")
    assert (students["60003"].sap_id, students["60003"].name) == ("60003", "Chen")


def test_an_empty_template_cannot_be_saved(client: TestClient, ws):
    preview = _post(client, ws.aid, _download(client, ws.aid), dry_run=True).json()["validation"]
    assert preview["students_found"] == 0 and preview["can_save"] is False
    assert preview["errors"][0]["message"].startswith("The template has no students")


def test_final_score_rule():
    group = tpl.TemplateGroup(label="Q2–Q4", choose_count=2, members=[[3], [4, 5], [6]])
    assert tpl.final_score([2, 1.5, 1.5, 5, 2.5, 2.5, 5], [0, 1, 2], [group]) == 15.0
    assert tpl.final_score([None, None, None, 1, 2, None, 3], [0, 1, 2], [group]) == 5.0


# ══════════════════════════════════════════════════════════════════════════════
# 5. Database unreachable -> 503, not a hang
# ══════════════════════════════════════════════════════════════════════════════

def test_database_unreachable_answers_503():
    from database import engine, get_db
    from main import app
    from tests.conftest import DEFAULT_USER_ID, make_token

    assert engine.pool._pre_ping is True
    assert engine.pool.timeout() == 10

    def unreachable():
        raise sa_exc.OperationalError("connect", {}, Exception("connection timeout expired"))
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = unreachable
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            response = test_client.get(
                f"{API}/me", headers={"Authorization": f"Bearer {make_token(DEFAULT_USER_ID)}"},
            )
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert response.status_code == 503
    assert response.json()["error"]["message"] == "Database unavailable, please try again"


def test_connect_timeout_is_passed_to_the_driver():
    import database

    assert database.ENGINE_OPTIONS == {
        "connect_args": {"connect_timeout": 5}, "pool_pre_ping": True, "pool_timeout": 10,
    }
