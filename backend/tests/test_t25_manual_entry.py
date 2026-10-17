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
    _good_cp(client, cls.id)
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

    # Another failure, then another upload succeeds: the failure is history
    _failed_qp_job(client, ws.aid, ws.policy_id)
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        finish_job(client, client.post(
            f"{API}/assessments/{ws.aid}/questions", files=_pdf("qp.pdf"),
            params={"course_policy_id": ws.policy_id, "replace": "true"},
        ))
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
# 2. Manual endpoints deleted (T4.3)
# ══════════════════════════════════════════════════════════════════════════════

def test_manual_endpoints_are_deleted(client: TestClient, db_session: Session, ws):
    assert client.post(f"{API}/classes/{ws.cls.id}/course-policy/manual").status_code in (404, 405)
    assert client.post(f"{API}/assessments/{ws.aid}/questions/start-manual").status_code in (404, 405)

