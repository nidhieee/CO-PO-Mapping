"""T1.2: review status (DRAFT / APPROVED) on course policies and question
papers, provenance on extracted rows, and honest database errors on upload."""

import io
import os
import sys
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import (
    Assessment,
    COPOMapping,
    CourseOutcome,
    CoursePolicy,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    User,
)
from services import provenance
from tests.conftest import finish_cp_upload, finish_job, make_class, make_user, set_review

PROVENANCE_KEYS = {"method", "page", "source_text", "original_value"}

# The synthetic CP fixture's mapping (CO1: PO1 = 3, PSO1 = 2; CO2: PO2 = 2)
# written as a CO-PO matrix on page 4 of the document.
MAPPING_TABLE = [
    ["", "PO1", "PO2", "PSO1"],
    ["CO1", "H", "", "M"],
    ["CO2", "", "M", ""],
]
EXTRACTED_WITH_TABLE = {
    "raw_text": "Synthetic course policy text",
    "pages": [],
    "tables": [{"page": 4, "tables": [MAPPING_TABLE]}],
}
EXTRACTED_PLAIN = {"raw_text": "Synthetic course policy text", "pages": [], "tables": []}


def _upload_cp(client: TestClient, class_id, extracted: dict = EXTRACTED_PLAIN) -> dict:
    """Uploads a CP through the real pipeline: only PDF text extraction is
    stubbed, parsing goes through the fake LLM (conftest.fake_llm)."""
    with patch("modules.cp.cp_service.extract_cp", return_value=extracted):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        response = client.post(f"/api/v1/classes/{class_id}/course-policy", files=files)
        # The upload only queues a job (T1.3); the worker extracts and saves
        return finish_cp_upload(client, response)


def _upload_qp(client: TestClient, assessment_id, course_policy_id, *, replace: bool = False) -> dict:
    """Uploads a QP and runs the worker; returns the finished job."""
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        params = {"course_policy_id": str(course_policy_id), "replace": str(replace).lower()}
        response = client.post(f"/api/v1/assessments/{assessment_id}/questions", files=files, params=params)
        return finish_job(client, response)


def _class_with_cp_and_qp(client: TestClient, db: Session):
    """A class with an uploaded CP and a question paper on its first assessment."""
    cls = make_class(db)
    policy_id = _upload_cp(client, cls.id)["course_policy"]["id"]
    assessment = db.query(Assessment).filter(Assessment.class_id == cls.id).first()
    # T2.4 gate: extracted against a verified CP; back to draft for the CP review tests
    set_review(db, class_id=cls.id, cp=True)
    job = _upload_qp(client, assessment.id, policy_id)
    set_review(db, class_id=cls.id, cp=False)
    assert job["status"] == "succeeded", job
    return cls, policy_id, assessment


# ══════════════════════════════════════════════════════════════════════════════
# 1. Review status
# ══════════════════════════════════════════════════════════════════════════════

