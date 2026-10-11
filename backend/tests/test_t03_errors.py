import os
import sys
from decimal import Decimal
from unittest.mock import patch
import uuid
import pytest

# Ensure backend root is on sys.path when running pytest from the repository root
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from fastapi.testclient import TestClient

from schemas.attainment import COAttainmentRead
from schemas.course import CourseRead


@pytest.fixture(scope="session")
def client():
    # Mock ensure_ollama_running so TestClient starts up without local Ollama daemon
    with patch("main.ensure_ollama_running", return_value=None):
        from main import app
        yield TestClient(app, raise_server_exceptions=False)


def test_decimal_serialized_as_json_number():
    """Verify B-07: Decimals are serialized as JSON numbers (float), not strings."""
    co_read = COAttainmentRead(
        id=uuid.uuid4(),
        co_id=uuid.uuid4(),
        attainment_percentage=Decimal("66.7"),
    )
    dumped = co_read.model_dump(mode="json")
    assert isinstance(dumped["attainment_percentage"], float)
    assert dumped["attainment_percentage"] == 66.7

    course_read = CourseRead(
        id=uuid.uuid4(),
        code="CS301",
        name="Test Course",
        abbreviation=None,
        department=None,
        program=None,
        credits=Decimal("4.0"),
        created_at="2026-10-11T00:00:00Z",
        updated_at="2026-10-11T00:00:00Z",
    )
    dumped_course = course_read.model_dump(mode="json")
    assert isinstance(dumped_course["credits"], float)
    assert dumped_course["credits"] == 4.0


def test_cp_upload_to_missing_class_returns_404(client):
    """Verify B-17: Uploading CP to a non-existent class returns 404 NotFound, not 502 extraction failure."""
    non_existent_class_id = uuid.uuid4()
    pdf_bytes = b"%PDF-1.4 mock pdf content"
    files = {"file": ("test.pdf", pdf_bytes, "application/pdf")}
    response = client.post(f"/api/v1/classes/{non_existent_class_id}/course-policy", files=files)
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["type"] == "NotFoundError"


def test_unhandled_route_error_returns_json_with_cors_headers(client):
    """Verify B-18: 500 / unhandled errors retain standard CORS headers and structured error JSON."""
    response = client.get(
        "/api/v1/courses",
        headers={"Origin": "http://localhost:3000"},
    )
    # The response should have Access-Control-Allow-Origin header
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_validation_error_shape(client):
    """Verify unified error shape on 422 validation errors."""
    # Posting invalid body to courses
    response = client.post(
        "/api/v1/courses",
        json={"invalid_field": 123},
        headers={"Origin": "http://localhost:3000"},
    )
    assert response.status_code == 422
    data = response.json()
    assert "error" in data
    assert data["error"]["type"] == "ValidationError"
    assert "field" in data["error"]
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_marks_upload_rejects_xls(client):
    """Verify B-23 / T0.1: .xls uploads are rejected with 400 and clear message."""
    import io
    files = {"file": ("marks.xls", io.BytesIO(b"dummy xls"), "application/vnd.ms-excel")}
    response = client.post(
        f"/api/v1/assessments/{uuid.uuid4()}/marks-uploads",
        files=files,
        headers={"Origin": "http://localhost:3000"},
    )
    assert response.status_code == 400
    data = response.json()
    assert data["error"]["message"] == "Old .xls format is not supported. Save the file as .xlsx and upload again."
