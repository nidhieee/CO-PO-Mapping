"""T3.4: correcting marks in the app before verification (DEC-83)."""

import json
import os
import sys
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import AuditLog, Student, StudentMark  # noqa: E402
from tests.conftest import fill_template, make_user, set_review  # noqa: E402
from tests.test_t32_marks_template import FULL, _download, _post, _row, ws  # noqa: E402,F401

API = "/api/v1"
LOCKED = "These marks are verified and locked. Only an admin can unlock them."


@pytest.fixture
def marks(client: TestClient, ws):
    """Two students saved from the template: Alice (60001) full marks, Bob (60002) blank on Q4."""
    rows = [_row("60001", "1", "Alice", *FULL), _row("60002", "2", "Bob", 1, 1, 1, 4, 2, 2, None)]
    saved = _post(client, ws.aid, fill_template(_download(client, ws.aid), rows), dry_run=False)
    assert saved.status_code == 201, saved.text
    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    q = {c["question_no"]: c["id"] for c in grid["questions"]}
    s = {st["identifier"]: st["id"] for st in grid["students"]}
    return ws, q, s


def _cells(client, aid, cells):
    return client.patch(f"{API}/assessments/{aid}/marks/cells", json=cells)


def _student(grid: dict, sap: str) -> dict:
    return next(s for s in grid["students"] if s["identifier"] == sap)


def _col(grid: dict, label: str) -> int:
    return [q["question_no"] for q in grid["questions"]].index(label)


# ══════════════════════════════════════════════════════════════════════════════
# 1. Cells
# ══════════════════════════════════════════════════════════════════════════════

def test_edit_number_ab_and_blank_and_final_recomputes(client: TestClient, marks):
    ws, q, s = marks
    response = _cells(client, ws.aid, [
        {"student_id": s["60002"], "question_id": q["Q4"], "value": 5},      # blank -> 5
        {"student_id": s["60002"], "question_id": q["Q1(a)"], "value": "ab"},  # 1 -> AB
        {"student_id": s["60001"], "question_id": q["Q2"], "value": None},   # 5 -> blank
        {"student_id": s["60001"], "question_id": q["Q3(a)"], "value": 0},   # 0 is a mark
    ])
    assert response.status_code == 200, response.text
    grid = response.json()
    bob, alice = _student(grid, "60002"), _student(grid, "60001")
    assert bob["marks"][_col(grid, "Q4")] == 5 and bob["marks"][_col(grid, "Q1(a)")] == "AB"
    assert alice["marks"][_col(grid, "Q2")] is None and alice["marks"][_col(grid, "Q3(a)")] == 0
    # Bob: 1 + 1 (Q1(b)) + best 2 of {Q2 4, Q3 4, Q4 5} = 2 + 9; Alice: 5 + best 2 of {0, 2.5, 0}
    assert bob["final"] == 11.0 and alice["final"] == 7.5
    rule = grid["final_rule"]
    assert [grid["questions"][i]["question_no"] for i in rule["compulsory"]] == ["Q1(a)", "Q1(b)(i)", "Q1(b)(ii)"]
    assert rule["groups"][0]["choose_count"] == 2 and len(rule["groups"][0]["members"]) == 3


@pytest.mark.parametrize("value,message", [
    (3, "SAP 60001 · Q1(a): 3 is more than 2."),
    (-1, "SAP 60001 · Q1(a): -1 is less than 0."),
    ("x", 'SAP 60001 · Q1(a): "x" is not a mark. Enter a number, AB or leave it blank.'),
])
def test_cell_values_are_checked_like_the_template(client: TestClient, marks, value, message):
    ws, q, s = marks
    response = _cells(client, ws.aid, [{"student_id": s["60001"], "question_id": q["Q1(a)"], "value": value}])
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["message"] == message
    assert error["details"]["errors"] == [{"student_id": s["60001"], "question_id": q["Q1(a)"], "message": message}]


def test_cells_are_all_or_nothing(client: TestClient, db_session: Session, marks):
    ws, q, s = marks
    response = _cells(client, ws.aid, [
        {"student_id": s["60002"], "question_id": q["Q4"], "value": 5},
        {"student_id": s["60002"], "question_id": q["Q2"], "value": 9},
        {"student_id": str(uuid.uuid4()), "question_id": q["Q2"], "value": 1},
        {"student_id": s["60002"], "question_id": q["Q4"], "value": 4},
    ])
    assert response.status_code == 422
    messages = [e["message"] for e in response.json()["error"]["details"]["errors"]]
    assert messages == [
        "SAP 60002 · Q2: 9 is more than 5.",
        "This student is not in these marks.",
        "SAP 60002 · Q4: listed twice.",
    ]
    assert response.json()["error"]["message"] == "3 marks could not be saved. Nothing was changed."
    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    assert _student(grid, "60002")["marks"][_col(grid, "Q4")] is None


def test_a_question_with_sub_parts_takes_no_mark(client: TestClient, db_session: Session, marks):
    ws, q, s = marks
    parent = next(qq.id for qq in ws.assessment.questions if qq.question_no == "Q1")
    response = _cells(client, ws.aid, [{"student_id": s["60001"], "question_id": str(parent), "value": 1}])
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "SAP 60001: this question takes no marks here."


# ══════════════════════════════════════════════════════════════════════════════
# 2. Students
# ══════════════════════════════════════════════════════════════════════════════

def test_correct_a_students_roll_no_and_name(client: TestClient, db_session: Session, marks):
    ws, q, s = marks
    response = client.patch(f"{API}/assessments/{ws.aid}/students/{s['60001']}", json={"roll_no": "11", "name": "Alice K"})
    assert response.status_code == 200, response.text
    alice = _student(response.json(), "60001")
    assert (alice["roll_no"], alice["name"]) == ("11", "Alice K")
    missing = client.patch(f"{API}/assessments/{ws.aid}/students/{uuid.uuid4()}", json={"name": "X"})
    assert missing.status_code == 404


