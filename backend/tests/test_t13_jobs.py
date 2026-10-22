"""T1.3: Course Policy and Question Paper uploads are background jobs.

The upload queues a job (202); the worker extracts and saves. The worker
is never started as a process here: `run_worker()` (conftest) calls its
loop function on the test's session, against the fake LLM.
"""

import io
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, Class, CourseOutcome, CoursePolicy, Job, Question, User
from services import job_service, llm_health
from tests.conftest import (
    set_review,
    finish_cp_upload,
    finish_job,
    make_assessment,
    make_class,
    make_course,
    make_user,
    run_worker,
)
from worker import runner

EXTRACTED_CP = {"raw_text": "Synthetic course policy text", "pages": [], "tables": []}
EXTRACTED_QP = {"raw_text": "Synthetic QP"}


def _pdf(name: str = "file.pdf") -> dict:
    return {"file": (name, io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}


def _post_cp(client: TestClient, class_id):
    return client.post(f"/api/v1/classes/{class_id}/course-policy", files=_pdf("cp.pdf"))


def _post_qp(client: TestClient, assessment_id, course_policy_id, *, replace: bool = False):
    return client.post(
        f"/api/v1/assessments/{assessment_id}/questions", files=_pdf("qp.pdf"),
        params={"course_policy_id": str(course_policy_id), "replace": str(replace).lower()},
    )


def _class_with_policy(db: Session, name: str = "T13 QP Class", *, verified: bool = True):
    """A class that already has a Course Policy (CO1, CO2) and one assessment.
    Verified by default: a QP is only extracted against a verified CP (T2.4);
    a verified CP cannot be replaced, so tests that post a CP pass False."""
    cls = make_class(db, class_name=name)
    policy = CoursePolicy(
        class_id=cls.id, academic_year=cls.academic_year, status="VALID",
        review_status="APPROVED" if verified else "DRAFT",
    )
    db.add(policy)
    db.flush()
    for code in ("CO1", "CO2"):
        db.add(CourseOutcome(course_policy_id=policy.id, class_id=cls.id, code=code, description=code))
    assessment = make_assessment(db, class_id=cls.id, name="MT-1")
    db.flush()
    return cls, policy, assessment


def _job(db: Session, job_id) -> Job:
    db.expire_all()
    return db.get(Job, uuid.UUID(str(job_id)))


# ══════════════════════════════════════════════════════════════════════════════
# 1. Upload = 202 + a queued job, nothing extracted yet
# ══════════════════════════════════════════════════════════════════════════════

def test_cp_upload_returns_202_and_creates_a_queued_job(
    client: TestClient, db_session: Session, default_user: User, fake_llm, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Queue CP", setup_status="draft")

    response = _post_cp(client, cls.id)

    assert response.status_code == 202, response.text
    assert set(response.json()) == {"job_id"}
    job = _job(db_session, response.json()["job_id"])
    assert (job.kind, job.status, job.attempts) == ("cp_extract", "queued", 0)
    assert job.owner_id == default_user.id
    assert job.class_id == cls.id and job.assessment_id is None
    assert job.original_filename == "cp.pdf"
    assert job.steps_total == 7 and job.step_index == 0
    assert job.started_at is None and job.finished_at is None

    # The file waits in the temp folder; nothing was extracted or saved
    assert Path(job.temp_file_path).parent == job_tmp_dir
    assert Path(job.temp_file_path).read_bytes() == b"%PDF-1.4 fake"
    assert fake_llm.calls == []
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 0
    assert db_session.get(Class, cls.id).setup_status == "draft"

    read = client.get(f"/api/v1/jobs/{job.id}").json()
    assert read["status"] == "queued"
    assert read["steps"] == [
        "Reading PDF", "Course details", "Course outcomes", "Program outcomes",
        "CO-PO mapping", "Assessment scheme", "Saving",
    ]
    assert read["error"] is None and read["result"] is None

    active = client.get(f"/api/v1/classes/{cls.id}/jobs/active")
    assert active.status_code == 200 and active.json()["id"] == str(job.id)


def test_qp_upload_returns_202_and_creates_a_queued_job(client: TestClient, db_session: Session):
    cls, policy, assessment = _class_with_policy(db_session)

    response = _post_qp(client, assessment.id, policy.id)

    assert response.status_code == 202, response.text
    job = _job(db_session, response.json()["job_id"])
    assert (job.kind, job.status, job.replace) == ("qp_extract", "queued", False)
    assert job.assessment_id == assessment.id and job.class_id == cls.id
    assert job.steps_total == 4
    assert db_session.query(Question).filter(Question.assessment_id == assessment.id).count() == 0

    active = client.get(f"/api/v1/assessments/{assessment.id}/jobs/active").json()
    assert active["id"] == str(job.id)
    assert active["steps"] == ["Reading PDF", "Questions", "CO tags", "Saving"]
    # A QP job is not the class's Course Policy job
    assert client.get(f"/api/v1/classes/{cls.id}/jobs/active").json() is None


def test_no_job_is_queued_when_the_request_is_turned_away(
    client: TestClient, db_session: Session, monkeypatch, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Rejected")

    not_pdf = client.post(
        f"/api/v1/classes/{cls.id}/course-policy",
        files={"file": ("cp.docx", io.BytesIO(b"x"), "application/octet-stream")},
    )
    assert not_pdf.status_code == 415

    def ollama_down():
        raise llm_health.requests.ConnectionError("connection refused")

    monkeypatch.setattr(llm_health, "_fetch_tags", ollama_down)
    down = _post_cp(client, cls.id)
    assert down.status_code == 503
    assert down.json()["error"]["type"] == "LLMUnavailableError"

    assert db_session.query(Job).filter(Job.class_id == cls.id).count() == 0
    assert not job_tmp_dir.exists() or list(job_tmp_dir.iterdir()) == []
    assert client.get(f"/api/v1/classes/{cls.id}/jobs/active").json() is None


# ══════════════════════════════════════════════════════════════════════════════
# 2. The worker runs a job to `succeeded`
# ══════════════════════════════════════════════════════════════════════════════

def test_worker_runs_a_cp_job_to_succeeded_and_saves_the_data(
    client: TestClient, db_session: Session, fake_llm
):
    cls = make_class(db_session, class_name="T13 Run CP", setup_status="draft")
    response = _post_cp(client, cls.id)
    job_id = response.json()["job_id"]

    # The step the job row shows while each LLM call is running
    steps_seen: list[tuple[str, int, str]] = []
    real_generate = fake_llm.cp_generate_json

    def recording_generate(prompt, schema=None):
        row = _job(db_session, job_id)
        steps_seen.append((row.status, row.step_index, row.step))
        return real_generate(prompt, schema)

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP), \
         patch("modules.cp.cp_parser_ai.generate_json", recording_generate):
        assert run_worker() == 1

    assert steps_seen == [
        ("running", 1, "Course details"),
        ("running", 2, "Course outcomes"),
        ("running", 3, "Program outcomes"),
        ("running", 4, "CO-PO mapping"),
        ("running", 5, "Assessment scheme"),
    ]

    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "succeeded"
    assert job["error"] is None
    assert job["step_index"] == job["steps_total"] == 7
    assert job["started_at"] and job["finished_at"]

    # The result names what was saved, and it really is saved
    result = job["result"]
    policy = db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).one()
    assert result["course_policy_id"] == str(policy.id)
    assert result["assessment_warning"] is None
    saved_cards = db_session.query(Assessment).filter(Assessment.class_id == cls.id).all()
    assert saved_cards
    assert {a["id"] for a in result["created_assessments"]} == {str(a.id) for a in saved_cards}
    assert {a["name"] for a in result["created_assessments"]} == {a.name for a in saved_cards}
    assert isinstance(result["validation"], dict)
    assert db_session.query(CourseOutcome).filter(CourseOutcome.course_policy_id == policy.id).count() > 0
    assert db_session.get(Class, cls.id).setup_status == "active"

    # The temp file is gone and the class has no active job any more
    row = _job(db_session, job_id)
    assert row.temp_file_path is None and row.attempts == 1
    assert client.get(f"/api/v1/classes/{cls.id}/jobs/active").json() is None
    assert run_worker() == 0


def test_cp_job_temp_file_is_deleted_after_success(
    client: TestClient, db_session: Session, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Temp File")
    response = _post_cp(client, cls.id)
    assert len(list(job_tmp_dir.iterdir())) == 1

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP):
        finish_cp_upload(client, response)

    assert list(job_tmp_dir.iterdir()) == []


def test_worker_runs_a_qp_job_to_succeeded_and_saves_the_questions(
    client: TestClient, db_session: Session, fake_llm, job_tmp_dir: Path
):
    cls, policy, assessment = _class_with_policy(db_session)
    response = _post_qp(client, assessment.id, policy.id)

    with patch("modules.qp.qp_service.extract_pdf_text", return_value=EXTRACTED_QP):
        job = finish_job(client, response)

    assert job["status"] == "succeeded", job
    assert job["step_index"] == job["steps_total"] == 4
    saved = db_session.query(Question).filter(Question.assessment_id == assessment.id).all()
    assert len(saved) == len(fake_llm.qp_fixture["questions"]) > 0
    result = job["result"]
    assert result["assessment_id"] == str(assessment.id)
    assert result["question_count"] == len(saved)
    assert set(result["question_ids"]) == {str(q.id) for q in saved}
    assert isinstance(result["validation"], dict)
    assert list(job_tmp_dir.iterdir()) == []
    assert client.get(f"/api/v1/assessments/{assessment.id}/jobs/active").json() is None


# ══════════════════════════════════════════════════════════════════════════════
# 3. A failed extraction = a failed job, no partial data, temp file removed
# ══════════════════════════════════════════════════════════════════════════════

def test_failed_cp_extraction_fails_the_job_and_saves_nothing(
    client: TestClient, db_session: Session, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Fail CP", setup_status="draft")
    kept = make_assessment(db_session, class_id=cls.id, name="Already There")
    response = _post_cp(client, cls.id)

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP), \
         patch("modules.cp.cp_parser_ai.generate_json", side_effect=RuntimeError("model crashed: secret")):
        job = finish_job(client, response)

    assert job["status"] == "failed"
    assert job["error"] == "Course Policy extraction failed. Please check the document and try again."
    assert "secret" not in str(job)
    assert job["result"] is None and job["finished_at"]

    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 0
    assert db_session.get(Assessment, kept.id) is not None
    assert db_session.get(Class, cls.id).setup_status == "draft"
    assert list(job_tmp_dir.iterdir()) == []
    # Failed is final: the worker does not pick it up again, and a new upload is allowed
    assert run_worker() == 0
    # T2.5: the failure stays visible (after a reload too) until it is dismissed
    shown = client.get(f"/api/v1/classes/{cls.id}/jobs/active").json()
    assert (shown["id"], shown["status"]) == (job["id"], "failed")
    assert client.post(f"/api/v1/jobs/{job['id']}/dismiss").status_code == 200
    assert client.get(f"/api/v1/classes/{cls.id}/jobs/active").json() is None
    assert _post_cp(client, cls.id).status_code == 202


def test_error_while_saving_rolls_everything_back(
    client: TestClient, db_session: Session, job_tmp_dir: Path
):
    """The save fails halfway (after the old data was wiped and the new
    policy written): nothing of it may remain."""
    cls = make_class(db_session, class_name="T13 Fail Midway")
    old_policy = CoursePolicy(
        class_id=cls.id, academic_year=cls.academic_year, status="VALID", course_name="Old Policy"
    )
    db_session.add(old_policy)
    kept = make_assessment(db_session, class_id=cls.id, name="Old Assessment")
    db_session.flush()
    response = _post_cp(client, cls.id)

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP), \
         patch(
             "services.assessment_service.create_assessments_from_course_policy",
             side_effect=RuntimeError("boom"),
         ):
        job = finish_job(client, response)

    assert job["status"] == "failed"
    assert job["error"] == "Course Policy extraction failed. Please check the document and try again."
    db_session.expire_all()
    policies = db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).all()
    assert [p.course_name for p in policies] == ["Old Policy"]
    assert db_session.get(Assessment, kept.id) is not None
    assert db_session.query(CourseOutcome).filter(CourseOutcome.class_id == cls.id).count() == 0
    assert list(job_tmp_dir.iterdir()) == []


