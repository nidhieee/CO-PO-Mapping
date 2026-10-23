"""M2.6: the end-to-end attainment check (scripts/verify_attainment.py) and
NEW-24 (a missing migration seen through any ProgrammingError; the worker
loop without a traceback flood).

The class: the T3.2 paper (blanks, AB, an absent student, optional group
Q2–Q4, Q4 tagged CO1 and CO2) calculated, a marks-only Mini Project, and a
TEE card that never counts.
"""

import logging
import os
from datetime import timedelta
import sys
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc, select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import QuestionAttainment, QuestionCOMapping, Question  # noqa: E402
from scripts.verify_attainment import _num, exit_code, verify_class  # noqa: E402
from services import db_errors  # noqa: E402
from tests.conftest import make_assessment  # noqa: E402
from tests.test_m23c_order_attempts import ROWS, _generate, _upload  # noqa: E402
from tests.test_t32_marks_template import ws  # noqa: E402, F401
from worker import runner  # noqa: E402

API = "/api/v1"


def _class(client: TestClient, db_session: Session, ws_):
    q4 = db_session.scalar(select(Question).where(Question.assessment_id == ws_.assessment.id, Question.question_no == "Q4"))
    db_session.add(QuestionCOMapping(question_id=q4.id, co_id=ws_.cos["CO2"].id, class_id=ws_.cls.id))
    project = make_assessment(db_session, class_id=ws_.cls.id, name="Mini Project", type="Project", total_marks=20)
    tee = make_assessment(db_session, class_id=ws_.cls.id, name="Term End Examination (TEE)", type="Final Exam",
                          total_marks=100)
    # Cards made in one transaction share now(): an explicit order (NEW-27) — MT 1, then Mini Project
    db_session.refresh(ws_.assessment)
    project.created_at = ws_.assessment.created_at + timedelta(seconds=1)
    tee.created_at = ws_.assessment.created_at + timedelta(seconds=2)
    db_session.commit()
    mt1 = _generate(client, ws_.aid, _upload(client, db_session, ws_.aid, ROWS))
    pid = str(project.id)
    proj = _generate(client, pid, _upload(client, db_session, pid, [
        ["60001", "1", "Asha", 8], ["60002", "2", "Bala", None], ["60003", "3", "Chen", "AB"], ["60004", "4", "Devi", 15],
    ]))
    return mt1, proj


def test_verify_finds_no_difference(client: TestClient, db_session: Session, ws):  # noqa: F811
    _class(client, db_session, ws)
    result = verify_class(db_session, ws.cls.id)
    report = result.markdown()
    assert result.total > 30, report
    assert result.differences == 0, report
    assert exit_code(result) == 0
    assert report.rstrip().endswith(f"**{result.total} checks, 0 differences**")
    # Sections per calculated card and the class; the TEE has none
    assert sorted(s.title for s in result.sections) == ["Class", "MT 1", "Mini Project"]
    items = [c.item for s in result.sections for c in s.checks]
    assert "Q4 %" in items and "Class CO2 %" in items and "Mini Project weight" in items
    # Never a student: no SAP ID or name in the report
    for private in ("60001", "Asha", "Bala", "Chen", "Devi"):
        assert private not in report


def test_a_corrupted_stored_value_is_a_difference(client: TestClient, db_session: Session, ws):  # noqa: F811
    mt1, _ = _class(client, db_session, ws)
    row = db_session.scalars(
        select(QuestionAttainment).join(Question, Question.id == QuestionAttainment.question_id)
        .where(QuestionAttainment.calculation_id == mt1["id"], Question.question_no == "Q2")
    ).first()
    row.attainment_percentage = Decimal(row.attainment_percentage) + 5
    db_session.flush()
    result = verify_class(db_session, ws.cls.id, build_workbooks=False)
    diffs = [(s.title, c.item) for s in result.sections for c in s.checks if not c.ok]
    assert diffs == [("MT 1", "Q2 %")]
    assert exit_code(result) == 1
    assert "| Q2 % |" in result.markdown() and "DIFF" in result.markdown()