def test_new_cp_and_qp_start_as_draft(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    body = _upload_cp(client, cls.id)

    policy = body["course_policy"]
    assert policy["review_status"] == "DRAFT"
    assert policy["reviewed_by"] is None
    assert policy["reviewed_by_name"] is None
    assert policy["reviewed_at"] is None

    assessment = db_session.query(Assessment).filter(Assessment.class_id == cls.id).first()
    set_review(db_session, class_id=cls.id, cp=True)  # T2.4 gate
    assert _upload_qp(client, assessment.id, policy["id"])["status"] == "succeeded"

    read = client.get(f"/api/v1/assessments/{assessment.id}").json()
    assert read["qp_review_status"] == "DRAFT"
    assert read["qp_reviewed_by"] is None
    assert read["qp_reviewed_at"] is None


def test_approve_and_unlock_course_policy(client: TestClient, client_for, db_session: Session, default_user: User):
    cls = make_class(db_session)
    policy_id = _upload_cp(client, cls.id)["course_policy"]["id"]

    approved = client.post(f"/api/v1/course-policies/{policy_id}/approve")
    assert approved.status_code == 200, approved.text
    data = approved.json()
    assert data["review_status"] == "APPROVED"
    assert data["reviewed_by"] == str(default_user.id)
    assert data["reviewed_by_name"] == "Default Teacher"
    assert data["reviewed_at"] is not None

    # The stored row and the class's list agree
    summary = client.get(f"/api/v1/classes/{cls.id}/course-policies").json()[0]
    assert summary["review_status"] == "APPROVED"
    assert summary["reviewed_by_name"] == "Default Teacher"

    # Faculty can no longer reopen it (T2.2b): only an admin can unlock it
    refused = client.post(f"/api/v1/course-policies/{policy_id}/reopen")
    assert refused.status_code == 409, refused.text
    assert client.post(f"/api/v1/course-policies/{policy_id}/unlock").status_code == 404

    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin Person"))
    unlocked = admin.post(f"/api/v1/course-policies/{policy_id}/unlock")
    assert unlocked.status_code == 200, unlocked.text
    data = unlocked.json()
    assert data["review_status"] == "DRAFT"
    assert data["reviewed_by"] is None
    assert data["reviewed_by_name"] is None
    assert data["reviewed_at"] is None

    row = db_session.get(CoursePolicy, uuid.UUID(policy_id))
    db_session.refresh(row)
    assert (row.review_status, row.reviewed_by, row.reviewed_at) == ("DRAFT", None, None)


def test_approve_and_unlock_question_paper(client: TestClient, client_for, db_session: Session, default_user: User):
    _, _, assessment = _class_with_cp_and_qp(client, db_session)
    base = f"/api/v1/assessments/{assessment.id}/questions"

    approved = client.post(f"{base}/approve")
    assert approved.status_code == 200, approved.text
    data = approved.json()
    assert data["qp_review_status"] == "APPROVED"
    assert data["qp_reviewed_by"] == str(default_user.id)
    assert data["qp_reviewed_by_name"] == "Default Teacher"
    assert data["qp_reviewed_at"] is not None

    # Faculty can no longer reopen it (T2.3): only an admin can unlock it
    refused = client.post(f"{base}/reopen")
    assert refused.status_code == 409
    assert client.post(f"{base}/unlock").status_code == 404

    unlocked = client_for(make_user(db_session, role="ADMIN", full_name="Admin Person")).post(f"{base}/unlock")
    assert unlocked.status_code == 200, unlocked.text
    data = unlocked.json()
    assert data["qp_review_status"] == "DRAFT"
    assert data["qp_reviewed_by"] is None
    assert data["qp_reviewed_by_name"] is None
    assert data["qp_reviewed_at"] is None

    # A draft paper: reopen returns it unchanged
    assert client.post(f"{base}/reopen").json()["qp_review_status"] == "DRAFT"


def test_replacing_a_cp_or_qp_goes_back_to_draft(client: TestClient, client_for, db_session: Session):
    cls, policy_id, assessment = _class_with_cp_and_qp(client, db_session)

    # A verified question paper cannot be replaced (T2.3) until an admin unlocks it
    assert client.post(f"/api/v1/assessments/{assessment.id}/questions/approve").status_code == 200
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        refused = client.post(
            f"/api/v1/assessments/{assessment.id}/questions",
            files={"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")},
            params={"course_policy_id": str(policy_id), "replace": "true"},
        )
    assert refused.status_code == 409
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin Person"))
    assert admin.post(f"/api/v1/assessments/{assessment.id}/questions/unlock").status_code == 200
    set_review(db_session, class_id=cls.id, cp=True)  # T2.4 gate
    assert _upload_qp(client, assessment.id, policy_id, replace=True)["status"] == "succeeded"
    set_review(db_session, class_id=cls.id, cp=False)
    read = client.get(f"/api/v1/assessments/{assessment.id}").json()
    assert read["qp_review_status"] == "DRAFT"
    assert read["qp_reviewed_by"] is None

    # A verified course policy cannot be replaced (T2.2b); a draft one can
    replaced = _upload_cp(client, cls.id)["course_policy"]
    assert replaced["id"] != policy_id
    assert replaced["review_status"] == "DRAFT"
    assert replaced["reviewed_by"] is None