def test_failed_qp_replace_fails_the_job_and_keeps_the_old_questions(
    client: TestClient, db_session: Session, job_tmp_dir: Path
):
    cls, policy, assessment = _class_with_policy(db_session)
    db_session.add(Question(
        assessment_id=assessment.id, class_id=cls.id, question_no="Q1", max_marks=5, display_order=0,
    ))
    db_session.flush()
    response = _post_qp(client, assessment.id, policy.id, replace=True)

    with patch("modules.qp.qp_service.extract_pdf_text", return_value=EXTRACTED_QP), \
         patch("modules.qp.qp_parser_ai.generate_json", side_effect=RuntimeError("bad json")):
        job = finish_job(client, response)

    assert job["status"] == "failed"
    assert job["error"] == "Question Paper extraction failed. Please check the document and try again."
    remaining = db_session.query(Question).filter(Question.assessment_id == assessment.id).all()
    assert [q.question_no for q in remaining] == ["Q1"]
    assert list(job_tmp_dir.iterdir()) == []


def test_ollama_going_down_before_the_worker_runs_fails_the_job_with_that_message(
    client: TestClient, db_session: Session, monkeypatch
):
    cls = make_class(db_session, class_name="T13 Ollama Stops")
    response = _post_cp(client, cls.id)

    def ollama_down():
        raise llm_health.requests.ConnectionError("connection refused")

    monkeypatch.setattr(llm_health, "_fetch_tags", ollama_down)
    job = finish_job(client, response)

    assert job["status"] == "failed"
    assert job["error"] == "AI service is not running. Start Ollama (ollama serve) and try again."
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 0


