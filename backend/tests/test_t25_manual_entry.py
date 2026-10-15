"""T2.5: failed extractions stay visible until dismissed (DEC-74), and a
course policy / question paper can be entered by hand (DEC-73)."""

import io
import os
import sys
import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, AuditLog, Class, Course  # noqa: E402
from services.errors import AIExtractionError  # noqa: E402
from tests.conftest import finish_cp_upload, finish_job, make_class, make_user, set_review  # noqa: E402

API = "/api/v1"
CP_FIRST = "Verify the course policy first."


def _pdf(name: str) -> dict:
    return {"file": (name, io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}


def _entries(db: Session, action: str) -> list[AuditLog]:
    db.expire_all()
    return list(db.scalars(select(AuditLog).where(AuditLog.action == action)))


def _failed_cp_job(client: TestClient, class_id) -> dict:
    with patch("services.course_policy_service.process_cp", side_effect=ValueError("bad LLM output")):
        job = finish_job(client, client.post(f"{API}/classes/{class_id}/course-policy", files=_pdf("cp.pdf")))
    assert job["status"] == "failed", job
    return job


def _good_cp(client: TestClient, class_id) -> dict:
    with patch("modules.cp.cp_service.extract_cp", return_value={"raw_text": "CP", "pages": [], "tables": []}):
        return finish_cp_upload(client, client.post(f"{API}/classes/{class_id}/course-policy", files=_pdf("cp.pdf")))


def _failed_qp_job(client: TestClient, assessment_id, policy_id) -> dict:
    with patch("services.question_service.process_qp", side_effect=AIExtractionError("model crashed")):
        job = finish_job(client, client.post(
            f"{API}/assessments/{assessment_id}/questions", files=_pdf("qp.pdf"),
            params={"course_policy_id": policy_id},
        ))
    assert job["status"] == "failed", job
    return job


@pytest.fixture
def ws(client: TestClient, db_session: Session):
    """A class with the synthetic CP verified, and its first assessment without questions."""
    cls = make_class(db_session)
    policy_id = _good_cp(client, cls.id)["course_policy_id"]
    set_review(db_session, class_id=cls.id, cp=True)
    assessment = (
        db_session.query(Assessment).filter(Assessment.class_id == cls.id).order_by(Assessment.name).first()
    )
    assessment.total_marks = Decimal("10")
    db_session.commit()
    return type("WS", (), {"cls": cls, "policy_id": policy_id, "aid": str(assessment.id)})


# ══════════════════════════════════════════════════════════════════════════════
# 1. Failed jobs after reload
# ══════════════════════════════════════════════════════════════════════════════

def test_a_failed_cp_job_is_returned_until_dismissed(client: TestClient, db_session: Session):
    cls = make_class(db_session, setup_status="draft")
    db_session.commit()
    active = f"{API}/classes/{cls.id}/jobs/active"
    assert client.get(active).json() is None

    job = _failed_cp_job(client, cls.id)
    # As after a reload or in another browser
    seen = client.get(active).json()
    assert (seen["id"], seen["status"], seen["dismissed_at"]) == (job["id"], "failed", None)
    assert seen["error"]

    dismissed = client.post(f"{API}/jobs/{job['id']}/dismiss")
    assert dismissed.status_code == 200, dismissed.text
    assert dismissed.json()["dismissed_at"] is not None
    assert client.get(active).json() is None


def test_a_newer_course_policy_hides_an_older_failure(client: TestClient, db_session: Session):
    cls = make_class(db_session, setup_status="draft")
    db_session.commit()
    _failed_cp_job(client, cls.id)
    assert client.post(f"{API}/classes/{cls.id}/course-policy/manual").status_code == 201
    assert client.get(f"{API}/classes/{cls.id}/jobs/active").json() is None

    # A replace that fails after it is shown again
    second = _failed_cp_job(client, cls.id)
    assert client.get(f"{API}/classes/{cls.id}/jobs/active").json()["id"] == second["id"]


def test_a_failed_qp_job_is_returned_until_dismissed_or_a_newer_paper(client: TestClient, db_session: Session, ws):
    active = f"{API}/assessments/{ws.aid}/jobs/active"
    job = _failed_qp_job(client, ws.aid, ws.policy_id)
    assert client.get(active).json()["id"] == job["id"]
    assert client.post(f"{API}/jobs/{job['id']}/dismiss").status_code == 200
    assert client.get(active).json() is None

    # Another failure, then the teacher starts entering it by hand: the failure is history
    job = _failed_qp_job(client, ws.aid, ws.policy_id)
    assert client.get(active).json()["id"] == job["id"]
    assert client.post(f"{API}/assessments/{ws.aid}/questions/start-manual").status_code == 200
    assert client.get(active).json() is None


def test_dismiss_access_and_running_jobs(client: TestClient, client_for, db_session: Session):
    cls = make_class(db_session, setup_status="draft")
    db_session.commit()
    job = _failed_cp_job(client, cls.id)

    other = client_for(make_user(db_session, full_name="Other Teacher"))
    assert other.post(f"{API}/jobs/{job['id']}/dismiss").status_code == 404
    assert other.post(f"{API}/jobs/{uuid.uuid4()}/dismiss").status_code == 404
    assert client.get(f"{API}/classes/{cls.id}/jobs/active").json()["id"] == job["id"]
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin Person"))
    assert admin.post(f"{API}/jobs/{job['id']}/dismiss").status_code == 200

    # A job still queued cannot be dismissed
    queued = client.post(f"{API}/classes/{cls.id}/course-policy", files=_pdf("cp.pdf"))
    assert queued.status_code == 202
    refused = client.post(f"{API}/jobs/{queued.json()['job_id']}/dismiss")
    assert refused.status_code == 409


# ══════════════════════════════════════════════════════════════════════════════
# 2. Manual course policy
# ══════════════════════════════════════════════════════════════════════════════

def test_manual_course_policy(client: TestClient, client_for, db_session: Session, default_user):
    cls = make_class(db_session, setup_status="draft")
    db_session.commit()
    course = db_session.get(Course, cls.course_id)

    other = client_for(make_user(db_session, full_name="Other Teacher"))
    assert other.post(f"{API}/classes/{cls.id}/course-policy/manual").status_code == 404

    created = client.post(f"{API}/classes/{cls.id}/course-policy/manual")
    assert created.status_code == 201, created.text
    policy = created.json()
    assert (policy["course_name"], policy["course_code"]) == (course.name, course.code)
    assert policy["academic_year"] == cls.academic_year
    assert (policy["review_status"], policy["course_outcomes"], policy["assessment_scheme"]) == ("DRAFT", [], [])
    db_session.expire_all()
    assert db_session.get(Class, cls.id).setup_status == "active"

    entries = _entries(db_session, "cp.manual_create")
    assert len(entries) == 1
    assert entries[0].actor_id == default_user.id and entries[0].class_id == cls.id
    assert entries[0].after["class_activated"] is True

    # The checks say what is missing; the edit endpoints fill it in
    base = f"{API}/course-policies/{policy['id']}"
    checks = client.get(f"{base}/validate").json()
    assert "NO_COURSE_OUTCOMES" in [e["code"] for e in checks["errors"]]
    assert {"NO_PROGRAM_OUTCOMES", "NO_ASSESSMENT_SCHEME", "NO_PSOS"} <= {w["code"] for w in checks["warnings"]}
    assert client.post(f"{base}/course-outcomes", json={"code": "CO1", "description": "Analyse"}).status_code == 201
    # A scheme row makes its assessment card (same sync as T2.2c)
    assert client.post(f"{base}/assessment-scheme", json={"assessment_type": "Class Test 1", "weightage": "20 Marks"}).status_code in (200, 201)
    names = [a.name for a in db_session.query(Assessment).filter(Assessment.class_id == cls.id)]
    assert names == ["Class Test 1"]

    # Only once: then it is edited or replaced
    again = client.post(f"{API}/classes/{cls.id}/course-policy/manual")
    assert again.status_code == 409
    assert len(_entries(db_session, "cp.manual_create")) == 1


def test_a_manual_course_policy_can_be_replaced_by_an_upload(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    db_session.commit()
    manual_id = client.post(f"{API}/classes/{cls.id}/course-policy/manual").json()["id"]
    replaced = _good_cp(client, cls.id)
    assert replaced["course_policy_id"] != manual_id
    assert len(replaced["course_policy"]["course_outcomes"]) == 2


# ══════════════════════════════════════════════════════════════════════════════
# 3. Manual question paper
# ══════════════════════════════════════════════════════════════════════════════

def test_manual_question_paper_gate_and_conflicts(client: TestClient, db_session: Session, ws):
    url = f"{API}/assessments/{ws.aid}/questions/start-manual"
    set_review(db_session, class_id=ws.cls.id, cp=False)
    refused = client.post(url)
    assert refused.status_code == 409
    assert refused.json()["error"]["message"] == CP_FIRST

    set_review(db_session, class_id=ws.cls.id, cp=True)
    # Not while an extraction is queued
    queued = client.post(
        f"{API}/assessments/{ws.aid}/questions", files=_pdf("qp.pdf"), params={"course_policy_id": ws.policy_id}
    )
    assert queued.status_code == 202
    assert client.post(url).status_code == 409
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        assert finish_job(client, queued)["status"] == "succeeded"
    # Not once questions exist
    conflict = client.post(url)
    assert conflict.status_code == 409
    assert "already has a question paper" in conflict.json()["error"]["message"]


def test_a_manual_question_paper_is_entered_and_verified(client: TestClient, client_for, db_session: Session, ws, default_user):
    base = f"{API}/assessments/{ws.aid}"
    other = client_for(make_user(db_session, full_name="Other Teacher"))
    assert other.post(f"{base}/questions/start-manual").status_code == 404

    started = client.post(f"{base}/questions/start-manual")
    assert started.status_code == 200, started.text
    assert started.json()["qp_manual_started_at"] is not None
    assert started.json()["qp_review_status"] == "DRAFT"
    # Starting twice changes nothing
    assert client.post(f"{base}/questions/start-manual").status_code == 200
    entries = [e for e in _entries(db_session, "qp.manual_create") if str(e.entity_id) == ws.aid]
    assert len(entries) == 1 and entries[0].actor_id == default_user.id

    # Empty: nothing to verify yet
    assert [e["code"] for e in client.get(f"{base}/questions/validate").json()["errors"]] == ["NO_QUESTIONS"]
    assert client.post(f"{base}/questions/approve").status_code == 409

    co = {c["code"]: c["id"] for c in client.get(f"{API}/course-policies/{ws.policy_id}").json()["course_outcomes"]}
    for no, cos in (("Q1", ["CO1"]), ("Q2", ["CO2"])):
        q = client.post(f"{base}/questions/manual", json={"question_no": no, "question_text": f"{no} text", "max_marks": 5})
        assert q.status_code == 201, q.text
        assert client.put(f"{base}/questions/{q.json()['id']}/co-tags", json={"co_ids": [co[c] for c in cos]}).status_code == 200

    # Same rules as an extracted paper
    assert client.get(f"{base}/questions/validate").json()["errors"] == []
    approved = client.post(f"{base}/questions/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["qp_review_status"] == "APPROVED"
    # …and the same lock
    assert client.post(f"{base}/questions/manual", json={"question_no": "Q3", "max_marks": 1}).status_code == 409


def test_a_manual_question_paper_can_be_replaced_by_an_upload_while_draft(client: TestClient, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}"
    assert client.post(f"{base}/questions/start-manual").status_code == 200
    assert client.post(f"{base}/questions/manual", json={"question_no": "Q9", "max_marks": 3}).status_code == 201
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        job = finish_job(client, client.post(
            f"{base}/questions", files=_pdf("qp.pdf"), params={"course_policy_id": ws.policy_id, "replace": "true"},
        ))
    assert job["status"] == "succeeded", job
    assert sorted(q["question_no"] for q in client.get(f"{base}/questions").json()) == ["Q1", "Q2"]
