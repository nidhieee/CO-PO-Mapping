"""T1.5: the append-only audit log.

Every write goes through the real API (and, for extraction, the worker's
loop function on the fake LLM), then the `audit_log` rows are checked.
"""

import io
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, AuditLog, Class, Course, User
from services import audit, report_service
from tests.conftest import finish_cp_upload, finish_job, make_class, make_course, make_user, set_review

EXTRACTED_CP = {"raw_text": "Synthetic course policy text", "pages": [], "tables": []}
EXTRACTED_QP = {"raw_text": "Synthetic QP"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ─── helpers ────────────────────────────────────────────────────────────────

def _entries(db: Session, action: str = None, **where) -> list[AuditLog]:
    db.expire_all()
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    for column, value in where.items():
        query = query.filter(getattr(AuditLog, column) == value)
    return query.order_by(AuditLog.occurred_at, AuditLog.id).all()


def _only(db: Session, action: str, **where) -> AuditLog:
    """The one entry with this action — fails if there are none or several."""
    found = _entries(db, action, **where)
    assert len(found) == 1, f"{action}: expected exactly 1 entry, found {len(found)}"
    return found[0]


def _pdf(name: str) -> dict:
    return {"file": (name, io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}


def _upload_cp(client: TestClient, class_id) -> dict:
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP):
        response = client.post(f"/api/v1/classes/{class_id}/course-policy", files=_pdf("policy.pdf"))
        return finish_cp_upload(client, response)


def _upload_qp(client: TestClient, assessment_id, policy_id, *, replace: bool = False) -> dict:
    with patch("modules.qp.qp_service.extract_pdf_text", return_value=EXTRACTED_QP):
        response = client.post(
            f"/api/v1/assessments/{assessment_id}/questions", files=_pdf("paper.pdf"),
            params={"course_policy_id": policy_id, "replace": str(replace).lower()},
        )
        job = finish_job(client, response)
    assert job["status"] == "succeeded", job
    return job


def _marks_xlsx(rows: list[list]) -> dict:
    workbook = openpyxl.Workbook()
    for row in rows:
        workbook.active.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return {"file": ("marks.xlsx", io.BytesIO(buffer.getvalue()), XLSX)}


MARKS_ROWS = [
    ["Roll No", "Student Name", "Q1", "Q2"],
    ["STU-001", "Alice Secret", 4.5, 3.0],
    ["STU-002", "Bob Secret", 2.0, 5.0],
]


@pytest.fixture
def workspace(client: TestClient, db_session: Session):
    """A class set up through the API: course policy uploaded, question
    paper extracted on its first assessment."""
    cls = make_class(db_session, class_name="T15 Audit Class", abbreviation="AUD", setup_status="draft")
    db_session.commit()
    policy_id = _upload_cp(client, cls.id)["course_policy_id"]
    assessment = (
        db_session.query(Assessment).filter(Assessment.class_id == cls.id)
        .order_by(Assessment.name).first()
    )
    # T2.4 gate: extracted against a verified CP; back to draft for the CP audit tests
    set_review(db_session, class_id=cls.id, cp=True)
    _upload_qp(client, assessment.id, policy_id)
    set_review(db_session, class_id=cls.id, cp=False)
    return SimpleNamespace(cls=cls, policy_id=policy_id, assessment=assessment)


# ══════════════════════════════════════════════════════════════════════════════
# 1. Course, class, assessment: create / update / delete
# ══════════════════════════════════════════════════════════════════════════════

def test_course_create_update_delete_each_write_one_entry(
    client: TestClient, db_session: Session, default_user: User
):
    code = f"AUD{uuid.uuid4().hex[:5].upper()}"
    created = client.post("/api/v1/courses", json={"code": code, "name": "Audit Maths", "abbreviation": "AM"})
    assert created.status_code == 201, created.text
    course_id = uuid.UUID(created.json()["id"])

    entry = _only(db_session, "course.create", course_id=course_id)
    assert (entry.actor_id, entry.actor_email) == (default_user.id, default_user.email)
    assert (entry.entity_type, entry.entity_id, entry.class_id) == ("course", course_id, None)
    assert entry.summary == "Created course AM (Audit Maths)"
    assert entry.before is None
    assert entry.after == {"code": code, "name": "Audit Maths", "abbreviation": "AM"}
    # The entry carries the id of the request that made the change
    assert str(entry.request_id) == created.headers["X-Request-ID"]

    renamed = client.patch(
        f"/api/v1/courses/{course_id}", json={"name": "Audit Mathematics", "abbreviation": "AM"}
    )
    assert renamed.status_code == 200, renamed.text
    entry = _only(db_session, "course.update", course_id=course_id)
    # Only the field that changed
    assert entry.before == {"name": "Audit Maths"}
    assert entry.after == {"name": "Audit Mathematics"}
    assert entry.summary == "Updated course AM: name"
    assert str(entry.request_id) == renamed.headers["X-Request-ID"] != created.headers["X-Request-ID"]

    # Saving the same values again changes nothing, so it is not history
    assert client.patch(f"/api/v1/courses/{course_id}", json={"name": "Audit Mathematics"}).status_code == 200
    assert len(_entries(db_session, "course.update", course_id=course_id)) == 1

    assert client.delete(f"/api/v1/courses/{course_id}").status_code == 204
    entry = _only(db_session, "course.delete", course_id=course_id)
    assert entry.summary == "Deleted course AM"
    assert entry.before["name"] == "Audit Mathematics"
    assert entry.actor_id == default_user.id


def test_class_create_update_delete_each_write_one_entry(
    client: TestClient, db_session: Session, default_user: User
):
    course = make_course(db_session, abbreviation="CLS")
    db_session.commit()
    created = client.post(f"/api/v1/courses/{course.id}/classes", json={
        "academic_year": "2026-27", "class_name": "Audit Division A", "abbreviation": "A-S3",
        "semester": "3", "setup_status": "draft",
    })
    assert created.status_code == 201, created.text
    class_id = uuid.UUID(created.json()["id"])

    entry = _only(db_session, "class.create", class_id=class_id)
    assert (entry.entity_type, entry.entity_id, entry.course_id) == ("class", class_id, course.id)
    assert entry.summary == "Created class A-S3 (Audit Division A) as a draft"
    assert entry.actor_id == default_user.id

    assert client.patch(f"/api/v1/classes/{class_id}", json={"strength": 62, "semester": "3"}).status_code == 200
    entry = _only(db_session, "class.update", class_id=class_id)
    assert (entry.before, entry.after) == ({"strength": None}, {"strength": 62})
    assert entry.summary == "Updated class A-S3: strength"

    client.post(f"/api/v1/classes/{class_id}/assessments", json={"name": "Quiz 1", "type": "Quiz"})
    assert client.delete(f"/api/v1/classes/{class_id}").status_code == 204
    entry = _only(db_session, "class.delete", class_id=class_id)
    assert entry.summary == "Deleted class A-S3 — 1 assessment"
    assert entry.before["deleted"]["assessments"] == 1
    # One entry for the delete that was asked for, none for the assessment inside it
    assert _entries(db_session, "assessment.delete", class_id=class_id) == []


def test_assessment_create_update_delete_each_write_one_entry(
    client: TestClient, db_session: Session, default_user: User
):
    cls = make_class(db_session, class_name="T15 Assessments")
    db_session.commit()
    created = client.post(
        f"/api/v1/classes/{cls.id}/assessments", json={"name": "Mid Term 1", "type": "Mid-Term", "total_marks": 20}
    )
    assert created.status_code == 201, created.text
    assessment_id = uuid.UUID(created.json()["id"])

    entry = _only(db_session, "assessment.create", entity_id=assessment_id)
    assert (entry.entity_type, entry.class_id, entry.course_id) == ("assessment", cls.id, cls.course_id)
    assert entry.summary == "Created assessment Mid Term 1"
    assert entry.after["total_marks"] == 20

    assert client.patch(f"/api/v1/assessments/{assessment_id}", json={"total_marks": 25}).status_code == 200
    entry = _only(db_session, "assessment.update", entity_id=assessment_id)
    assert (entry.before, entry.after) == ({"total_marks": 20.0}, {"total_marks": 25.0})
    assert entry.summary == "Updated assessment Mid Term 1: total_marks"

    assert client.delete(f"/api/v1/assessments/{assessment_id}").status_code == 204
    entry = _only(db_session, "assessment.delete", entity_id=assessment_id)
    assert entry.summary == "Deleted assessment Mid Term 1"
    assert entry.actor_id == default_user.id


# ══════════════════════════════════════════════════════════════════════════════
# 2. Course policy and question paper: written by the worker, as the job's owner
# ══════════════════════════════════════════════════════════════════════════════

def test_cp_upload_and_replace_are_logged_by_the_worker_with_the_owner_as_actor(
    client: TestClient, db_session: Session, default_user: User
):
    cls = make_class(db_session, class_name="T15 CP", setup_status="draft")
    db_session.commit()

    # Queued only: nothing has happened to the class yet
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP):
        queued = client.post(f"/api/v1/classes/{cls.id}/course-policy", files=_pdf("policy.pdf"))
        assert queued.status_code == 202
        assert _entries(db_session, class_id=cls.id) == []
        first = finish_cp_upload(client, queued)

    entry = _only(db_session, "cp.upload", class_id=cls.id)
    # The worker has no request and no signed-in user: the actor is who uploaded
    assert (entry.actor_id, entry.actor_email) == (default_user.id, default_user.email)
    assert entry.request_id is None
    assert (entry.entity_type, str(entry.entity_id)) == ("course_policy", first["course_policy_id"])
    assert entry.course_id == cls.course_id
    cards = len(first["created_assessments"])
    assert entry.after["created_assessments"] == cards > 0
    assert entry.after["file_name"] == "policy.pdf"
    assert entry.summary.startswith("Uploaded course policy — ")
    assert f"{cards} assessments created" in entry.summary
    assert entry.before is None
    # The cards are part of this one entry, not entries of their own
    assert _entries(db_session, "assessment.create", class_id=cls.id) == []

    second = _upload_cp(client, cls.id)
    entry = _only(db_session, "cp.replace", class_id=cls.id)
    assert entry.actor_id == default_user.id
    assert entry.summary == f"Replaced course policy — deleted {cards} assessments"
    assert entry.before == {
        "course_policy_id": first["course_policy_id"],
        "deleted": {
            "assessments": cards, "questions": 0, "marks_uploads": 0, "student_marks": 0,
            "students": 0, "calculations": 0, "reports": 0,
        },
    }
    assert entry.after["course_policy_id"] == second["course_policy_id"]
    assert len(_entries(db_session, "cp.upload", class_id=cls.id)) == 1


