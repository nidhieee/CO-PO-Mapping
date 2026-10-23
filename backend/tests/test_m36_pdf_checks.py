"""M3.6 (T2.6, B-24, B-25): unreadable PDFs fail fast; duplicate codes handled.

  * A scanned (image-only), password-protected or corrupt PDF is refused at
    upload (422, no job, no LLM call) and again in the worker before any LLM
    call. Samples: tests/fixtures/pdfs/scanned_sample.pdf (one image page,
    no text layer) and encrypted_sample.pdf (one text page, password "test"),
    both synthetic.
  * CO / PO / PSO codes repeated in an extraction ("CO2" and "CO-2") are
    saved once — the first — with a DUPLICATE_CODE review warning; mapping
    cells of the dropped one go to the kept one.

These tests ask for `real_pdf_checks` (conftest skips the PDF check for the
tests that upload stub bytes).
"""

import io
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import COPOMapping, CourseOutcome, CoursePolicy, Job, ProgramOutcome  # noqa: E402
from services import upload_security  # noqa: E402
from services.upload_security import PDF_PROBLEM_MESSAGES  # noqa: E402
from shared.pdf_utils import pdf_text_problem  # noqa: E402
from tests.conftest import make_class, run_worker  # noqa: E402
from tests.test_t21_review_edit import EXTRACTED_PLAIN, ws  # noqa: E402, F401

API = "/api/v1"
# The real check, taken at import time (conftest's pdf_text_checks may replace it for a test)
REAL_REQUIRE_READABLE_PDF = upload_security.require_readable_pdf
PDFS = Path(backend_dir) / "tests" / "fixtures" / "pdfs"
SCANNED = (PDFS / "scanned_sample.pdf").read_bytes()
ENCRYPTED = (PDFS / "encrypted_sample.pdf").read_bytes()
CORRUPT = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R"     # truncated after the header
NO_TEXT = "This PDF has no readable text (it may be a scanned image). Upload a PDF with selectable text."
PASSWORD = "This PDF is password-protected. Upload a copy without a password."
UNREADABLE = "This PDF could not be read. Check the file and upload it again."


def _files(content: bytes) -> dict:
    return {"file": ("document.pdf", io.BytesIO(content), "application/pdf")}


def _jobs(db: Session) -> int:
    return db.scalar(select(func.count(Job.id))) or 0


# ══════════════════════════════════════════════════════════════════════════════
# The check (pure)
# ══════════════════════════════════════════════════════════════════════════════

def test_the_samples_and_a_real_paper():
    assert pdf_text_problem(SCANNED) == "no_text"
    assert pdf_text_problem(ENCRYPTED) == "encrypted"
    assert pdf_text_problem(CORRUPT) == "unreadable"
    assert pdf_text_problem(b"%PDF-1.4 fake") == "unreadable"
    real = Path(backend_dir).parent / "test_qp" / "MTT1_25_A.pdf"
    if real.exists():
        assert pdf_text_problem(real.read_bytes()) is None
    assert PDF_PROBLEM_MESSAGES == {"no_text": NO_TEXT, "encrypted": PASSWORD, "unreadable": UNREADABLE}


# ══════════════════════════════════════════════════════════════════════════════
# At upload: 422, no job, no LLM call
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("content, message", [(SCANNED, NO_TEXT), (ENCRYPTED, PASSWORD), (CORRUPT, UNREADABLE)])
def test_course_policy_upload_refuses(client: TestClient, db_session: Session, fake_llm, real_pdf_checks,
                                      content, message):
    cls = make_class(db_session)
    before = _jobs(db_session)
    response = client.post(f"{API}/classes/{cls.id}/course-policy", files=_files(content))
    assert response.status_code == 422, response.text
    assert response.json()["error"]["message"] == message
    assert _jobs(db_session) == before and fake_llm.calls == []


@pytest.mark.parametrize("content, message", [(SCANNED, NO_TEXT), (ENCRYPTED, PASSWORD), (CORRUPT, UNREADABLE)])
def test_question_paper_uploads_refuse(client: TestClient, db_session: Session, fake_llm, monkeypatch, ws,  # noqa: F811
                                       content, message):
    # `ws` uploads stub PDFs; the real check from here on
    monkeypatch.setattr(upload_security, "require_readable_pdf", REAL_REQUIRE_READABLE_PDF)
    before_jobs, before_calls = _jobs(db_session), len(fake_llm.calls)
    for url, params in [
        (f"{API}/assessments/{ws.aid}/questions", {"course_policy_id": ws.policy_id, "replace": "true"}),
        (f"{API}/assessments/{ws.aid}/question-sets", {}),
    ]:
        response = client.post(url, files=_files(content), params=params)
        assert response.status_code == 422, (url, response.text)
        assert response.json()["error"]["message"] == message
    assert _jobs(db_session) == before_jobs and len(fake_llm.calls) == before_calls


def test_a_readable_pdf_still_uploads(client: TestClient, db_session: Session, real_pdf_checks):
    real = Path(backend_dir).parent / "test_qp" / "MTT1_25_A.pdf"
    if not real.exists():
        pytest.skip("test_qp/MTT1_25_A.pdf is not here")
    cls = make_class(db_session)
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_PLAIN):
        response = client.post(f"{API}/classes/{cls.id}/course-policy", files=_files(real.read_bytes()))
        assert response.status_code == 202, response.text
        run_worker()


