"""M2.4b: no-paper card COs (NEW-21), marks check text / COs / attempted
counts (NEW-22), honest database errors and the startup schema check
(NEW-23), and the optional-group hint on the QP total-marks warning."""

import logging
import os
import sys
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app  # noqa: E402
from services import db_errors  # noqa: E402
from services.errors import DATABASE_UNAVAILABLE_MESSAGE  # noqa: E402
from tests.conftest import fill_template, make_class, set_review  # noqa: E402
from tests.test_m23c_order_attempts import ATTEMPTING, ROWS  # noqa: E402
from tests.test_m24_co_map import TABLE_Y, _upload_cp  # noqa: E402
from tests.test_t32_marks_template import _download, _post, ws  # noqa: E402, F401
from worker.runner import user_safe_error  # noqa: E402

API = "/api/v1"


def _card(client: TestClient, class_id, name: str) -> dict:
    return next(a for a in client.get(f"{API}/classes/{class_id}/assessments").json() if a["name"] == name)


# ══════════════════════════════════════════════════════════════════════════════
# NEW-21: where a no-paper card's COs come from
# ══════════════════════════════════════════════════════════════════════════════

def test_card_cos_from_the_table_all_or_the_card(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_Y)["course_policy"]
    mini = _card(client, cls.id, "Mini Project")
    assert (mini["co_codes"], mini["co_source"]) == (["CO1"], "table")
    # A question-paper card has no source
    assert _card(client, cls.id, "Class Test 1")["co_source"] is None

    co2 = next(c["id"] for c in policy["course_outcomes"] if c["code"] == "CO2")
    assert client.patch(f"{API}/assessments/{mini['id']}", json={"co_ids": [co2]}).status_code == 200
    assert _card(client, cls.id, "Mini Project")["co_source"] == "card"


