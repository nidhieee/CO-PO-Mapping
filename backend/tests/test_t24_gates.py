"""T2.4: workflow gates (CP -> QP -> marks -> Generate, DEC-69), marks
verification and lock (DEC-70), admin unlock deleting the results built on
the unlocked data (DEC-71), and CP codes written "CO-1" / "PO 2"."""

import io
import os
import sys
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, AttainmentCalculation, AuditLog, CourseOutcome, ProgramOutcome, Report  # noqa: E402
from services import report_service  # noqa: E402
from tests.conftest import (  # noqa: E402
    finish_cp_upload, finish_job, make_assessment, make_class, make_user, set_review, template_file,
)

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CP_FIRST = "Verify the course policy first."
QP_FIRST = "Verify the question paper first."
MARKS_LOCKED = "These marks are verified and locked. Only an admin can unlock them."


def _pdf(name: str) -> dict:
    return {"file": (name, io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}


def _marks(rows=None) -> dict:
    """Any workbook: enough for requests the gates refuse before the file is read."""
    workbook = openpyxl.Workbook()
    for row in rows or [["Roll No", "Student Name", "Q1", "Q2"], ["STU-001", "Alice", 4, 3], ["STU-002", "Bob", 2, 5]]:
        workbook.active.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return {"file": ("marks.xlsx", io.BytesIO(buffer.getvalue()), XLSX)}


def _post_qp(client: TestClient, assessment_id, policy_id, *, replace=False):
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        return client.post(
            f"{API}/assessments/{assessment_id}/questions", files=_pdf("qp.pdf"),
            params={"course_policy_id": policy_id, "replace": str(replace).lower()},
        )


def _finish_qp(client: TestClient, queued) -> dict:
    """Runs the QP job with the same synthetic text (M3.6: the pipeline never
    asks the LLM about an empty text, so the stub PDF needs it here too)."""
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        return finish_job(client, queued)


def _entries(db: Session, action: str, entity_id) -> list[AuditLog]:
    db.expire_all()
    return list(db.scalars(
        select(AuditLog).where(AuditLog.action == action, AuditLog.entity_id == uuid.UUID(str(entity_id)))
    ))


@pytest.fixture
def ws(client: TestClient, db_session: Session):
    """Synthetic CP (CO1, CO2) uploaded but not verified; first assessment out of 10."""
    cls = make_class(db_session)
    with patch("modules.cp.cp_service.extract_cp", return_value={"raw_text": "CP", "pages": [], "tables": []}):
        policy = finish_cp_upload(client, client.post(f"{API}/classes/{cls.id}/course-policy", files=_pdf("cp.pdf")))
    assessment = (
        db_session.query(Assessment).filter(Assessment.class_id == cls.id).order_by(Assessment.name).first()
    )
    assessment.total_marks = Decimal("10")
    db_session.commit()
    return SimpleNamespace(cls=cls, policy_id=policy["course_policy_id"], assessment=assessment, aid=str(assessment.id))


def _through_qp(client: TestClient, ws) -> None:
    """CP verified, QP extracted and verified."""
    assert client.post(f"{API}/course-policies/{ws.policy_id}/approve").status_code == 200
    assert _finish_qp(client, _post_qp(client, ws.aid, ws.policy_id))["status"] == "succeeded"
    assert client.post(f"{API}/assessments/{ws.aid}/questions/approve").status_code == 200


def _through_generate(client: TestClient, ws) -> dict:
    _through_qp(client, ws)
    upload = client.post(f"{API}/assessments/{ws.aid}/marks-uploads", files=template_file(client, ws.aid))
    assert upload.status_code == 201, upload.text
    assert client.post(f"{API}/assessments/{ws.aid}/marks/approve").status_code == 200
    upload_id = upload.json()["marks_upload"]["id"]
    calc = client.post(f"{API}/assessments/{ws.aid}/attainment-calculations", json={"marks_upload_id": upload_id})
    assert calc.status_code == 201, calc.text
    return {"upload_id": upload_id, "calculation_id": calc.json()["id"]}


# ══════════════════════════════════════════════════════════════════════════════
# 1. Gates
# ══════════════════════════════════════════════════════════════════════════════

def test_question_paper_needs_a_verified_course_policy(client: TestClient, db_session: Session, ws):
    refused = _post_qp(client, ws.aid, ws.policy_id)
    assert refused.status_code == 409
    assert refused.json()["error"]["message"] == CP_FIRST

    assert client.post(f"{API}/course-policies/{ws.policy_id}/approve").status_code == 200
    queued = _post_qp(client, ws.aid, ws.policy_id)
    assert queued.status_code == 202, queued.text
    assert _finish_qp(client, queued)["status"] == "succeeded"


def test_the_job_checks_the_course_policy_again_when_it_saves(client: TestClient, client_for, db_session: Session, ws):
    assert client.post(f"{API}/course-policies/{ws.policy_id}/approve").status_code == 200
    queued = _post_qp(client, ws.aid, ws.policy_id)
    assert queued.status_code == 202
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin Person"))
    assert admin.post(f"{API}/course-policies/{ws.policy_id}/unlock").status_code == 200
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        job = finish_job(client, queued)
    assert (job["status"], job["error"]) == ("failed", CP_FIRST)
    assert client.get(f"{API}/assessments/{ws.aid}/questions").json() == []


def test_marks_need_a_verified_question_paper(client: TestClient, db_session: Session, ws):
    assert client.post(f"{API}/course-policies/{ws.policy_id}/approve").status_code == 200
    assert _finish_qp(client, _post_qp(client, ws.aid, ws.policy_id))["status"] == "succeeded"

    refused = client.post(f"{API}/assessments/{ws.aid}/marks-uploads", files=_marks())
    assert refused.status_code == 409
    assert refused.json()["error"]["message"] == QP_FIRST

    assert client.post(f"{API}/assessments/{ws.aid}/questions/approve").status_code == 200
    uploaded = client.post(f"{API}/assessments/{ws.aid}/marks-uploads", files=template_file(client, ws.aid))
    assert uploaded.status_code == 201, uploaded.text
    assert client.get(f"{API}/assessments/{ws.aid}").json()["marks_review_status"] == "DRAFT"


def test_marks_only_assessments_need_only_the_course_policy(client: TestClient, db_session: Session, ws):
    project = make_assessment(db_session, class_id=ws.cls.id, name="Mini Project", type="Project", total_marks=10)
    db_session.commit()
    refused = client.post(f"{API}/assessments/{project.id}/marks-uploads", files=_marks())
    assert refused.status_code == 409
    assert refused.json()["error"]["message"] == CP_FIRST

    set_review(db_session, class_id=ws.cls.id, cp=True)
    allowed = client.post(f"{API}/assessments/{project.id}/marks-uploads", files=template_file(client, project.id))
    assert allowed.status_code == 201, allowed.text

    # Generate: CP + marks, no question paper needed
    refused = client.post(
        f"{API}/assessments/{project.id}/attainment-calculations", json={"marks_upload_id": str(uuid.uuid4())}
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["details"]["missing"] == ["marks"]


def test_generate_lists_what_is_missing(client: TestClient, db_session: Session, ws):
    url = f"{API}/assessments/{ws.aid}/attainment-calculations"
    refused = client.post(url, json={"marks_upload_id": str(uuid.uuid4())})
    assert refused.status_code == 409
    error = refused.json()["error"]
    assert error["details"]["missing"] == ["course_policy", "question_paper", "marks"]
    assert error["message"] == "Verify the course policy, question paper and marks first, then generate attainment."

    _through_qp(client, ws)
    upload = client.post(f"{API}/assessments/{ws.aid}/marks-uploads", files=template_file(client, ws.aid))
    body = {"marks_upload_id": upload.json()["marks_upload"]["id"]}
    refused = client.post(url, json=body)
    assert refused.status_code == 409
    assert refused.json()["error"]["details"]["missing"] == ["marks"]

    assert client.post(f"{API}/assessments/{ws.aid}/marks/approve").status_code == 200
    assert client.post(url, json=body).status_code == 201


# ══════════════════════════════════════════════════════════════════════════════
# 2. Marks verification and lock
# ══════════════════════════════════════════════════════════════════════════════

def test_marks_approve_lock_and_admin_unlock(client: TestClient, client_for, db_session: Session, ws, default_user):
    base = f"{API}/assessments/{ws.aid}"
    _through_qp(client, ws)
    # Nothing uploaded yet: nothing to verify
    refused = client.post(f"{base}/marks/approve")
    assert refused.status_code == 409
    assert [e["code"] for e in refused.json()["error"]["details"]["errors"]] == ["NO_MARKS"]

    upload_id = client.post(f"{base}/marks-uploads", files=template_file(client, ws.aid)).json()["marks_upload"]["id"]
    assert client.get(f"{base}/marks/validate").json()["errors"] == []
    approved = client.post(f"{base}/marks/approve")
    assert approved.status_code == 200, approved.text
    data = approved.json()
    assert (data["marks_review_status"], data["marks_reviewed_by"], data["marks_reviewed_by_name"]) == (
        "APPROVED", str(default_user.id), "Default Teacher"
    )

    # Locked: replace, delete and a second verify answer 409
    for response in (
        client.post(f"{base}/marks-uploads?replace=true", files=_marks()),
        client.delete(f"{API}/marks-uploads/{upload_id}"),
        client.post(f"{base}/marks/approve"),
    ):
        assert response.status_code == 409, response.text
        assert response.json()["error"]["message"] == MARKS_LOCKED

    # Only an admin unlocks: the owner and other faculty get 404
    other = client_for(make_user(db_session, full_name="Other Teacher"))
    for who in (client, other):
        assert who.post(f"{base}/marks/unlock").status_code == 404
        assert who.get(f"{base}/marks/unlock-impact").status_code == 404
    assert other.post(f"{base}/marks/approve").status_code == 404
    assert other.get(f"{base}/marks").status_code == 404
    assert other.get(f"{base}/marks/validate").status_code == 404

    admin_user = make_user(db_session, role="ADMIN", full_name="Admin Person")
    admin = client_for(admin_user)
    unlocked = admin.post(f"{base}/marks/unlock")
    assert unlocked.status_code == 200, unlocked.text
    assert (unlocked.json()["marks_review_status"], unlocked.json()["marks_reviewed_by"]) == ("DRAFT", None)
    assert len(_entries(db_session, "marks.verify", ws.aid)) == 1
    entry = _entries(db_session, "marks.unlock", ws.aid)
    assert len(entry) == 1 and entry[0].actor_id == admin_user.id
    # A draft: nothing more logged
    assert admin.post(f"{base}/marks/unlock").json()["marks_review_status"] == "DRAFT"
    assert len(_entries(db_session, "marks.unlock", ws.aid)) == 1
    # Unlocked: the teacher can replace them; new marks start as DRAFT
    assert client.post(f"{base}/marks-uploads?replace=true", files=template_file(client, ws.aid)).status_code == 201


def test_marks_grid_and_summary(client: TestClient, ws):
    _through_qp(client, ws)
    rows = [["60001", "1", "Alice", 4, 3], ["60002", "2", "Bob", 2, "AB"]]
    client.post(f"{API}/assessments/{ws.aid}/marks-uploads", files=template_file(client, ws.aid, rows))
    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    assert [q["question_no"] for q in grid["questions"]] == ["Q1", "Q2"]
    assert [(s["identifier"], s["marks"], s["final"]) for s in grid["students"]] == [
        ("60001", [4, 3], 7.0), ("60002", [2, "AB"], 2.0),
    ]
    assert (grid["summary"]["students"], grid["summary"]["questions"]) == (2, 2)


def test_a_verified_question_paper_with_verified_marks_cannot_be_replaced(client: TestClient, client_for, db_session: Session, ws):
    """A QP replace deletes the marks: verified marks block it even after the QP is unlocked."""
    _through_generate(client, ws)
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin Person"))
    assert admin.post(f"{API}/assessments/{ws.aid}/questions/unlock").status_code == 200
    refused = _post_qp(client, ws.aid, ws.policy_id, replace=True)
    assert refused.status_code == 409
    assert refused.json()["error"]["message"] == MARKS_LOCKED


# ══════════════════════════════════════════════════════════════════════════════
# 3. Unlock deletes the results built on the data
# ══════════════════════════════════════════════════════════════════════════════

def _count(db: Session, model, assessment_id) -> int:
    db.expire_all()
    return db.query(model).filter(model.assessment_id == uuid.UUID(str(assessment_id))).count()


@pytest.mark.parametrize("what", ["marks", "questions"])
def test_unlocking_marks_or_question_paper_deletes_its_results(
    what, client: TestClient, client_for, db_session: Session, ws, tmp_path, monkeypatch
):
    monkeypatch.setattr(report_service, "OUTPUT_DIR", tmp_path / "reports")
    (tmp_path / "reports").mkdir()
    ids = _through_generate(client, ws)
    assert client.post(f"{API}/attainment-calculations/{ids['calculation_id']}/reports").status_code == 201
    admin_user = make_user(db_session, role="ADMIN", full_name="Admin Person")
    admin = client_for(admin_user)

    impact = admin.get(f"{API}/assessments/{ws.aid}/{what}/unlock-impact")
    assert impact.status_code == 200, impact.text
    assert impact.json() == {"calculations": 1, "reports": 1}
    assert admin.post(f"{API}/assessments/{ws.aid}/{what}/unlock").status_code == 200

    assert _count(db_session, AttainmentCalculation, ws.aid) == 0
    assert _count(db_session, Report, ws.aid) == 0
    action = "marks.unlock" if what == "marks" else "qp.unlock"
    entry = _entries(db_session, action, ws.aid)[0]
    assert entry.before["deleted"] == {"calculations": 1, "reports": 1}
    assert entry.summary.endswith("— deleted 1 calculation, 1 report")
    # The marks themselves stay
    assert client.get(f"{API}/assessments/{ws.aid}/marks").json()["summary"]["students"] == 2


def test_unlocking_the_course_policy_deletes_every_result_of_the_class(
    client: TestClient, client_for, db_session: Session, ws
):
    _through_generate(client, ws)
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin Person"))
    impact = admin.get(f"{API}/course-policies/{ws.policy_id}/unlock-impact")
    assert impact.json() == {"calculations": 1, "reports": 0}
    assert client.get(f"{API}/course-policies/{ws.policy_id}/unlock-impact").status_code == 404

    assert admin.post(f"{API}/course-policies/{ws.policy_id}/unlock").status_code == 200
    assert _count(db_session, AttainmentCalculation, ws.aid) == 0
    entry = _entries(db_session, "cp.unlock", ws.policy_id)[0]
    assert entry.before["deleted"] == {"calculations": 1, "reports": 0}
    # The QP and the marks keep their own verification
    data = client.get(f"{API}/assessments/{ws.aid}").json()
    assert (data["qp_review_status"], data["marks_review_status"]) == ("APPROVED", "APPROVED")
    # …but Generate waits for the course policy again
    refused = client.post(
        f"{API}/assessments/{ws.aid}/attainment-calculations", json={"marks_upload_id": str(uuid.uuid4())}
    )
    assert refused.json()["error"]["details"]["missing"] == ["course_policy"]


# ══════════════════════════════════════════════════════════════════════════════
# 4. CP codes with a hyphen or a space
# ══════════════════════════════════════════════════════════════════════════════

def test_course_policy_codes_with_hyphen_or_space_are_well_formed(client: TestClient, db_session: Session, ws):
    base = f"{API}/course-policies/{ws.policy_id}"
    for co in db_session.query(CourseOutcome).filter(CourseOutcome.class_id == ws.cls.id):
        co.code = co.code.replace("CO", "CO-")
    for po in db_session.query(ProgramOutcome).filter(ProgramOutcome.course_policy_id == uuid.UUID(ws.policy_id)):
        po.code = po.code.replace("PO", "PO ")
    db_session.commit()

    codes = [e["code"] for e in client.get(f"{base}/validate").json()["errors"]]
    assert "MALFORMED_CODE" not in codes and "DUPLICATE_CODE" not in codes

    # Compared by type + number: "CO1" is the same CO as "CO-1"
    clash = client.post(f"{base}/course-outcomes", json={"code": "CO1", "description": "Again"})
    assert clash.status_code == 409
    added = client.post(f"{base}/course-outcomes", json={"code": "CO-3", "description": "Third"})
    assert added.status_code == 201, added.text
    db_session.add(CourseOutcome(
        course_policy_id=uuid.UUID(ws.policy_id), class_id=ws.cls.id, code="co 3", description="Dup",
    ))
    db_session.commit()
    errors = client.get(f"{base}/validate").json()["errors"]
    assert [e["code"] for e in errors].count("DUPLICATE_CODE") == 2