def test_qp_extract_and_replace_are_logged_by_the_worker_with_the_owner_as_actor(
    client: TestClient, db_session: Session, default_user: User, workspace
):
    assessment = workspace.assessment
    entry = _only(db_session, "qp.extract", entity_id=assessment.id)
    assert entry.actor_id == default_user.id and entry.request_id is None
    assert (entry.entity_type, entry.class_id) == ("assessment", workspace.cls.id)
    assert entry.summary == "Extracted question paper — 2 questions"
    assert entry.after["question_count"] == 2 and len(entry.after["question_ids"]) == 2
    assert entry.after["file_name"] == "paper.pdf"
    # Ids and counts, not the questions themselves
    assert "Dijkstra" not in json.dumps(entry.after)

    set_review(db_session, class_id=workspace.cls.id, cp=True)  # T2.4 gate
    _upload_qp(client, assessment.id, workspace.policy_id, replace=True)
    entry = _only(db_session, "qp.replace", entity_id=assessment.id)
    assert entry.actor_id == default_user.id
    assert entry.summary == "Replaced question paper (2 questions) — deleted 2 questions"
    assert entry.before["deleted"]["questions"] == 2
    assert len(_entries(db_session, "qp.extract", entity_id=assessment.id)) == 1


def test_failed_job_and_refused_request_write_no_entry(client: TestClient, db_session: Session):
    cls = make_class(db_session, class_name="T15 Nothing Happened", setup_status="draft")
    db_session.commit()

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP), \
         patch("modules.cp.cp_parser_ai.generate_json", side_effect=RuntimeError("model crashed")):
        job = finish_job(client, client.post(f"/api/v1/classes/{cls.id}/course-policy", files=_pdf("p.pdf")))
    assert job["status"] == "failed"
    # Saved halfway and rolled back: the entry went with it
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP), \
         patch("services.provenance.for_outcome", side_effect=RuntimeError("boom")):
        job = finish_job(client, client.post(f"/api/v1/classes/{cls.id}/course-policy", files=_pdf("p.pdf")))
    assert job["status"] == "failed"

    refused = client.patch(f"/api/v1/classes/{cls.id}", json={"abbreviation": "x" * 40})
    assert refused.status_code == 422
    assert _entries(db_session, class_id=cls.id) == []