# ══════════════════════════════════════════════════════════════════════════════
# 4. One active job per class (CP) / assessment (QP)
# ══════════════════════════════════════════════════════════════════════════════

def test_second_cp_job_for_the_same_class_returns_409(
    client: TestClient, db_session: Session, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Twice")
    other = make_class(db_session, course_id=cls.course_id, class_name="T13 Other", abbreviation="OTH")
    first = _post_cp(client, cls.id)
    assert first.status_code == 202

    second = _post_cp(client, cls.id)
    assert second.status_code == 409, second.text
    assert second.json()["error"]["message"] == "A course policy is already being extracted for this class."
    assert db_session.query(Job).filter(Job.class_id == cls.id).count() == 1
    assert len(list(job_tmp_dir.iterdir())) == 1  # the refused upload left no file behind

    # Another class is not affected
    assert _post_cp(client, other.id).status_code == 202

    # Still 409 while it is running ...
    job = _job(db_session, first.json()["job_id"])
    job.status = "running"
    db_session.commit()
    assert _post_cp(client, cls.id).status_code == 409

    # ... and allowed again once it has finished
    job.status = "succeeded"
    db_session.commit()
    assert _post_cp(client, cls.id).status_code == 202


def test_the_database_itself_allows_one_active_job_per_class(db_session: Session, default_user: User):
    """Two uploads at the same instant both pass the check; the partial
    unique index turns the second one away."""
    cls = make_class(db_session, class_name="T13 Race")
    db_session.commit()
    job_service._enqueue(
        db_session, default_user, kind="cp_extract", class_id=cls.id, assessment_id=None,
        replace=True, content=b"a", filename="a.pdf", conflict_message="taken",
    )
    try:
        job_service._enqueue(
            db_session, default_user, kind="cp_extract", class_id=cls.id, assessment_id=None,
            replace=True, content=b"b", filename="b.pdf", conflict_message="taken",
        )
    except job_service.ConflictError as exc:
        assert exc.message == "taken"
    else:
        raise AssertionError("the second active job was accepted")
    assert db_session.query(Job).filter(Job.class_id == cls.id).count() == 1


def test_second_qp_job_for_the_same_assessment_returns_409(client: TestClient, db_session: Session):
    cls, policy, assessment = _class_with_policy(db_session)
    other = make_assessment(db_session, class_id=cls.id, name="MT-2")
    assert _post_qp(client, assessment.id, policy.id).status_code == 202

    second = _post_qp(client, assessment.id, policy.id)
    assert second.status_code == 409, second.text
    assert second.json()["error"]["message"] == (
        "A question paper is already being extracted for this assessment."
    )
    assert _post_qp(client, other.id, policy.id).status_code == 202

    # While the class's Course Policy is being replaced, its assessments are about to go
    cls2, policy2, assessment2 = _class_with_policy(db_session, "T13 CP Running", verified=False)
    assert _post_cp(client, cls2.id).status_code == 202
    set_review(db_session, class_id=cls2.id, cp=True)  # past the T2.4 gate: the running job is the reason
    refused = _post_qp(client, assessment2.id, policy2.id)
    assert refused.status_code == 409
    assert refused.json()["error"]["message"] != "Verify the course policy first."


def test_jobs_run_one_at_a_time_oldest_first(client: TestClient, db_session: Session):
    first_class = make_class(db_session, class_name="T13 First")
    second_class = make_class(
        db_session, course_id=first_class.course_id, class_name="T13 Second", abbreviation="SEC"
    )
    first = _job(db_session, _post_cp(client, first_class.id).json()["job_id"])
    second = _job(db_session, _post_cp(client, second_class.id).json()["job_id"])
    first.created_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    order: list[uuid.UUID] = []
    real_run_job = runner.run_job

    def recording_run_job(job, *args, **kwargs):
        running = db_session.query(Job).filter(
            Job.status == "running", Job.class_id.in_([first_class.id, second_class.id])
        ).count()
        order.append(job.id)
        assert running == 1
        return real_run_job(job, *args, **kwargs)

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP), \
         patch.object(runner, "run_job", recording_run_job):
        assert run_worker() == 2

    assert order == [first.id, second.id]