def test_add_and_remove_a_student(client: TestClient, db_session: Session, marks):
    ws, q, s = marks
    url = f"{API}/assessments/{ws.aid}/marks/students"
    added = client.post(url, json={"sap_id": "60003", "roll_no": "3", "name": "Chen"})
    assert added.status_code == 201, added.text
    chen = _student(added.json(), "60003")
    assert chen["name"] == "Chen" and chen["marks"] == [None] * 7 and chen["final"] == 0.0

    assert client.post(url, json={"sap_id": "60003", "name": "Again"}).status_code == 409
    bad = client.post(url, json={"sap_id": "60-04", "name": "Dee"})
    assert bad.status_code == 422 and bad.json()["error"]["message"] == "The SAP ID can only contain digits."

    # A student of the class who is not in these marks is reused, not duplicated
    other = Student(class_id=ws.cls.id, student_identifier="60009", sap_id="60009", name="From MT 2")
    db_session.add(other)
    db_session.commit()
    reused = client.post(url, json={"sap_id": "60009", "roll_no": "9", "name": ""})
    assert reused.status_code == 201
    assert db_session.scalars(select(Student).where(Student.class_id == ws.cls.id, Student.sap_id == "60009")).all() == [other]
    assert _student(reused.json(), "60009")["name"] == "From MT 2"

    removed = client.delete(f"{url}/{s['60002']}")
    assert removed.status_code == 200, removed.text
    assert "60002" not in [st["identifier"] for st in removed.json()["students"]]
    db_session.expire_all()
    assert db_session.get(Student, uuid.UUID(s["60002"])) is not None  # stays in the class
    assert db_session.scalars(select(StudentMark).where(StudentMark.student_id == uuid.UUID(s["60002"]))).all() == []
    assert client.delete(f"{url}/{s['60002']}").status_code == 404


# ══════════════════════════════════════════════════════════════════════════════
# 3. Locked, no marks, others
# ══════════════════════════════════════════════════════════════════════════════

def _every_edit(client: TestClient, aid, q, s) -> list:
    return [
        _cells(client, aid, [{"student_id": s["60001"], "question_id": q["Q4"], "value": 1}]),
        client.patch(f"{API}/assessments/{aid}/students/{s['60001']}", json={"name": "N"}),
        client.post(f"{API}/assessments/{aid}/marks/students", json={"sap_id": "60005", "name": "N"}),
        client.delete(f"{API}/assessments/{aid}/marks/students/{s['60001']}"),
    ]


def test_verified_marks_are_locked(client: TestClient, db_session: Session, marks):
    ws, q, s = marks
    set_review(db_session, assessment_id=ws.aid, marks=True)
    for response in _every_edit(client, ws.aid, q, s):
        assert response.status_code == 409, response.text
        assert response.json()["error"]["message"] == LOCKED


def test_other_faculty_get_404(client_for, db_session: Session, marks):
    ws, q, s = marks
    stranger = client_for(make_user(db_session, full_name="Other Teacher"))
    for response in _every_edit(stranger, ws.aid, q, s):
        assert response.status_code == 404, response.text


def test_admin_can_correct(client_for, db_session: Session, marks):
    ws, q, s = marks
    admin = client_for(make_user(db_session, role="ADMIN"))
    assert _cells(admin, ws.aid, [{"student_id": s["60002"], "question_id": q["Q4"], "value": 2}]).status_code == 200


def test_nothing_to_correct_before_an_upload(client: TestClient, ws):
    response = _cells(client, ws.aid, [])
    assert response.status_code == 409 and response.json()["error"]["message"] == "Upload the marks first."


# ══════════════════════════════════════════════════════════════════════════════
# 4. Audit: counts and ids only
# ══════════════════════════════════════════════════════════════════════════════

def test_audit_has_no_values_names_or_sap_ids(client: TestClient, db_session: Session, marks):
    ws, q, s = marks
    _cells(client, ws.aid, [
        {"student_id": s["60002"], "question_id": q["Q4"], "value": 4.25},
        {"student_id": s["60002"], "question_id": q["Q2"], "value": "AB"},
    ])
    _cells(client, ws.aid, [{"student_id": s["60002"], "question_id": q["Q4"], "value": 4.25}])  # no change: no entry
    client.patch(f"{API}/assessments/{ws.aid}/students/{s['60002']}", json={"name": "Bobby Secret"})
    client.post(f"{API}/assessments/{ws.aid}/marks/students", json={"sap_id": "60077", "roll_no": "R77", "name": "Zed Secret"})
    client.delete(f"{API}/assessments/{ws.aid}/marks/students/{s['60001']}")

    db_session.expire_all()
    entries = list(db_session.scalars(
        select(AuditLog).where(AuditLog.entity_id == ws.assessment.id, AuditLog.action.like("marks.%"))
        .order_by(AuditLog.occurred_at)
    ))
    actions = [e.action for e in entries]
    assert actions.count("marks.edit") == 2
    assert "marks.student_add" in actions and "marks.student_remove" in actions
    edit = next(e for e in entries if e.action == "marks.edit" and e.after.get("cells"))
    assert (edit.after["cells"], edit.after["students"]) == (2, 1)
    assert edit.summary == "Corrected 2 marks of 1 student in MT 1"
    text = json.dumps([[e.summary, e.before, e.after] for e in entries if e.action != "marks.upload"])
    for private in ("4.25", "Bobby", "Zed", "Secret", "60077", "60001", "60002", "R77", "Alice"):
        assert private not in text