# ══════════════════════════════════════════════════════════════════════════════
# 3. Verify / reopen
# ══════════════════════════════════════════════════════════════════════════════

def test_cp_and_qp_verify_and_unlock_each_write_one_entry(
    client: TestClient, client_for, db_session: Session, default_user: User, workspace
):
    policy, assessment = workspace.policy_id, workspace.assessment

    assert client.post(f"/api/v1/course-policies/{policy}/approve").status_code == 200
    entry = _only(db_session, "cp.verify", class_id=workspace.cls.id)
    assert (entry.entity_type, str(entry.entity_id)) == ("course_policy", policy)
    assert (entry.before, entry.after) == ({"review_status": "DRAFT"}, {"review_status": "APPROVED"})
    assert entry.summary == "Marked the course policy as verified"
    assert entry.actor_id == default_user.id

    admin_user = make_user(db_session, role="ADMIN", full_name="Admin Person")
    assert client_for(admin_user).post(f"/api/v1/course-policies/{policy}/unlock").status_code == 200
    entry = _only(db_session, "cp.unlock", class_id=workspace.cls.id)
    assert entry.before["review_status"] == "APPROVED"
    assert entry.before["reviewed_by"] == str(default_user.id)
    assert entry.after == {"review_status": "DRAFT"}
    assert entry.summary == "Unlocked the course policy (not verified)"
    assert entry.actor_id == admin_user.id

    assert client.post(f"/api/v1/assessments/{assessment.id}/questions/approve").status_code == 200
    entry = _only(db_session, "qp.verify", entity_id=assessment.id)
    assert entry.after == {"qp_review_status": "APPROVED"}
    assert entry.summary == f"Marked the question paper of {assessment.name} as verified"

    # Faculty reopen is refused and logs nothing (T2.3); an admin unlock is logged
    assert client.post(f"/api/v1/assessments/{assessment.id}/questions/reopen").status_code == 409
    assert client.post(f"/api/v1/assessments/{assessment.id}/questions/unlock").status_code == 404
    assert client_for(admin_user).post(f"/api/v1/assessments/{assessment.id}/questions/unlock").status_code == 200
    entry = _only(db_session, "qp.unlock", entity_id=assessment.id)
    assert entry.entity_type == "assessment"
    assert entry.class_id == workspace.cls.id
    assert entry.before["qp_review_status"] == "APPROVED"
    assert entry.before["qp_reviewed_by"] == str(default_user.id)
    assert entry.after == {"qp_review_status": "DRAFT"}
    assert entry.summary == f"Unlocked the question paper of {assessment.name} (not verified)"
    assert entry.actor_id == admin_user.id
    db_session.expire_all()
    assert db_session.query(AuditLog).filter(AuditLog.action == "qp.reopen").count() == 0