def test_an_old_engine_version_asks_for_a_regenerate(client: TestClient, db_session: Session, ws):  # noqa: F811
    from models import AttainmentCalculation

    mt1, _ = _class(client, db_session, ws)
    db_session.get(AttainmentCalculation, mt1["id"]).calculation_version = "v2-dld"
    db_session.flush()
    result = verify_class(db_session, ws.cls.id, build_workbooks=False)
    notes = [c.note for s in result.sections for c in s.checks if not c.ok]
    assert notes == ["regenerate MT 1"]


# ══════════════════════════════════════════════════════════════════════════════
# NEW-24
# ══════════════════════════════════════════════════════════════════════════════

class _WrongObjectType(Exception):
    sqlstate = "42809"   # wrong_object_type: "WITHIN GROUP is required for ordered-set aggregate mode"


def _wrong_object_type():
    return sa_exc.ProgrammingError("SELECT jobs.mode ...", {}, _WrongObjectType("WITHIN GROUP is required"))


def test_any_programming_error_while_behind_is_the_schema_message(client: TestClient, monkeypatch, caplog):
    from main import app

    db_errors.reset_schema_cache()
    monkeypatch.setattr(db_errors, "database_revision", lambda url, timeout: "a")
    monkeypatch.setattr(db_errors, "head_revision", lambda: "b")
    monkeypatch.setattr(db_errors, "_known_revisions", lambda: {"a", "b"})
    path = "/__test_wrong_object_type"

    def route():
        raise _wrong_object_type()

    app.add_api_route(path, route, methods=["GET"])
    try:
        with caplog.at_level(logging.ERROR):
            response = client.get(path)
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != path]
        db_errors.reset_schema_cache()
    assert response.status_code == 500 and response.json()["error"]["message"] == "Server error"
    assert db_errors.SCHEMA_BEHIND_MESSAGE in caplog.text
    assert "WITHIN GROUP" not in response.text


def test_schema_check_is_cached_for_a_minute(monkeypatch):
    db_errors.reset_schema_cache()
    calls = []
    monkeypatch.setattr(db_errors, "database_revision", lambda url, timeout: calls.append(1) or "b")
    monkeypatch.setattr(db_errors, "head_revision", lambda: "b")
    monkeypatch.setattr(db_errors, "_known_revisions", lambda: {"a", "b"})
    clock = iter([0, 30, 61, 61])  # a fresh check reads the clock once, a cached one once
    now = lambda: next(clock)  # noqa: E731
    assert db_errors.schema_behind_cached("x", now=now) is False
    assert db_errors.schema_behind_cached("x", now=now) is False   # 30 s later: cached
    assert db_errors.schema_behind_cached("x", now=now) is False   # 61 s: read again
    assert len(calls) == 2
    db_errors.reset_schema_cache()


def test_other_programming_errors_stay_generic_when_not_behind(monkeypatch):
    db_errors.reset_schema_cache()
    monkeypatch.setattr(db_errors, "schema_behind_cached", lambda *a, **k: False)
    assert db_errors.is_schema_error(_wrong_object_type()) is False


def test_worker_backs_off_and_logs_a_repeat_once(monkeypatch, caplog):
    monkeypatch.setattr(db_errors, "schema_behind_cached", lambda *a, **k: False)
    monkeypatch.setattr(runner, "remove_orphan_files", lambda: None)
    outcomes = iter([ValueError("boom\nsecond line")] * 6 + [None] + [ValueError("boom")])

    def next_job():
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(runner, "run_next_job", next_job)
    waits: list[float] = []
    with caplog.at_level(logging.ERROR, logger="attainx.worker"):
        runner.run_loop(sleep=waits.append, iterations=8)
    # 2, 4, 8, 16, 32, 60 … reset after a success, then 2 again
    assert waits == [2, 4, 8, 16, 32, 60, runner.POLL_SECONDS, 2]
    tracebacks = [r for r in caplog.records if r.exc_info]
    assert len(tracebacks) == 2   # the first of each run of errors
    repeats = [r.getMessage() for r in caplog.records if "repeated" in r.getMessage()]
    assert repeats[0] == "Worker error repeated (2 times): ValueError: boom"
    assert repeats[-1] == "Worker error repeated (6 times): ValueError: boom"


