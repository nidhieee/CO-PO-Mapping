"""Tests for Task T5.1 (Phase 5): upload hardening.

Fixes S-04 (rate limits & concurrency caps) and S-05 (file signatures,
zip bomb & uncompressed size caps for .xlsx, PDF page caps, filename
sanitisation, time limits).
"""

import concurrent.futures
import io
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import config
from models import Assessment, Class, Course, CoursePolicy, Job, Question, User
from models.job import KIND_CP_EXTRACT, KIND_QP_EXTRACT, STATUS_QUEUED, STATUS_RUNNING
from services import upload_security
from services.upload_security import sanitize_filename
from tests.conftest import make_assessment, make_class, make_course
from worker import runner

API = "/api/v1"


def _make_pdf(page_count: int = 1) -> bytes:
    """Builds a well-formed PDF with `page_count` pages in memory."""
    lines = [b"%PDF-1.4", b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj"]
    kids = " ".join(f"{i + 3} 0 R" for i in range(page_count))
    lines.append(f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {page_count} >> endobj".encode())
    for i in range(page_count):
        lines.append(f"{i + 3} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj".encode())
    lines.extend([b"xref", f"0 {page_count + 3}".encode(), b"0000000000 65535 f "])
    for i in range(page_count + 2):
        lines.append(f"{10 + i * 50:010d} 00000 n ".encode())
    lines.extend([f"trailer << /Size {page_count + 3} /Root 1 0 R >>".encode(), b"startxref", b"500", b"%%EOF"])
    return b"\n".join(lines)


def _make_xlsx(extra_entries: dict[str, bytes] | None = None, compress_type: int = zipfile.ZIP_DEFLATED) -> bytes:
    """Builds a minimal valid .xlsx zip in memory."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compress_type) as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
        if extra_entries:
            for name, data in extra_entries.items():
                zf.writestr(name, data)
    return buf.getvalue()


def _session_factory(db: Session):
    from contextlib import contextmanager

    @contextmanager
    def factory():
        try:
            yield db
        except BaseException:
            db.rollback()
            raise

    return factory


# ── 1. Wrong signatures ──────────────────────────────────────────────────────

def test_wrong_signature_pdf_renamed_xlsx_rejected_with_415(
    client: TestClient, db_session: Session, default_user: User,
):
    """A PDF file renamed to .xlsx uploaded to marks is rejected (415)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    cp = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALIDATED", review_status="APPROVED")
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(
        db_session, class_id=cls.id, qp_review_status="APPROVED",
    )
    pdf_bytes = _make_pdf(1)

    response = client.post(
        f"{API}/assessments/{assessment.id}/marks-uploads",
        files={"file": ("marks.xlsx", io.BytesIO(pdf_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 415
    assert response.json()["error"]["message"] == "Only .xlsx files are accepted."


def test_wrong_signature_xlsx_renamed_pdf_cp_rejected_with_415(
    client: TestClient, db_session: Session, default_user: User,
):
    """An .xlsx file renamed to .pdf uploaded to course-policy is rejected (415)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    xlsx_bytes = _make_xlsx()

    response = client.post(
        f"{API}/classes/{cls.id}/course-policy",
        files={"file": ("policy.pdf", io.BytesIO(xlsx_bytes), "application/pdf")},
    )
    assert response.status_code == 415
    assert response.json()["error"]["message"] == "Only PDF files are accepted."


def test_wrong_signature_xlsx_renamed_pdf_qp_rejected_with_415(
    client: TestClient, db_session: Session, default_user: User,
):
    """An .xlsx file renamed to .pdf uploaded to question paper is rejected (415)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    cp = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALIDATED", review_status="APPROVED")
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id)
    xlsx_bytes = _make_xlsx()

    response = client.post(
        f"{API}/assessments/{assessment.id}/questions?course_policy_id={cp.id}",
        files={"file": ("qp.pdf", io.BytesIO(xlsx_bytes), "application/pdf")},
    )
    assert response.status_code == 415
    assert response.json()["error"]["message"] == "Only PDF files are accepted."


def test_wrong_signature_corrupt_zip_missing_workbook_rejected_with_415(
    client: TestClient, db_session: Session, default_user: User,
):
    """A zip file without xl/workbook.xml uploaded to marks is rejected (415)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    cp = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALIDATED", review_status="APPROVED")
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, qp_review_status="APPROVED")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("some_file.txt", "hello")
    corrupt_zip = buf.getvalue()

    response = client.post(
        f"{API}/assessments/{assessment.id}/marks-uploads",
        files={"file": ("marks.xlsx", io.BytesIO(corrupt_zip), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 415
    assert response.json()["error"]["message"] == "Only .xlsx files are accepted."


# ── 2. Size caps & zip bombs ─────────────────────────────────────────────────

def test_oversized_uncompressed_xlsx_rejected_with_413(
    client: TestClient, db_session: Session, default_user: User, monkeypatch,
):
    """An .xlsx with uncompressed size exceeding MAX_XLSX_UNCOMPRESSED_MB is rejected (413)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    cp = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALIDATED", review_status="APPROVED")
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, qp_review_status="APPROVED")

    # Set limit to 1 MB for testing
    monkeypatch.setattr(config, "get_max_xlsx_uncompressed_mb", lambda: 1)
    # 1.5 MB uncompressed entry stored without compression (ratio 1:1, but > 1 MB)
    payload = _make_xlsx({"large.txt": b"A" * (1500 * 1024)}, compress_type=zipfile.ZIP_STORED)

    response = client.post(
        f"{API}/assessments/{assessment.id}/marks-uploads",
        files={"file": ("marks.xlsx", io.BytesIO(payload), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 413
    assert "Uncompressed spreadsheet exceeds the 1MB limit." in response.json()["error"]["message"]


def test_zip_bomb_ratio_xlsx_rejected_with_413(
    client: TestClient, db_session: Session, default_user: User,
):
    """An .xlsx with a compression ratio > 100:1 is rejected (413)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    cp = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALIDATED", review_status="APPROVED")
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, qp_review_status="APPROVED")

    # 500 KB of zeroes compresses to < 600 bytes (ratio > 800:1)
    bomb = _make_xlsx({"bomb.xml": b"0" * (500 * 1024)})

    response = client.post(
        f"{API}/assessments/{assessment.id}/marks-uploads",
        files={"file": ("marks.xlsx", io.BytesIO(bomb), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 413
    assert "compression ratio exceeds" in response.json()["error"]["message"]


def test_zip_too_many_entries_xlsx_rejected_with_413(
    client: TestClient, db_session: Session, default_user: User,
):
    """An .xlsx with > 1000 entries is rejected (413)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    cp = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALIDATED", review_status="APPROVED")
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, qp_review_status="APPROVED")

    entries = {f"file_{i}.txt": b"x" for i in range(1001)}
    payload = _make_xlsx(entries)

    response = client.post(
        f"{API}/assessments/{assessment.id}/marks-uploads",
        files={"file": ("marks.xlsx", io.BytesIO(payload), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 413
    assert "Spreadsheet has too many entries" in response.json()["error"]["message"]


def test_pdf_over_page_cap_rejected_with_413(
    client: TestClient, db_session: Session, default_user: User, monkeypatch,
):
    """A PDF with pages > MAX_PDF_PAGES is rejected (413)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)

    # Set limit to 2 pages for testing
    monkeypatch.setattr(config, "get_max_pdf_pages", lambda: 2)
    pdf_bytes = _make_pdf(3)

    response = client.post(
        f"{API}/classes/{cls.id}/course-policy",
        files={"file": ("cp.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert response.status_code == 413
    assert "PDF exceeds the 2 page limit." in response.json()["error"]["message"]


# ── 3. Time limits ───────────────────────────────────────────────────────────

def test_job_running_longer_than_timeout_is_failed(
    db_session: Session, default_user: User, monkeypatch,
):
    """A job running longer than JOB_TIMEOUT_MINUTES is marked failed by the worker."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)

    # 5-minute timeout
    monkeypatch.setattr(config, "get_job_timeout_minutes", lambda: 5)

    now = datetime.now(timezone.utc)
    started_long_ago = now - timedelta(minutes=10)

    job = Job(
        id=uuid.uuid4(), kind=KIND_CP_EXTRACT, status=STATUS_RUNNING,
        owner_id=default_user.id, class_id=cls.id, replace=True,
        original_filename="policy.pdf", steps_total=7, step_index=1,
        attempts=1, started_at=started_long_ago, heartbeat_at=now,
    )
    db_session.add(job)
    db_session.commit()

    # Worker checks stale and timed out jobs
    runner.requeue_stale_jobs(_session_factory(db_session))

    db_session.expire_all()
    reloaded = db_session.get(Job, job.id)
    assert reloaded.status == "failed"
    assert reloaded.error == "Extraction took too long. Try again or enter it manually."


def test_marks_parse_timeout_returns_422(
    client: TestClient, db_session: Session, default_user: User, monkeypatch,
):
    """Marks parsing exceeding MARKS_PARSE_TIMEOUT_SECONDS returns 422."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    cp = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALIDATED", review_status="APPROVED")
    db_session.add(cp)
    db_session.flush()

    assessment = make_assessment(db_session, class_id=cls.id, qp_review_status="APPROVED")
    xlsx_bytes = _make_xlsx()

    # Reading the template runs out of time (simulated: nothing sleeps)
    def _times_out(content):
        raise concurrent.futures.TimeoutError()

    monkeypatch.setattr("modules.marks.marks_template.read_template", _times_out)

    response = client.post(
        f"{API}/assessments/{assessment.id}/marks-uploads",
        files={"file": ("marks.xlsx", io.BytesIO(xlsx_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 422
    assert "took longer than 60 seconds" in response.json()["error"]["message"]


# ── 4. Filename sanitising ───────────────────────────────────────────────────

def test_filename_sanitising_strips_paths_and_control_chars():
    """sanitize_filename removes directory traversals, control characters, and caps length."""
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\Windows\\System32\\cmd.exe") == "cmd.exe"
    assert sanitize_filename("foo/bar/baz.pdf") == "baz.pdf"
    assert sanitize_filename("test\x00\x08\x1f\x7fname.pdf") == "testname.pdf"

    long_name = "A" * 250 + ".pdf"
    sanitized = sanitize_filename(long_name, max_length=200)
    assert len(sanitized) == 200
    assert sanitize_filename("") == "uploaded_file"
    assert sanitize_filename(None) == "uploaded_file"


def test_upload_filename_is_sanitised_and_stored_for_display(
    client: TestClient, db_session: Session, default_user: User,
):
    """Original filename with path traversal is sanitised when queuing CP."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    pdf_bytes = _make_pdf(1)

    response = client.post(
        f"{API}/classes/{cls.id}/course-policy",
        files={"file": ("../../evil\x00_syllabus.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]

    job = db_session.get(Job, uuid.UUID(job_id))
    assert job is not None
    # Path components and control chars removed
    assert job.original_filename == "evil_syllabus.pdf"
    # Temp file on disk uses job UUID, never the original name
    assert Path(job.temp_file_path).name == f"{job_id}.pdf"


# ── 5. Rate limits (429) ─────────────────────────────────────────────────────

def test_rate_limit_uploads_per_minute(
    client: TestClient, db_session: Session, default_user: User, monkeypatch,
):
    """Uploading more than UPLOADS_PER_MINUTE within a minute returns 429."""
    course = make_course(db_session, owner_id=default_user.id)
    cls = make_class(db_session, course_id=course.id)
    pdf_bytes = _make_pdf(1)

    monkeypatch.setattr(config, "get_uploads_per_minute", lambda: 3)
    upload_security.reset_rate_limits()

    # 3 allowed uploads
    for _ in range(3):
        # We can send an invalid file or valid file — rate limit check runs first
        resp = client.post(
            f"{API}/classes/{cls.id}/course-policy",
            files={"file": ("cp.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        )
        assert resp.status_code in (202, 409)

    # 4th upload triggers rate limit
    blocked = client.post(
        f"{API}/classes/{cls.id}/course-policy",
        files={"file": ("cp.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["message"] == "Too many uploads, please wait a minute."


def test_rate_limit_max_active_jobs_per_user(
    client: TestClient, db_session: Session, default_user: User, monkeypatch,
):
    """Having MAX_ACTIVE_JOBS_PER_USER queued/running jobs refuses further uploads (429)."""
    course = make_course(db_session, owner_id=default_user.id)
    cls1 = make_class(db_session, course_id=course.id, class_name="Class 1")
    cls2 = make_class(db_session, course_id=course.id, class_name="Class 2")
    cls3 = make_class(db_session, course_id=course.id, class_name="Class 3")
    cls4 = make_class(db_session, course_id=course.id, class_name="Class 4")

    monkeypatch.setattr(config, "get_max_active_jobs_per_user", lambda: 3)

    # Create 3 queued jobs for this user
    for cls in (cls1, cls2, cls3):
        j = Job(
            id=uuid.uuid4(), kind=KIND_CP_EXTRACT, status=STATUS_QUEUED,
            owner_id=default_user.id, class_id=cls.id, replace=True,
            original_filename="cp.pdf", steps_total=7, step_index=0, attempts=0,
        )
        db_session.add(j)
    db_session.commit()

    pdf_bytes = _make_pdf(1)
    response = client.post(
        f"{API}/classes/{cls4.id}/course-policy",
        files={"file": ("cp.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert response.status_code == 429
    assert response.json()["error"]["message"] == "You already have 3 extractions running."