# ══════════════════════════════════════════════════════════════════════════════
# 4. Marks, attainment, report
# ══════════════════════════════════════════════════════════════════════════════

def test_marks_attainment_and_report_each_write_one_entry_without_mark_data(
    client: TestClient, db_session: Session, default_user: User, workspace, tmp_path, monkeypatch
):
    monkeypatch.setattr(report_service, "OUTPUT_DIR", tmp_path / "reports")
    (tmp_path / "reports").mkdir()
    assessment = workspace.assessment
    marks_url = f"/api/v1/assessments/{assessment.id}/marks-uploads"
    # T2.4 gates: verified CP and QP before marks
    set_review(db_session, class_id=workspace.cls.id, cp=True)
    assert client.post(f"/api/v1/assessments/{assessment.id}/questions/approve").status_code == 200

    uploaded = client.post(marks_url, files=_marks_xlsx(MARKS_ROWS))
    assert uploaded.status_code == 201, uploaded.text
    upload_id = uploaded.json()["marks_upload"]["id"]
    entry = _only(db_session, "marks.upload", entity_id=assessment.id)
    assert entry.actor_id == default_user.id
    assert entry.summary == "Uploaded marks — 2 students, 4 marks"
    assert entry.after["marks_upload_id"] == upload_id
    assert (entry.after["students"], entry.after["marks"]) == (2, 4)
    assert entry.before is None

    # Verified marks: one marks.verify entry, then Generate is allowed
    assert client.post(f"/api/v1/assessments/{assessment.id}/marks/approve").status_code == 200
    entry = _only(db_session, "marks.verify", entity_id=assessment.id)
    assert (entry.before, entry.after) == ({"marks_review_status": "DRAFT"}, {"marks_review_status": "APPROVED"})
    assert entry.summary == f"Marked the marks of {assessment.name} as verified"

    generated = client.post(
        f"/api/v1/assessments/{assessment.id}/attainment-calculations", json={"marks_upload_id": upload_id}
    )
    assert generated.status_code == 201, generated.text
    calculation_id = generated.json()["id"]
    entry = _only(db_session, "attainment.generate", entity_id=assessment.id)
    assert entry.after["calculation_id"] == calculation_id
    assert entry.after["marks_upload_id"] == upload_id
    assert entry.summary == f"Generated attainment for {assessment.name} — 2 COs"
    assert entry.actor_id == default_user.id

    report = client.post(f"/api/v1/attainment-calculations/{calculation_id}/reports")
    assert report.status_code == 201, report.text
    assert _entries(db_session, "report.download", entity_id=assessment.id) == []
    downloaded = client.get(f"/api/v1/reports/{report.json()['id']}/download")
    assert downloaded.status_code == 200
    entry = _only(db_session, "report.download", entity_id=assessment.id)
    assert entry.after == {"report_id": report.json()["id"], "calculation_id": calculation_id}
    assert entry.summary == f"Downloaded the attainment report of {assessment.name}"
    assert str(entry.request_id) == downloaded.headers["X-Request-ID"]

    # Verified marks are locked (T2.4); straight back to draft so the replace's own entry is checked
    set_review(db_session, assessment_id=assessment.id, marks=False)
    replaced = client.post(marks_url + "?replace=true", files=_marks_xlsx(MARKS_ROWS + [["STU-003", "Carol Secret", 1, 1]]))
    assert replaced.status_code == 201, replaced.text
    entry = _only(db_session, "marks.replace", entity_id=assessment.id)
    assert entry.summary == (
        "Replaced marks (3 students, 6 marks) — "
        "deleted 1 marks upload, 4 student marks, 1 calculation, 1 report"
    )
    assert entry.before["deleted"]["student_marks"] == 4
    assert len(_entries(db_session, "marks.upload", entity_id=assessment.id)) == 1

    # Counts and ids only: no student, no roll number, no mark value anywhere in the log
    everything = json.dumps([
        [e.summary, e.before, e.after] for e in _entries(db_session, class_id=workspace.cls.id)
    ])
    for private in ("Alice", "Bob", "Carol", "Secret", "STU-00", "4.5"):
        assert private not in everything