# ══════════════════════════════════════════════════════════════════════════════
# 5. Stale jobs: re-queued once, then failed
# ══════════════════════════════════════════════════════════════════════════════

def _running_job(db: Session, user: User, cls, tmp_dir: Path, *, attempts: int, minutes_ago: int) -> Job:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    path = tmp_dir / f"{uuid.uuid4()}.pdf"
    path.write_bytes(b"%PDF-1.4 fake")
    job = Job(
        kind="cp_extract", status="running", owner_id=user.id, class_id=cls.id, replace=True,
        temp_file_path=str(path), original_filename="cp.pdf", steps_total=7, step_index=3,
        step="Program outcomes", attempts=attempts,
        started_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
        heartbeat_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
    )
    db.add(job)
    db.commit()
    return job


def test_stale_job_is_requeued_once_then_failed(
    client: TestClient, db_session: Session, default_user: User, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Stale")
    job = _running_job(db_session, default_user, cls, job_tmp_dir, attempts=1, minutes_ago=11)
    temp_file = Path(job.temp_file_path)

    # First time: back to the queue, file kept for the retry
    assert runner.requeue_stale_jobs(_session_factory(db_session)) == 1
    job = _job(db_session, job.id)
    assert (job.status, job.step, job.step_index, job.attempts) == ("queued", None, 0, 1)
    assert job.started_at is None and job.error is None
    assert temp_file.exists()

    # The worker picks it up again (attempt 2) ...
    claimed = runner.claim_next_job(_session_factory(db_session))
    assert claimed.id == job.id and claimed.attempts == 2
    # ... and dies again
    job = _job(db_session, job.id)
    job.heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=11)
    db_session.commit()

    assert runner.requeue_stale_jobs(_session_factory(db_session)) == 1
    job = _job(db_session, job.id)
    assert job.status == "failed"
    assert job.error == "Extraction stopped unexpectedly. Please try again."
    assert job.finished_at is not None
    assert not temp_file.exists()
    assert client.get(f"/api/v1/jobs/{job.id}").json()["status"] == "failed"
    assert run_worker() == 0