def test_card_without_a_table_row_tests_all_cos(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    _upload_cp(client, cls.id)
    mini = _card(client, cls.id, "Mini Project")
    assert (mini["co_codes"], mini["co_source"]) == (["CO1", "CO2"], "all")


# ══════════════════════════════════════════════════════════════════════════════
# NEW-22: the marks preview
# ══════════════════════════════════════════════════════════════════════════════

def test_preview_attempted_counts_follow_the_attempt_rule(client: TestClient, ws):  # noqa: F811
    preview = _post(client, ws.aid, fill_template(_download(client, ws.aid), ROWS), dry_run=True)
    assert preview.status_code == 200, preview.text
    body = preview.json()["validation"]
    assert {q["label"]: q["attempted"] for q in body["questions"]} == ATTEMPTING
    assert body["marks_only"] is False


def test_no_paper_preview_lists_the_card_cos_and_counts_blank_as_zero(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    _upload_cp(client, cls.id, TABLE_Y)
    set_review(db_session, class_id=cls.id, cp=True)
    mini = _card(client, cls.id, "Mini Project")
    rows = [["60001", "1", "Asha", 10], ["60002", "2", "Bala", None], ["60003", "3", "Chen", "AB"]]
    preview = _post(client, mini["id"], fill_template(_download(client, mini["id"]), rows), dry_run=True)
    assert preview.status_code == 200, preview.text
    body = preview.json()["validation"]
    assert body["marks_only"] is True
    assert [(q["label"], q["co"], q["attempted"], q["absent"]) for q in body["questions"]] == [("Marks", "CO1", 2, 1)]


# ══════════════════════════════════════════════════════════════════════════════
# NEW-23: database errors
# ══════════════════════════════════════════════════════════════════════════════

class _Orig(Exception):
    def __init__(self, sqlstate: str):
        super().__init__("column course_policies.assessment_co_map does not exist")
        self.sqlstate = sqlstate


def _raising(exc: Exception):
    def route():
        raise exc
    return route


def _call(client: TestClient, exc: Exception):
    path = "/__test_db_error"
    app.add_api_route(path, _raising(exc), methods=["GET"])
    try:
        return client.get(path)
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != path]


def test_undefined_column_is_a_500_with_the_schema_log_line(client: TestClient, caplog):
    exc = sa_exc.ProgrammingError("SELECT secret_sql", {}, _Orig("42703"))
    with caplog.at_level(logging.ERROR):
        response = _call(client, exc)
    assert response.status_code == 500
    assert response.json()["error"]["message"] == "Server error"
    assert "secret_sql" not in response.text and "does not exist" not in response.text
    assert db_errors.SCHEMA_BEHIND_MESSAGE in caplog.text


def test_connection_error_is_503_and_other_errors_are_generic_500(client: TestClient):
    unavailable = _call(client, sa_exc.OperationalError("SELECT 1", {}, Exception("connection refused")))
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["message"] == DATABASE_UNAVAILABLE_MESSAGE
    other = _call(client, sa_exc.ProgrammingError("SELECT 1", {}, _Orig("42601")))
    assert other.status_code == 500 and other.json()["error"]["message"] == "An unexpected error occurred."
    assert "SELECT" not in other.text


def test_worker_messages(caplog):
    schema = sa_exc.ProgrammingError("SELECT 1", {}, _Orig("42P01"))
    with caplog.at_level(logging.ERROR):
        assert user_safe_error("cp_extract", schema) == "Server error"
    assert db_errors.SCHEMA_BEHIND_MESSAGE in caplog.text
    assert user_safe_error("cp_extract", sa_exc.OperationalError("x", {}, Exception())) == DATABASE_UNAVAILABLE_MESSAGE


def test_startup_check_warns_only_when_behind(monkeypatch, caplog):
    log = logging.getLogger("schema-check-test")
    monkeypatch.setattr(db_errors, "head_revision", lambda: "b")
    monkeypatch.setattr(db_errors, "_known_revisions", lambda: {"a", "b"})

    monkeypatch.setattr(db_errors, "database_revision", lambda url, timeout: "a")
    with caplog.at_level(logging.WARNING):
        assert db_errors.check_schema_version(log, url="unused") is True
    assert "python -m alembic upgrade head" in caplog.text
    caplog.clear()

    monkeypatch.setattr(db_errors, "database_revision", lambda url, timeout: "b")
    with caplog.at_level(logging.WARNING):
        assert db_errors.check_schema_version(log, url="unused") is False
    assert caplog.text == ""

    def unreachable(url, timeout):
        raise sa_exc.OperationalError("connect", {}, Exception("timeout"))
    monkeypatch.setattr(db_errors, "database_revision", unreachable)
    with caplog.at_level(logging.WARNING):
        assert db_errors.check_schema_version(log, url="unused") is False
    assert caplog.text == ""


def test_startup_check_is_silent_and_quick_when_the_database_is_unreachable(caplog):
    with caplog.at_level(logging.WARNING):
        assert db_errors.check_schema_version(
            logging.getLogger("schema-check-test"), url="postgresql+psycopg://nobody@127.0.0.1:1/none",
        ) is False
    assert caplog.text == ""


# ══════════════════════════════════════════════════════════════════════════════
# Hint: optional questions on a paper above its max
# ══════════════════════════════════════════════════════════════════════════════

def _total_warning(client: TestClient, aid) -> str:
    report = client.get(f"{API}/assessments/{aid}/questions/validate").json()
    return next(w["message"] for w in report["warnings"] if w["code"] == "TOTAL_MARKS_MISMATCH")


def test_total_marks_hint_only_without_a_group(client: TestClient, db_session: Session, ws):  # noqa: F811
    # The T3.2 paper adds up to 15 (Q1 + best 2 of Q2–Q4); out of 10 it is above the max
    ws.assessment.total_marks = Decimal(10)
    ws.assessment.qp_review_status = "DRAFT"
    db_session.commit()
    hint = " If some questions are optional, add a group in this step."
    assert not _total_warning(client, ws.aid).endswith(hint)        # it has a group

    group_id = client.get(f"{API}/assessments/{ws.aid}/question-groups").json()[0]["id"]
    assert client.delete(f"{API}/assessments/{ws.aid}/question-groups/{group_id}").status_code in (200, 204)
    assert _total_warning(client, ws.aid).endswith(hint)            # no group, above the max

    ws.assessment.total_marks = Decimal(100)                       # below the max: no hint
    db_session.commit()
    assert not _total_warning(client, ws.aid).endswith(hint)