def test_cards_created_from_the_course_policy_button_are_logged_one_each(
    client: TestClient, db_session: Session, workspace
):
    cls = workspace.cls
    for assessment_id in [a.id for a in db_session.query(Assessment).filter(Assessment.class_id == cls.id)]:
        assert client.delete(f"/api/v1/assessments/{assessment_id}").status_code == 204

    created = client.post(f"/api/v1/classes/{cls.id}/assessments/from-course-policy").json()["created"]
    logged = _entries(db_session, "assessment.create", class_id=cls.id)
    assert {str(e.entity_id) for e in logged} == {a["id"] for a in created} and created
    assert all(e.summary.endswith("from the course policy") for e in logged)


# ══════════════════════════════════════════════════════════════════════════════
# 5. Entries survive what they describe
# ══════════════════════════════════════════════════════════════════════════════

def test_entries_survive_deleting_the_class_and_the_course(
    client: TestClient, client_for, db_session: Session, workspace
):
    cls, assessment = workspace.cls, workspace.assessment
    class_id, course_id, assessment_id = cls.id, cls.course_id, assessment.id
    before_delete = {e.id for e in _entries(db_session, class_id=class_id)}
    assert {e.action for e in _entries(db_session, class_id=class_id)} == {"cp.upload", "qp.extract"}

    assert client.delete(f"/api/v1/classes/{class_id}").status_code == 204
    assert db_session.get(Class, class_id) is None and db_session.get(Assessment, assessment_id) is None
    after_class = _entries(db_session, class_id=class_id)
    assert before_delete < {e.id for e in after_class}
    assert [e.action for e in after_class][-1] == "class.delete"

    assert client.delete(f"/api/v1/courses/{course_id}").status_code == 204
    assert db_session.get(Course, course_id) is None
    survived = _entries(db_session, course_id=course_id)
    assert [e.action for e in survived] == ["cp.upload", "qp.extract", "class.delete", "course.delete"]
    assert _entries(db_session, entity_id=assessment_id)[0].action == "qp.extract"

    # The class is gone, so its own history endpoint is too; the admin log still has it
    assert client.get(f"/api/v1/classes/{class_id}/audit").status_code == 404
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin"))
    listed = admin.get("/api/v1/audit", params={"course": str(course_id)}).json()
    assert [item["action"] for item in listed["items"]] == [
        "course.delete", "class.delete", "qp.extract", "cp.upload",
    ]