def test_job_with_a_recent_heartbeat_is_not_stale(
    db_session: Session, default_user: User, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Alive")
    job = _running_job(db_session, default_user, cls, job_tmp_dir, attempts=1, minutes_ago=9)

    assert runner.requeue_stale_jobs(_session_factory(db_session)) == 0
    assert _job(db_session, job.id).status == "running"


def test_requeued_stale_job_runs_to_succeeded(
    client: TestClient, db_session: Session, default_user: User, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Stale Then Fine", setup_status="draft")
    job = _running_job(db_session, default_user, cls, job_tmp_dir, attempts=1, minutes_ago=30)

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP):
        assert run_worker() == 1  # one loop turn: re-queue the stale job, then run it

    job = _job(db_session, job.id)
    assert (job.status, job.attempts) == ("succeeded", 2)
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 1


def test_a_job_another_claim_took_over_is_not_saved_twice(
    client: TestClient, db_session: Session, job_tmp_dir: Path
):
    """A worker that was only slow, not dead: its job was re-queued as
    stale and claimed again. The slow run must not save or mark anything."""
    cls = make_class(db_session, class_name="T13 Lost Claim", setup_status="draft")
    job_id = _post_cp(client, cls.id).json()["job_id"]
    slow = runner.claim_next_job(_session_factory(db_session))

    job = _job(db_session, job_id)
    job.status, job.attempts = "running", 2  # re-queued and claimed by someone else
    db_session.commit()

    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP):
        runner.run_job(slow, _session_factory(db_session), heartbeat_seconds=None)

    job = _job(db_session, job_id)
    assert (job.status, job.attempts, job.result) == ("running", 2, None)
    assert db_session.query(CoursePolicy).filter(CoursePolicy.class_id == cls.id).count() == 0
    assert Path(job.temp_file_path).exists()  # the other run still needs it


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


# ══════════════════════════════════════════════════════════════════════════════
# 6. Who may read a job
# ══════════════════════════════════════════════════════════════════════════════

