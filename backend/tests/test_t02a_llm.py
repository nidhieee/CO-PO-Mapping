"""T0.2a — the backend starts without Ollama, never launches it, reports
its state on /health/llm, and extraction answers 503 when it is unusable."""

import io
import os
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import requests
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import main
from models import Assessment, CourseOutcome, CoursePolicy, Question
from services import llm_health
from tests.conftest import auth_headers, make_assessment, make_class

NOT_RUNNING = "AI service is not running. Start Ollama (ollama serve) and try again."
MODEL = llm_health.MODEL_NAME
MODEL_MISSING = (
    f"Model {MODEL} not found in Ollama. Check OLLAMA_MODELS or run: ollama pull {MODEL}."
)


def _ollama_down():
    raise requests.ConnectionError("connection refused")


@pytest.fixture
def ollama_down(monkeypatch):
    monkeypatch.setattr(llm_health, "_fetch_tags", _ollama_down)


@pytest.fixture
def model_missing(monkeypatch):
    monkeypatch.setattr(llm_health, "_fetch_tags", lambda: {"models": [{"name": "llama3:8b"}]})


def _pdf():
    return {"file": ("doc.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}


# ─── Startup ────────────────────────────────────────────────────────────────

def test_app_starts_with_ollama_down(ollama_down, db_session: Session, default_user):
    """Startup must not touch Ollama: entering the TestClient runs the app's
    startup, and ordinary endpoints answer while Ollama is unreachable."""
    with patch("requests.get", side_effect=AssertionError("startup must not call Ollama")), \
         patch("subprocess.Popen", side_effect=AssertionError("the backend must never spawn a process")):
        headers = auth_headers(default_user)
        with TestClient(main.app, raise_server_exceptions=False, headers=headers) as client:
            assert client.get("/health/db").status_code == 200
            assert client.get("/api/v1/dashboard/stats").status_code == 200


def test_backend_never_spawns_ollama():
    """No code path may launch Ollama (or any other process)."""
    assert not hasattr(main, "ensure_ollama_running")
    offenders = []
    for path in Path(backend_dir).rglob("*.py"):
        if any(part in {"tests", "__pycache__", "venv", ".venv"} for part in path.parts):
            continue
        source = path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"\bsubprocess\b|os\.system\(|os\.popen\(", source):
            offenders.append(str(path.relative_to(backend_dir)))
    assert offenders == []


# ─── GET /health/llm ────────────────────────────────────────────────────────

def test_health_llm_ok(client: TestClient):
    response = client.get("/health/llm")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model": MODEL, "model_found": True}


def test_health_llm_reports_unavailable_when_ollama_is_down(client: TestClient, ollama_down):
    response = client.get("/health/llm")
    assert response.status_code == 200
    assert response.json() == {"status": "unavailable", "model": MODEL, "model_found": False}


def test_health_llm_reports_missing_model(client: TestClient, model_missing):
    assert client.get("/health/llm").json() == {
        "status": "unavailable", "model": MODEL, "model_found": False,
    }


def test_health_check_uses_a_three_second_timeout(monkeypatch):
    seen = {}

    class _Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": f"{MODEL}"}]}

    def fake_get(url, timeout):
        seen.update(url=url, timeout=timeout)
        return _Response()

    monkeypatch.undo()  # drop conftest's _fetch_tags stub: exercise the real one
    with patch("services.llm_health.requests.get", fake_get):
        assert llm_health.check_llm()["status"] == "ok"
    assert seen["url"].endswith("/api/tags")
    assert seen["timeout"] == 3


def test_model_tag_variants_count_as_found(monkeypatch):
    base = MODEL.split(":")[0]
    assert llm_health._has_model({"models": [{"name": MODEL}]}, MODEL)
    assert llm_health._has_model({"models": [{"name": f"{base}:latest"}]}, base)
    assert not llm_health._has_model({"models": [{"name": "other:7b"}]}, MODEL)
    assert not llm_health._has_model({}, MODEL)


# ─── Extraction endpoints ───────────────────────────────────────────────────

def test_cp_upload_returns_503_and_saves_nothing_when_ollama_is_down(
    client: TestClient, db_session: Session, ollama_down
):
    cls = make_class(db_session, class_name="T02a CP Down", setup_status="draft")
    existing = make_assessment(db_session, class_id=cls.id, name="Existing Assessment")

    with patch("services.course_policy_service.process_cp") as process_cp:
        response = client.post(f"/api/v1/classes/{cls.id}/course-policy", files=_pdf())

    assert response.status_code == 503, response.text
    assert response.json()["error"] == {"type": "LLMUnavailableError", "message": NOT_RUNNING}
    process_cp.assert_not_called()

    # Nothing saved, nothing wiped, class still a draft
    db_session.refresh(cls)
    assert cls.setup_status == "draft"
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 0
    assert db_session.get(Assessment, existing.id) is not None


def test_cp_upload_returns_503_when_the_model_is_missing(
    client: TestClient, db_session: Session, model_missing
):
    cls = make_class(db_session, class_name="T02a CP No Model")
    response = client.post(f"/api/v1/classes/{cls.id}/course-policy", files=_pdf())

    assert response.status_code == 503, response.text
    assert response.json()["error"]["message"] == MODEL_MISSING
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 0


def _class_with_policy(db: Session, name: str):
    cls = make_class(db, class_name=name)
    policy = CoursePolicy(class_id=cls.id, academic_year=cls.academic_year, status="VALID", review_status="APPROVED")
    db.add(policy)
    db.flush()
    db.add(CourseOutcome(course_policy_id=policy.id, class_id=cls.id, code="CO1", description="Outcome"))
    assessment = make_assessment(db, class_id=cls.id, name="MT-1")
    db.flush()
    return policy, assessment


@pytest.mark.parametrize(
    "tags, message",
    [(_ollama_down, NOT_RUNNING), (lambda: {"models": []}, MODEL_MISSING)],
    ids=["ollama-down", "model-missing"],
)
def test_qp_upload_returns_503_and_saves_nothing(
    client: TestClient, db_session: Session, monkeypatch, tags, message
):
    monkeypatch.setattr(llm_health, "_fetch_tags", tags)
    policy, assessment = _class_with_policy(db_session, "T02a QP")

    with patch("services.question_service.process_qp") as process_qp:
        response = client.post(
            f"/api/v1/assessments/{assessment.id}/questions",
            params={"course_policy_id": str(policy.id)}, files=_pdf(),
        )

    assert response.status_code == 503, response.text
    assert response.json()["error"] == {"type": "LLMUnavailableError", "message": message}
    process_qp.assert_not_called()
    assert db_session.query(Question).filter(Question.assessment_id == assessment.id).count() == 0


def test_missing_class_is_still_404_when_ollama_is_down(client: TestClient, ollama_down):
    """The Ollama check runs right before extraction, after the request is validated."""
    response = client.post(
        "/api/v1/classes/00000000-0000-0000-0000-000000000000/course-policy", files=_pdf()
    )
    assert response.status_code == 404