def test_entry_keeps_the_email_when_the_user_is_removed(client_for, db_session: Session):
    teacher = make_user(db_session, full_name="Leaving Teacher", email="leaving@attainx-tests.invalid")
    db_session.commit()
    created = client_for(teacher).post(
        "/api/v1/courses", json={"code": f"L{uuid.uuid4().hex[:6]}", "name": "Left Behind", "abbreviation": "LB"}
    )
    course_id = uuid.UUID(created.json()["id"])
    teacher_id = teacher.id

    # users.id -> audit_log.actor_id is ON DELETE SET NULL: the one update the trigger allows
    db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": teacher_id})
    db_session.commit()

    entry = _only(db_session, "course.create", course_id=course_id)
    assert entry.actor_id is None
    assert entry.actor_email == "leaving@attainx-tests.invalid"
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin"))
    item = admin.get("/api/v1/audit", params={"course": str(course_id)}).json()["items"][0]
    assert item["actor_name"] == "leaving@attainx-tests.invalid"


# ══════════════════════════════════════════════════════════════════════════════
# 6. Append-only
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET summary = 'rewritten' WHERE id = :id",
        "UPDATE audit_log SET actor_id = NULL, action = 'course.delete' WHERE id = :id",
        "UPDATE audit_log SET actor_email = 'someone.else@attainx-tests.invalid' WHERE id = :id",
        "DELETE FROM audit_log WHERE id = :id",
    ],
    ids=["update-summary", "update-hidden-behind-actor-null", "update-email", "delete"],
)
def test_update_and_delete_on_audit_log_are_rejected(
    client: TestClient, db_session: Session, statement
):
    code = f"AO{uuid.uuid4().hex[:6]}"
    course_id = uuid.UUID(client.post(
        "/api/v1/courses", json={"code": code, "name": "Append Only", "abbreviation": "AO"}
    ).json()["id"])
    entry = _only(db_session, "course.create", course_id=course_id)
    entry_id = entry.id

    with pytest.raises(DBAPIError) as raised:
        with db_session.begin_nested():
            db_session.execute(text(statement), {"id": entry_id})
    assert "audit_log is append-only" in str(raised.value)

    unchanged = _only(db_session, "course.create", course_id=course_id)
    assert unchanged.id == entry_id
    assert unchanged.summary == "Created course AO (Append Only)"
    assert unchanged.actor_email == entry.actor_email