def test_other_faculty_cannot_read_the_job(client: TestClient, client_for, db_session: Session):
    cls, policy, assessment = _class_with_policy(db_session, "T13 Private", verified=False)
    cp_job = _post_cp(client, cls.id).json()["job_id"]

    other = client_for(make_user(db_session, full_name="Other Teacher"))
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin"))
    missing = uuid.uuid4()

    hidden = other.get(f"/api/v1/jobs/{cp_job}")
    absent = other.get(f"/api/v1/jobs/{missing}")
    assert hidden.status_code == absent.status_code == 404
    # Exactly like a job that does not exist
    assert hidden.json()["error"]["message"].replace(str(cp_job), "ID") == \
        absent.json()["error"]["message"].replace(str(missing), "ID")
    assert other.get(f"/api/v1/classes/{cls.id}/jobs/active").status_code == 404
    assert other.get(f"/api/v1/assessments/{assessment.id}/jobs/active").status_code == 404
    assert client_for(None).get(f"/api/v1/jobs/{cp_job}").status_code == 401

    assert client.get(f"/api/v1/jobs/{cp_job}").status_code == 200
    assert admin.get(f"/api/v1/jobs/{cp_job}").status_code == 200
    assert admin.get(f"/api/v1/classes/{cls.id}/jobs/active").json()["id"] == cp_job


def test_course_owner_can_follow_a_job_an_admin_queued(client: TestClient, client_for, db_session: Session):
    """An admin uploads for a teacher's class: the teacher still sees the progress."""
    cls = make_class(db_session, class_name="T13 Admin Upload")
    admin = client_for(make_user(db_session, role="ADMIN", full_name="Admin"))
    job_id = _post_cp(admin, cls.id).json()["job_id"]

    assert client.get(f"/api/v1/jobs/{job_id}").status_code == 200
    stranger_course = make_course(db_session, owner_id=make_user(db_session).id, abbreviation="STR")
    stranger_class = make_class(db_session, course_id=stranger_course.id, class_name="Stranger")
    stranger_job = _post_cp(admin, stranger_class.id).json()["job_id"]
    assert client.get(f"/api/v1/jobs/{stranger_job}").status_code == 404


# ══════════════════════════════════════════════════════════════════════════════
# 7. Housekeeping
# ══════════════════════════════════════════════════════════════════════════════

def test_deleting_the_class_removes_its_jobs(client: TestClient, db_session: Session):
    cls = make_class(db_session, class_name="T13 Deleted")
    job_id = _post_cp(client, cls.id).json()["job_id"]

    assert client.delete(f"/api/v1/classes/{cls.id}").status_code == 204
    assert _job(db_session, job_id) is None
    assert run_worker() == 0


def test_orphan_temp_files_are_removed_after_an_hour(
    client: TestClient, db_session: Session, job_tmp_dir: Path
):
    cls = make_class(db_session, class_name="T13 Orphans")
    queued = Path(_job(db_session, _post_cp(client, cls.id).json()["job_id"]).temp_file_path)
    old_orphan, new_orphan = job_tmp_dir / "old.pdf", job_tmp_dir / "new.pdf"
    old_orphan.write_bytes(b"x")
    new_orphan.write_bytes(b"x")
    two_hours_ago = datetime.now().timestamp() - 7200
    os.utime(old_orphan, (two_hours_ago, two_hours_ago))
    os.utime(queued, (two_hours_ago, two_hours_ago))

    assert runner.remove_orphan_files(_session_factory(db_session)) == 1
    assert not old_orphan.exists()
    assert new_orphan.exists() and queued.exists()


def test_extraction_modules_accept_an_optional_progress_callback():
    """modules/cp and modules/qp report their steps, and work without a callback."""
    from modules.cp.cp_service import process_cp
    from modules.qp.qp_service import process_qp

    cp_steps: list[str] = []
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_CP):
        process_cp(b"x", "cp.pdf", progress=cp_steps.append)
        assert process_cp(b"x", "cp.pdf")["parsed_data"]
    assert cp_steps == list(job_service.CP_STEPS[:-1])

    qp_steps: list[str] = []
    with patch("modules.qp.qp_service.extract_pdf_text", return_value=EXTRACTED_QP):
        process_qp(b"x", "qp.pdf", progress=qp_steps.append)
        assert process_qp(b"x", "qp.pdf")["parsed_data"]
    assert qp_steps == list(job_service.QP_STEPS[:-1])
