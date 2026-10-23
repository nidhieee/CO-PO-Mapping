"""M2.7a (NEW-25): the class report download.

The frontend downloaded the class workbook from a relative URL, so the
browser asked the Next.js server (404 page) instead of the backend. The fix
is in the frontend (every download through apiClient.apiDownload: the API
base URL and the token); these tests pin the backend side it relies on:
GET /api/v1/classes/{id}/report/download answers the latest workbook as an
.xlsx attachment with a file name, owner / admin only.
"""

import io
import os
import sys

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from services import class_report_service, report_service  # noqa: E402
from tests.conftest import make_user  # noqa: E402
from tests.test_m23c_order_attempts import ROWS, _generate, _upload  # noqa: E402
from tests.test_t32_marks_template import ws  # noqa: E402, F401

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture(autouse=True)
def reports_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(report_service, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(class_report_service, "OUTPUT_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def calculated(client: TestClient, db_session: Session, ws):  # noqa: F811
    _generate(client, ws.aid, _upload(client, db_session, ws.aid, ROWS))
    return ws


def _url(ws_) -> str:
    return f"{API}/classes/{ws_.cls.id}/report/download"


def test_download_before_generating_is_a_json_404(client: TestClient, calculated):
    response = client.get(_url(calculated))
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert "has not been generated yet" in response.json()["error"]["message"]


def test_generate_then_download(client: TestClient, calculated):
    assert client.post(f"{API}/classes/{calculated.cls.id}/report").status_code == 201
    response = client.get(_url(calculated))
    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;") and 'filename="Class_Attainment_B.Tech_CE.xlsx"' in disposition
    wb = openpyxl.load_workbook(io.BytesIO(response.content))
    assert "Course Details" in wb.sheetnames and "MT 1(Details & Grades)" in wb.sheetnames

    # Regenerated: the download still answers, with the new file
    assert client.post(f"{API}/classes/{calculated.cls.id}/report").status_code == 201
    again = client.get(_url(calculated))
    assert again.status_code == 200 and again.headers["content-type"] == XLSX
    openpyxl.load_workbook(io.BytesIO(again.content))


def test_other_faculty_get_404_and_no_token_gets_401(client: TestClient, client_for, db_session: Session, calculated):
    assert client.post(f"{API}/classes/{calculated.cls.id}/report").status_code == 201
    stranger = client_for(make_user(db_session, full_name="Other Teacher"))
    assert stranger.get(_url(calculated)).status_code == 404
    assert client_for(None).get(_url(calculated)).status_code == 401


def test_the_browser_may_read_the_file_name():
    """The frontend (another origin) reads Content-Disposition for the file name."""
    from main import app

    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    assert "Content-Disposition" in cors.kwargs["expose_headers"]