def test_truncate_stays_allowed_for_the_reset_script(client: TestClient, db_session: Session):
    client.post("/api/v1/courses", json={"code": f"T{uuid.uuid4().hex[:6]}", "name": "Truncate", "abbreviation": "TR"})
    savepoint = db_session.begin_nested()
    db_session.execute(text("TRUNCATE TABLE audit_log"))
    assert db_session.execute(text("SELECT COUNT(*) FROM audit_log")).scalar() == 0
    savepoint.rollback()


# ══════════════════════════════════════════════════════════════════════════════
# 7. Reading
# ══════════════════════════════════════════════════════════════════════════════

def test_other_faculty_get_404_on_a_class_and_assessment_audit(
    client: TestClient, client_for, db_session: Session, workspace
):
    cls, assessment = workspace.cls, workspace.assessment
    other = client_for(make_user(db_session, full_name="Other Teacher"))
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin"))
    missing = uuid.uuid4()

    hidden = other.get(f"/api/v1/classes/{cls.id}/audit")
    absent = other.get(f"/api/v1/classes/{missing}/audit")
    assert hidden.status_code == absent.status_code == 404
    assert hidden.json()["error"]["message"].replace(str(cls.id), "ID") == \
        absent.json()["error"]["message"].replace(str(missing), "ID")
    assert other.get(f"/api/v1/assessments/{assessment.id}/audit").status_code == 404
    assert other.get("/api/v1/audit").status_code == 404
    assert client_for(None).get(f"/api/v1/classes/{cls.id}/audit").status_code == 401

    for reader in (client, admin):
        page = reader.get(f"/api/v1/classes/{cls.id}/audit")
        assert page.status_code == 200
        assert [item["action"] for item in page.json()["items"]] == ["qp.extract", "cp.upload"]
    # The owner is not an admin: the whole log is not theirs to read
    assert client.get("/api/v1/audit").status_code == 404


def test_class_and_assessment_audit_are_newest_first_and_paginated(
    client: TestClient, db_session: Session, default_user: User, workspace
):
    cls, assessment = workspace.cls, workspace.assessment
    for marks in (21, 22, 23):
        assert client.patch(f"/api/v1/assessments/{assessment.id}", json={"total_marks": marks}).status_code == 200

    # The assessment's own history: its question paper and the three edits
    page = client.get(f"/api/v1/assessments/{assessment.id}/audit").json()
    assert [item["action"] for item in page["items"]] == ["assessment.update"] * 3 + ["qp.extract"]
    assert page["next_before"] is None
    newest = page["items"][0]
    assert newest["after"] == {"total_marks": 23.0}
    assert newest["actor_name"] == default_user.full_name
    assert newest["actor_email"] == default_user.email
    assert newest["summary"] == f"Updated assessment {assessment.name}: total_marks"

    # The class's history also has what happened to the class itself: 5 entries, 2 per page
    seen, before = [], None
    for expected_size in (2, 2, 1):
        params = {"limit": 2, **({"before": before} if before else {})}
        page = client.get(f"/api/v1/classes/{cls.id}/audit", params=params).json()
        assert len(page["items"]) == expected_size
        seen += [item["action"] for item in page["items"]]
        before = page["next_before"]
    assert before is None
    assert seen == ["assessment.update"] * 3 + ["qp.extract", "cp.upload"]
    times = [item["occurred_at"] for item in client.get(f"/api/v1/classes/{cls.id}/audit").json()["items"]]
    assert times == sorted(times, reverse=True)

    assert client.get(f"/api/v1/classes/{cls.id}/audit", params={"limit": 0}).status_code == 422
    assert client.get(f"/api/v1/classes/{cls.id}/audit", params={"limit": 101}).status_code == 422