# ══════════════════════════════════════════════════════════════════════════════
# In the worker: the same check before any LLM call
# ══════════════════════════════════════════════════════════════════════════════

def test_worker_fails_a_job_without_text_before_the_llm(client: TestClient, db_session: Session, fake_llm,
                                                       real_pdf_checks):
    cls = make_class(db_session)
    # Queued past the upload check (as a job queued before M3.6 would be)
    with patch("services.upload_security.require_readable_pdf", lambda content: None):
        response = client.post(f"{API}/classes/{cls.id}/course-policy", files=_files(SCANNED))
    assert response.status_code == 202, response.text
    run_worker()
    job = client.get(f"{API}/jobs/{response.json()['job_id']}").json()
    assert job["status"] == "failed" and job["error"] == NO_TEXT
    assert fake_llm.calls == []


def test_the_pipelines_never_ask_the_llm_about_empty_text(fake_llm):
    from modules.cp.cp_service import process_cp
    from modules.qp.qp_service import process_qp
    from services.errors import ParsingFailureError

    with patch("modules.cp.cp_service.extract_cp", return_value={"raw_text": "  \n ", "pages": [], "tables": []}):
        with pytest.raises(ParsingFailureError, match="no readable text"):
            process_cp(b"x", "cp.pdf")
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": ""}):
        with pytest.raises(ParsingFailureError, match="no readable text"):
            process_qp(b"x", "qp.pdf")
    assert fake_llm.calls == []


# ══════════════════════════════════════════════════════════════════════════════
# Duplicate codes (B-25)
# ══════════════════════════════════════════════════════════════════════════════

DUPLICATES = {
    "metadata": {"course_name": "Duplicates", "course_code": "CS999", "academic_year": "2026-27"},
    "course_outcomes": [
        {"id": "CO1", "description": "First outcome"},
        {"id": "CO2", "description": "Second outcome, kept"},
        {"id": "CO-2", "description": "Second outcome again, dropped"},
    ],
    "program_outcomes": [
        {"id": "PO1", "description": "Knowledge"},
        {"id": "PO2", "description": "Analysis"},
        {"id": "PO3", "description": "Design, kept"},
        {"id": "PO 3", "description": "Design again, dropped"},
    ],
    "program_specific_outcomes": [],
    "co_po_mapping": {"CO1": {"PO-3": 3, "PO1": 2}, "CO-2": {"PO3": 2}, "CO2": {"PO 3": 1}},
    "assessment_scheme": [{"assessment_type": "Quiz", "weightage": "10 marks", "rules": ""}],
}


def test_duplicate_codes_keep_the_first(client: TestClient, db_session: Session, fake_llm):
    fake_llm.cp_fixture = DUPLICATES
    cls = make_class(db_session)
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_PLAIN):
        response = client.post(f"{API}/classes/{cls.id}/course-policy", files=_files(b"%PDF-1.4 fake"))
        assert response.status_code == 202, response.text
        run_worker()
    job = client.get(f"{API}/jobs/{response.json()['job_id']}").json()
    assert job["status"] == "succeeded", job
    policy_id = job["result"]["course_policy_id"]

    cos = db_session.scalars(select(CourseOutcome).where(CourseOutcome.course_policy_id == policy_id)
                             .order_by(CourseOutcome.display_order)).all()
    assert [(c.code, c.description) for c in cos] == [("CO1", "First outcome"), ("CO2", "Second outcome, kept")]
    assert cos[1].provenance["duplicates_dropped"] == [{"id": "CO-2", "description": "Second outcome again, dropped"}]
    pos = db_session.scalars(select(ProgramOutcome).where(ProgramOutcome.course_policy_id == policy_id)
                             .order_by(ProgramOutcome.display_order)).all()
    assert [p.code for p in pos] == ["PO1", "PO2", "PO3"]
    assert pos[2].provenance["duplicates_dropped"] == [{"id": "PO 3", "description": "Design again, dropped"}]

    # Mapping cells on a dropped or differently written code go to the kept one; one cell per pair
    code_of = {c.id: c.code for c in cos} | {p.id: p.code for p in pos}
    cells = sorted((code_of[m.co_id], code_of[m.po_id], m.strength) for m in db_session.scalars(
        select(COPOMapping).where(COPOMapping.course_policy_id == policy_id)))
    assert cells == [("CO1", "PO1", 2), ("CO1", "PO3", 3), ("CO2", "PO3", 2)]

    warnings = client.get(f"{API}/course-policies/{policy_id}/validate").json()["warnings"]
    assert [(w["message"], w["ref"]["kind"]) for w in warnings if w["code"] == "DUPLICATE_CODE"] == [
        ("CO2 appears twice in the course policy; the first one was kept. Check the COs step.", "course_outcome"),
        ("PO3 appears twice in the course policy; the first one was kept. Check the POs & PSOs step.", "program_outcome"),
    ]
    assert db_session.get(CoursePolicy, policy_id).raw_extraction["duplicate_outcome_codes"][0]["code"] == "CO2"