def test_question_paper_cannot_be_verified_before_it_exists(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    _upload_cp(client, cls.id)
    assessment = db_session.query(Assessment).filter(Assessment.class_id == cls.id).first()

    response = client.post(f"/api/v1/assessments/{assessment.id}/questions/approve")
    assert response.status_code == 409
    assert client.get(f"/api/v1/assessments/{assessment.id}").json()["qp_review_status"] == "DRAFT"


def test_other_faculty_get_404_and_admin_may_verify(client: TestClient, client_for, db_session: Session):
    _, policy_id, assessment = _class_with_cp_and_qp(client, db_session)
    other = client_for(make_user(db_session, full_name="Other Teacher"))
    paths = [
        f"/api/v1/course-policies/{policy_id}/approve",
        f"/api/v1/course-policies/{policy_id}/reopen",
        f"/api/v1/assessments/{assessment.id}/questions/approve",
        f"/api/v1/assessments/{assessment.id}/questions/reopen",
    ]

    for path in paths:
        response = other.post(path)
        assert response.status_code == 404, f"{path}: {response.status_code}"
    assert client.get(f"/api/v1/course-policies/{policy_id}").json()["review_status"] == "DRAFT"
    assert client.get(f"/api/v1/assessments/{assessment.id}").json()["qp_review_status"] == "DRAFT"

    # Anonymous: 401
    assert client_for(None).post(paths[0]).status_code == 401

    # An admin may verify anyone's
    admin_user = make_user(db_session, role="ADMIN", full_name="Admin Person")
    admin = client_for(admin_user)
    approved = admin.post(paths[0])
    assert approved.status_code == 200, approved.text
    assert approved.json()["reviewed_by"] == str(admin_user.id)
    assert approved.json()["reviewed_by_name"] == "Admin Person"
    assert admin.post(paths[2]).json()["qp_reviewed_by_name"] == "Admin Person"


# ══════════════════════════════════════════════════════════════════════════════
# 2. Provenance
# ══════════════════════════════════════════════════════════════════════════════

def test_provenance_saved_for_mapping_cells_read_from_the_table(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy_id = _upload_cp(client, cls.id, EXTRACTED_WITH_TABLE)["course_policy"]["id"]

    mappings = db_session.query(COPOMapping).filter(COPOMapping.course_policy_id == policy_id).all()
    assert len(mappings) == 3
    for mapping in mappings:
        assert set(mapping.provenance) == PROVENANCE_KEYS
        assert mapping.provenance["method"] == "table"
        assert mapping.provenance["page"] == 4

    co1 = db_session.query(CourseOutcome).filter_by(course_policy_id=policy_id, code="CO1").one()
    po1 = db_session.query(ProgramOutcome).filter_by(course_policy_id=policy_id, code="PO1").one()
    cell = next(m for m in mappings if m.co_id == co1.id and m.po_id == po1.id)
    assert cell.strength == 3
    # The cell as written in the document, before it became a number
    assert cell.provenance["original_value"] == "H"
    assert cell.provenance["source_text"] == "CO1: PO1 = H"


def test_provenance_is_llm_when_no_table_or_regex_was_used(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy_id = _upload_cp(client, cls.id)["course_policy"]["id"]

    mappings = db_session.query(COPOMapping).filter(COPOMapping.course_policy_id == policy_id).all()
    assert mappings
    for mapping in mappings:
        assert mapping.provenance["method"] == "llm"
        assert mapping.provenance["page"] is None
        assert mapping.provenance["source_text"] is None
        assert mapping.provenance["original_value"] == mapping.strength

    for model in (CourseOutcome, ProgramOutcome, ProgramSpecificOutcome):
        rows = db_session.query(model).filter_by(course_policy_id=policy_id).all()
        assert rows
        for row in rows:
            assert set(row.provenance) == PROVENANCE_KEYS
            assert row.provenance["method"] == "llm"
            assert row.provenance["original_value"] == {"id": row.code, "description": row.description}


def test_provenance_is_regex_for_pos_found_by_the_regex(client: TestClient, db_session: Session):
    extracted = {
        "raw_text": (
            "CO-PO Mapping\n"
            "1. PO-1 An ability to apply knowledge of mathematics\n"
            "2. PO-2 An ability to design and conduct experiments\n"
            "3. PO-3 An ability to design a system\n"
        ),
        "pages": [],
        "tables": [],
    }
    cls = make_class(db_session)
    policy_id = _upload_cp(client, cls.id, extracted)["course_policy"]["id"]

    pos = db_session.query(ProgramOutcome).filter_by(course_policy_id=policy_id).all()
    assert sorted(po.code for po in pos) == ["PO1", "PO2", "PO3"]
    for po in pos:
        assert po.provenance["method"] == "regex"
        assert po.description in po.provenance["source_text"]

    # PSOs had no numbered list, so they still came from the LLM
    psos = db_session.query(ProgramSpecificOutcome).filter_by(course_policy_id=policy_id).all()
    assert psos and all(pso.provenance["method"] == "llm" for pso in psos)


def test_provenance_saved_for_questions_and_never_returned(client: TestClient, db_session: Session):
    _, policy_id, assessment = _class_with_cp_and_qp(client, db_session)

    questions = db_session.query(Question).filter(Question.assessment_id == assessment.id).all()
    assert questions
    for question in questions:
        assert set(question.provenance) == PROVENANCE_KEYS
        assert question.provenance["method"] == "llm"
        assert question.provenance["original_value"]["question_no"] == question.question_no

    # Stored only: no API response carries it
    listed = client.get(f"/api/v1/assessments/{assessment.id}/questions")
    policy = client.get(f"/api/v1/course-policies/{policy_id}")
    assert "provenance" not in listed.text
    assert "provenance" not in policy.text


def test_provenance_record_shape_and_source_text_limit():
    record = provenance.build("manual", original_value=2, page=3, source_text="x" * 900)
    assert set(record) == PROVENANCE_KEYS
    assert record["method"] == "manual"
    assert record["page"] == 3
    assert len(record["source_text"]) == 500
    assert provenance.build("llm")["source_text"] is None


def test_cp_methods_reads_the_table_and_never_raises():
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_WITH_TABLE):
        methods = provenance.cp_methods(b"%PDF-1.4 fake", "cp.pdf")
    assert methods["po_regex"] is False and methods["pso_regex"] is False
    assert methods["cells"] == {
        ("CO1", "PO1"): {"page": 4, "raw_value": "H"},
        ("CO1", "PSO1"): {"page": 4, "raw_value": "M"},
        ("CO2", "PO2"): {"page": 4, "raw_value": "M"},
    }
    assert methods["legend"]["status"] == "letters"          # M3.5: the table read by code

    with patch("modules.cp.cp_service.extract_cp", side_effect=RuntimeError("broken pdf")):
        assert provenance.cp_methods(b"junk", "cp.pdf") == {
            "po_regex": False, "pso_regex": False, "cells": {}, "legend": None,
        }


# ══════════════════════════════════════════════════════════════════════════════
# 3. Database errors are not reported as extraction failures
# ══════════════════════════════════════════════════════════════════════════════

def _db_error() -> OperationalError:
    return OperationalError("SELECT 1", {}, Exception("server closed the connection unexpectedly"))


def test_db_error_while_queueing_a_cp_upload_returns_503(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    with patch("services.job_service.get_class", side_effect=_db_error()):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        response = client.post(f"/api/v1/classes/{cls.id}/course-policy", files=files)

    assert response.status_code == 503, response.text
    error = response.json()["error"]
    assert error["type"] == "DatabaseUnavailableError"
    assert error["message"] == "Database unavailable, please try again"
    assert "server closed the connection" not in response.text


def test_db_error_while_saving_a_cp_fails_the_job_with_the_database_message(
    client: TestClient, db_session: Session
):
    """Since T1.3 the extraction runs in the worker: the same honest
    message, now as the job's error."""
    cls = make_class(db_session)
    db_session.commit()
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_PLAIN), \
         patch("services.course_policy_service._wipe_class_dependent_data", side_effect=_db_error()):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        job = finish_job(client, client.post(f"/api/v1/classes/{cls.id}/course-policy", files=files))

    assert job["status"] == "failed"
    assert job["error"] == "Database unavailable, please try again"
    assert "extraction failed" not in job["error"].lower()
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 0


def test_db_error_during_qp_extraction_fails_the_job_with_the_database_message(
    client: TestClient, db_session: Session
):
    cls = make_class(db_session)
    policy_id = _upload_cp(client, cls.id)["course_policy"]["id"]
    assessment = db_session.query(Assessment).filter(Assessment.class_id == cls.id).first()
    set_review(db_session, class_id=cls.id, cp=True)  # T2.4 gate

    with patch("services.question_service.process_qp", side_effect=_db_error()):
        job = _upload_qp(client, assessment.id, policy_id)

    assert job["status"] == "failed"
    assert job["error"] == "Database unavailable, please try again"


def test_extraction_error_fails_the_cp_job_with_the_extraction_message(
    client: TestClient, db_session: Session
):
    cls = make_class(db_session)
    db_session.commit()
    with patch("services.course_policy_service.process_cp", side_effect=ValueError("bad LLM output")):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        job = finish_job(client, client.post(f"/api/v1/classes/{cls.id}/course-policy", files=files))

    assert job["status"] == "failed"
    assert job["error"] == "Course Policy extraction failed. Please check the document and try again."
    assert "bad LLM output" not in job["error"]