def test_admin_audit_filters(client_for, db_session: Session):
    teacher_a = make_user(db_session, full_name="Teacher A")
    teacher_b = make_user(db_session, full_name="Teacher B")
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin"))
    db_session.commit()
    tag = uuid.uuid4().hex[:5]

    def create_course(user: User, name: str) -> str:
        response = client_for(user).post(
            "/api/v1/courses", json={"code": f"{name}{tag}", "name": f"{name} {tag}", "abbreviation": name}
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    started = datetime.now(timezone.utc)
    course_a = create_course(teacher_a, "FA")
    client_for(teacher_a).patch(f"/api/v1/courses/{course_a}", json={"department": "Maths"})
    middle = datetime.now(timezone.utc)
    course_b = create_course(teacher_b, "FB")
    client_for(teacher_b).delete(f"/api/v1/courses/{course_b}")

    def actions(**params) -> list[str]:
        response = admin.get("/api/v1/audit", params={"limit": 100, **params})
        assert response.status_code == 200, response.text
        mine = {course_a, course_b}
        return [i["action"] for i in response.json()["items"] if i["course_id"] in mine]

    since = {"date_from": started.isoformat()}
    assert actions(**since) == ["course.delete", "course.create", "course.update", "course.create"]
    assert actions(actor=str(teacher_a.id)) == ["course.update", "course.create"]
    assert actions(actor=str(teacher_b.id)) == ["course.delete", "course.create"]
    assert actions(action="course.create", **since) == ["course.create", "course.create"]
    assert actions(action="course.delete", **since) == ["course.delete"]
    assert actions(course=course_b) == ["course.delete", "course.create"]   # a deleted course
    assert actions(course=course_a, action="course.update") == ["course.update"]
    assert actions(date_from=middle.isoformat()) == ["course.delete", "course.create"]
    assert actions(date_from=started.isoformat(), date_to=middle.isoformat()) == ["course.update", "course.create"]
    assert actions(date_from=(started + timedelta(days=1)).isoformat()) == []
    assert actions(actor=str(teacher_a.id), course=course_b) == []

    item = admin.get("/api/v1/audit", params={"course": course_a, "action": "course.update"}).json()["items"][0]
    assert item["actor_name"] == "Teacher A"
    assert (item["before"], item["after"]) == ({"department": None}, {"department": "Maths"})


# ══════════════════════════════════════════════════════════════════════════════
# 8. The helper and the request id
# ══════════════════════════════════════════════════════════════════════════════

def test_every_response_carries_a_request_id(client: TestClient):
    first = client.get("/health/llm").headers["X-Request-ID"]
    second = client.get("/api/v1/me").headers["X-Request-ID"]
    assert uuid.UUID(first) != uuid.UUID(second)
    assert "X-Request-ID" in TestClient(client.app).get("/api/v1/me").headers  # also on a 401


def test_changes_keeps_only_what_differs_and_counts_text_skips_zeros():
    course = SimpleNamespace(name="Old", abbreviation="AB", department=None)
    assert audit.changes(course, {"name": "New", "abbreviation": "AB", "department": None}) == (
        {"name": "Old"}, {"name": "New"},
    )
    labels = {"assessments": "assessments", "student_marks": "student marks", "reports": "reports"}
    assert audit.counts_text({"assessments": 5, "student_marks": 120, "reports": 0}, labels) == (
        "5 assessments, 120 student marks"
    )
    assert audit.counts_text({"assessments": 1}, labels) == "1 assessment"
    assert audit.counts_text({}, labels) == ""