def test_worker_waits_a_minute_while_the_schema_is_behind(monkeypatch, caplog):
    monkeypatch.setattr(db_errors, "schema_behind_cached", lambda *a, **k: True)
    monkeypatch.setattr(runner, "remove_orphan_files", lambda: None)

    def next_job():
        raise _wrong_object_type()

    monkeypatch.setattr(runner, "run_next_job", next_job)
    waits: list[float] = []
    with caplog.at_level(logging.ERROR, logger="attainx.worker"):
        runner.run_loop(sleep=waits.append, iterations=3)
    assert waits == [60, 60, 60]
    assert all(db_errors.SCHEMA_BEHIND_MESSAGE in r.getMessage() for r in caplog.records)
    assert not any(r.exc_info for r in caplog.records)


def test_startup_check_runs_in_the_api_and_the_worker(monkeypatch, caplog):
    from main import app

    started = []
    monkeypatch.setattr(db_errors, "check_schema_version_in_background", lambda log: started.append(log.name))
    with TestClient(app):
        pass
    monkeypatch.setattr(runner, "run_loop", lambda **kwargs: None)
    runner.run_forever()
    assert started == ["attainx.api", "attainx.worker"]

    # And it logs when behind
    monkeypatch.setattr(db_errors, "database_revision", lambda url, timeout: "a")
    monkeypatch.setattr(db_errors, "head_revision", lambda: "b")
    monkeypatch.setattr(db_errors, "_known_revisions", lambda: {"a", "b"})
    with caplog.at_level(logging.WARNING):
        assert db_errors.check_schema_version(logging.getLogger("attainx.worker"), url="x") is True
    assert "python -m alembic upgrade head" in caplog.text


# ══════════════════════════════════════════════════════════════════════════════
# M2.6b: skipped checks, cards without a calculation, a partial class workbook
# ══════════════════════════════════════════════════════════════════════════════

def test_missing_pycel_is_skipped_with_the_install_hint(client: TestClient, db_session: Session, ws, monkeypatch):  # noqa: F811
    import scripts.verify_attainment as verify

    _class(client, db_session, ws)
    real_find_spec = verify.importlib.util.find_spec
    monkeypatch.setattr(verify.importlib.util, "find_spec",
                        lambda name, *a: None if name == "pycel" else real_find_spec(name, *a))
    result = verify_class(db_session, ws.cls.id)
    hint = "pycel not installed: run python -m pip install -r backend/requirements-dev.txt"
    skipped = [(s.title, c.item, c.note) for s in result.sections for c in s.checks if c.status == verify.SKIPPED]
    assert {item for _, item, _ in skipped} == {"Per-assessment report", "Class workbook"} and len(skipped) == 3
    assert all(note == hint for _, _, note in skipped)
    assert result.differences == 0 and exit_code(result) == 0
    report = result.markdown()
    assert f"SKIPPED — {hint}" in report and "Skipped (3):" in report


def test_an_uncalculated_card_is_listed_and_the_partial_workbook_compared(client: TestClient, db_session: Session, ws):  # noqa: F811
    _class(client, db_session, ws)
    make_assessment(db_session, class_id=ws.cls.id, name="Lab Exam", type="Lab Exam", total_marks=10)
    db_session.commit()
    result = verify_class(db_session, ws.cls.id)
    report = result.markdown()
    pending = next(s for s in result.sections if s.title == "Cards without a calculation")
    assert [(c.item, c.note) for c in pending.checks] == [("Lab Exam", "no calculation — press Generate on Lab Exam")]
    assert "Term End" not in " ".join(c.item for c in pending.checks)     # the TEE is never listed
    class_section = next(s for s in result.sections if s.title == "Class")
    assert class_section.workbook_label == "Workbook (partial: 2 of 3 cards)"
    compared = [c for c in class_section.checks if c.item.startswith("Class CO")]
    assert compared and all(c.workbook is not None and _num(c.workbook) is not None for c in compared), report
    assert result.differences == 0, report
    assert "| Item | Second opinion | Stored | Dashboard | Workbook (partial: 2 of 3 cards) | Result |" in report
