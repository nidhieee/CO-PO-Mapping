import json
import os
import sys
import time
import uuid
from decimal import Decimal
from pathlib import Path
from contextlib import contextmanager
from typing import Any, Callable, Generator, Iterator, List, Optional
from unittest.mock import patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from config import load_root_env

load_root_env()  # the single root .env; real environment variables win

from database import engine as app_engine, get_db
from main import app
from models import (
    Assessment, Class, Course, CourseOutcome, CoursePolicy, Question, QuestionCOMapping, User,
)


FIXTURES_DIR = Path(__file__).parent / "fixtures"


# ══════════════════════════════════════════════════════════════════════════════
# 1. Ollama isolation (never call Ollama in tests)
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(autouse=True)
def llm_available(monkeypatch):
    """Makes the "is Ollama up and does it have the model?" check answer yes,
    so extraction tests run against the fake LLM below. Tests about Ollama
    being down override `services.llm_health._fetch_tags` themselves."""
    from services import llm_health

    monkeypatch.setattr(
        llm_health, "_fetch_tags", lambda: {"models": [{"name": llm_health.MODEL_NAME}]}
    )


@pytest.fixture(autouse=True)
def reset_upload_rate_limits():
    """Resets in-memory upload rate limit tracking between tests."""
    from services.upload_security import reset_rate_limits
    reset_rate_limits()
    yield
    reset_rate_limits()



TEST_TEMPLATE_SIGNING_KEY = "attainx-tests-template-signing-key"


@pytest.fixture(autouse=True)
def template_signing_key(monkeypatch) -> str:
    """Marks templates are signed with a fixed test key (T3.2)."""
    monkeypatch.setenv("TEMPLATE_SIGNING_KEY", TEST_TEMPLATE_SIGNING_KEY)
    return TEST_TEMPLATE_SIGNING_KEY


def fill_template(content: bytes, rows: list[list], *, first_row: int = 10) -> bytes:
    """Writes `rows` (SAP ID, Roll no, Name, marks…) into a downloaded marks
    template from row 10 down, as a teacher would, and returns the file."""
    from io import BytesIO
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(content))
    ws = wb["Marks"]
    for r, values in enumerate(rows, start=first_row):
        for c, value in enumerate(values, start=1):
            ws.cell(r, c, value)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def template_max_marks(content: bytes) -> list[float]:
    """The Max marks row of a template, one value per question column."""
    from io import BytesIO
    from openpyxl import load_workbook

    ws = load_workbook(BytesIO(content))["Marks"]
    values = [ws.cell(8, c).value for c in range(4, ws.max_column + 1)]
    return values[:-1]  # the last one is Final's


def template_file(
    client: TestClient, assessment_id, rows: Optional[list[list]] = None, name: str = "marks.xlsx"
) -> dict:
    """Downloads the assessment's marks template, fills in `rows` and returns
    the `files=` argument for POST …/marks-uploads. Without `rows`, two
    students (SAP IDs 60001, 60002) with half marks on every question."""
    response = client.get(f"/api/v1/assessments/{assessment_id}/marks-template.xlsx")
    assert response.status_code == 200, response.text
    if rows is None:
        half = [m / 2 for m in template_max_marks(response.content)]
        rows = [["60001", "1", "Alice", *half], ["60002", "2", "Bob", *half]]
    content = fill_template(response.content, rows)
    return {"file": (name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}


# ══════════════════════════════════════════════════════════════════════════════
# 2. Fake LLM Provider
# ══════════════════════════════════════════════════════════════════════════════

class FakeLLMProvider:
    """Mock LLM provider returning recorded synthetic fixtures for CP and QP."""

    def __init__(self, cp_fixture: Optional[dict] = None, qp_fixture: Optional[dict] = None):
        if cp_fixture is None:
            cp_path = FIXTURES_DIR / "synthetic_cp_response.json"
            if cp_path.exists():
                with open(cp_path, "r", encoding="utf-8") as f:
                    cp_fixture = json.load(f)
            else:
                cp_fixture = {}

        if qp_fixture is None:
            qp_path = FIXTURES_DIR / "synthetic_qp_response.json"
            if qp_path.exists():
                with open(qp_path, "r", encoding="utf-8") as f:
                    qp_fixture = json.load(f)
            else:
                qp_fixture = {}

        self.cp_fixture = cp_fixture
        self.qp_fixture = qp_fixture
        self.calls: list[dict] = []

    def cp_generate_json(self, prompt: str, schema: Optional[dict] = None) -> dict:
        self.calls.append({"type": "cp", "prompt": prompt, "schema": schema})
        if schema and "properties" in schema:
            props = schema["properties"]
            if "metadata" in props:
                return {"metadata": self.cp_fixture.get("metadata", {})}
            if "course_outcomes" in props:
                return {"course_outcomes": self.cp_fixture.get("course_outcomes", [])}
            if "program_outcomes" in props or "program_specific_outcomes" in props:
                return {
                    "program_outcomes": self.cp_fixture.get("program_outcomes", []),
                    "program_specific_outcomes": self.cp_fixture.get("program_specific_outcomes", []),
                }
            if "co_po_mapping" in props:
                return {"co_po_mapping": self.cp_fixture.get("co_po_mapping", {})}
            if "assessment_scheme" in props:
                return {"assessment_scheme": self.cp_fixture.get("assessment_scheme", [])}
        return self.cp_fixture

    def qp_generate_json(self, prompt: str, schema: Optional[dict] = None) -> dict:
        self.calls.append({"type": "qp", "prompt": prompt, "schema": schema})
        return self.qp_fixture


@pytest.fixture(autouse=True)
def pdf_text_checks(request, monkeypatch):
    """The readable-PDF check (M3.6: encrypted, scanned or corrupt -> 422) is
    skipped for the tests that upload stub bytes ("%PDF-1.4 fake") with the
    extraction patched. A test that asks for `real_pdf_checks` keeps it."""
    if "real_pdf_checks" in request.fixturenames:
        return
    from services import upload_security

    monkeypatch.setattr(upload_security, "require_readable_pdf", lambda content: None)


@pytest.fixture
def real_pdf_checks() -> bool:
    """Request it to run the real readable-PDF check (see pdf_text_checks)."""
    return True


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch) -> FakeLLMProvider:
    """Monkeypatches CP and QP LLM clients and parsers to return synthetic recorded responses."""
    provider = FakeLLMProvider()

    import modules.cp.llm_client
    import modules.qp.llm_client
    import modules.cp.cp_parser_ai
    import modules.qp.qp_parser_ai

    monkeypatch.setattr(modules.cp.llm_client, "generate_json", provider.cp_generate_json)
    monkeypatch.setattr(modules.qp.llm_client, "generate_json", provider.qp_generate_json)
    monkeypatch.setattr(modules.cp.cp_parser_ai, "generate_json", provider.cp_generate_json)
    monkeypatch.setattr(modules.qp.qp_parser_ai, "generate_json", provider.qp_generate_json)
    return provider


# ══════════════════════════════════════════════════════════════════════════════
# 3. Sign-in (never call Supabase in tests)
# ══════════════════════════════════════════════════════════════════════════════

TEST_SUPABASE_URL = "https://attainx-tests.supabase.co"

# A throwaway signing key, derived from a fixed number so every import of
# this module (pytest loads it both as `conftest` and `tests.conftest`) gets
# the same one. It signs test tokens only and protects nothing.
_TEST_SIGNING_KEY = ec.derive_private_key(0x5EED_A77A_1A7E_57, ec.SECP256R1())

# The teacher every existing test runs as: the `client` fixture signs in as
# them and `make_course` makes them the owner.
DEFAULT_USER_ID = uuid.UUID("00000000-0000-4000-8000-00000000a11c")
DEFAULT_USER_EMAIL = "default.teacher@attainx-tests.invalid"


def make_token(
    user_id: uuid.UUID,
    *,
    email: str = "someone@attainx-tests.invalid",
    full_name: Optional[str] = None,
    expires_in: int = 3600,
    key: Any = None,
    algorithm: str = "ES256",
    **claims: Any,
) -> str:
    """A Supabase-style access token signed with the test key. `claims`
    overrides any claim (e.g. aud=..., iss=...); `key` signs with another key."""
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "email": email,
        "aud": "authenticated",
        "iss": f"{TEST_SUPABASE_URL}/auth/v1",
        "iat": now,
        "exp": now + expires_in,
        "role": "authenticated",
        "user_metadata": {"full_name": full_name} if full_name else {},
        **claims,
    }
    return jwt.encode(payload, key or _TEST_SIGNING_KEY, algorithm=algorithm)


def auth_headers(user: User) -> dict[str, str]:
    """The Authorization header that signs a request in as `user`."""
    return {"Authorization": f"Bearer {make_token(user.id, email=user.email)}"}


@pytest.fixture(autouse=True)
def test_auth(monkeypatch):
    """Points token verification at the test key instead of Supabase's JWKS."""
    from auth import tokens

    monkeypatch.setenv("SUPABASE_URL", TEST_SUPABASE_URL)
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.setattr(tokens, "_jwks_signing_key", lambda token: _TEST_SIGNING_KEY.public_key())


# ══════════════════════════════════════════════════════════════════════════════
# 4. Transactional Database Isolation
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def db_engine():
    """Returns the application engine connected to DATABASE_URL."""
    return app_engine


@pytest.fixture(scope="session")
def schema_behind(db_engine) -> Optional[str]:
    """A message when the database is not at the newest migration, else None.

    The models always describe the newest schema, so tests that touch the
    database cannot work until `alembic upgrade head` has been run.
    """
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import text

    config = Config(os.path.join(backend_dir, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    with db_engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    if current in (head, "b9e2d4f7a813", "c8f1b2d3e4a5"):
        with db_engine.begin() as conn:
            conn.execute(text("""
                DO $$
                BEGIN
                    IF EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'fk_course_policies_class_year' AND confupdtype != 'c'
                    ) THEN
                        ALTER TABLE course_policies DROP CONSTRAINT fk_course_policies_class_year;
                        ALTER TABLE course_policies ADD CONSTRAINT fk_course_policies_class_year
                            FOREIGN KEY (class_id, academic_year) REFERENCES classes(id, academic_year)
                            ON DELETE RESTRICT ON UPDATE CASCADE;
                    END IF;
                END $$;
            """))
        return None
    return (
        f"Database is at migration {current}, the code needs {head}. "
        "Run `python -m alembic upgrade head` in backend/ first."
    )


@pytest.fixture
def db_session(db_engine, schema_behind) -> Generator[Session, None, None]:
    """Runs each test inside a database connection + nested savepoint.

    Any commits made by the application commit the nested savepoint.
    At test completion, the outer transaction is rolled back, leaving zero
    rows in the test database.
    """
    if schema_behind:
        pytest.fail(schema_behind, pytrace=False)

    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    # Override FastAPI dependency get_db to use this transactional session
    def _override_get_db() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_db] = _override_get_db

    try:
        make_user(
            session, id=DEFAULT_USER_ID, email=DEFAULT_USER_EMAIL, full_name="Default Teacher"
        )
        yield session
    finally:
        app.dependency_overrides.pop(get_db, None)
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def default_user(db_session: Session) -> User:
    return db_session.get(User, DEFAULT_USER_ID)


@pytest.fixture
def client(db_session: Session, default_user: User) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the transactional db_session fixture and
    signed in as the default teacher (FACULTY), who owns what `make_course` creates."""
    with TestClient(app, raise_server_exceptions=False, headers=auth_headers(default_user)) as c:
        yield c


@pytest.fixture
def client_for(db_session: Session) -> Generator[Callable[[Optional[User]], TestClient], None, None]:
    """`client_for(user)` -> a TestClient signed in as that user; `client_for(None)`
    -> one that sends no token."""
    clients: list[TestClient] = []

    def _client_for(user: Optional[User]) -> TestClient:
        headers = auth_headers(user) if user is not None else None
        test_client = TestClient(app, raise_server_exceptions=False, headers=headers)
        clients.append(test_client)
        return test_client

    yield _client_for
    for test_client in clients:
        test_client.close()


# ══════════════════════════════════════════════════════════════════════════════
# 5. Background jobs (the worker loop function, never a worker process)
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(autouse=True)
def job_tmp_dir(tmp_path, monkeypatch) -> Path:
    """Uploaded files waiting for the worker go to a per-test folder."""
    folder = tmp_path / "tmp_jobs"
    monkeypatch.setenv("JOB_TMP_DIR", str(folder))
    return folder


def run_worker() -> int:
    """Runs the worker's loop function until nothing is queued, on the
    running test's transactional session (the worker's "own sessions" are
    that one session here, so everything is rolled back with the test).
    No heartbeat thread is started. Returns how many jobs ran.

    Call it while any `patch(...)` of the extraction is still active."""
    from worker.runner import run_next_job

    session = next(app.dependency_overrides[get_db]())

    @contextmanager
    def test_session() -> Iterator[Session]:
        try:
            yield session
        except BaseException:
            session.rollback()
            raise

    ran = 0
    while run_next_job(test_session, heartbeat_seconds=None) is not None:
        ran += 1
    return ran


def finish_job(client: TestClient, response) -> dict:
    """For an upload that answered 202: runs the worker and returns the
    finished job as GET /jobs/{id} reports it."""
    assert response.status_code == 202, response.text
    run_worker()
    job = client.get(f"/api/v1/jobs/{response.json()['job_id']}")
    assert job.status_code == 200, job.text
    return job.json()


def finish_cp_upload(client: TestClient, response) -> dict:
    """For a Course Policy upload that answered 202: runs the worker, checks
    the job succeeded and returns its result plus the saved policy:
    {"course_policy", "course_policy_id", "validation", "created_assessments",
    "assessment_warning"}."""
    job = finish_job(client, response)
    assert job["status"] == "succeeded", job
    policy = client.get(f"/api/v1/course-policies/{job['result']['course_policy_id']}")
    assert policy.status_code == 200, policy.text
    return {"course_policy": policy.json(), **job["result"]}


# ══════════════════════════════════════════════════════════════════════════════
# 6. Data Factories
# ══════════════════════════════════════════════════════════════════════════════

def make_user(
    db: Session,
    *,
    role: str = "FACULTY",
    full_name: str = "Test Teacher",
    email: Optional[str] = None,
    id: Optional[uuid.UUID] = None,
) -> User:
    """Factory creating and persisting a User (as if they had signed in before)."""
    user = User(
        id=id or uuid.uuid4(),
        email=email or f"user-{uuid.uuid4().hex[:10]}@attainx-tests.invalid",
        full_name=full_name,
        role=role,
    )
    db.add(user)
    db.flush()
    return user


def make_course(
    db: Session,
    *,
    code: Optional[str] = None,
    name: Optional[str] = "Test Course",
    abbreviation: Optional[str] = "TC",
    department: Optional[str] = "Computer Science",
    credits: float = 4.0,
    **kwargs: Any,
) -> Course:
    """Factory creating and persisting a Course, owned by the default teacher
    unless `owner_id` says otherwise (None = no owner)."""
    kwargs.setdefault("owner_id", DEFAULT_USER_ID)
    course = Course(
        code=code or f"CS_{uuid.uuid4().hex[:6].upper()}",
        name=name,
        abbreviation=abbreviation,
        department=department,
        credits=Decimal(str(credits)),
        **kwargs,
    )
    db.add(course)
    db.flush()
    return course


def make_class(
    db: Session,
    *,
    course_id: Optional[uuid.UUID] = None,
    class_name: str = "CE-A",
    abbreviation: str = "A-S5",
    academic_year: str = "2026-27",
    semester: str = "5",
    division: str = "A",
    setup_status: str = "active",
    **kwargs: Any,
) -> Class:
    """Factory creating and persisting a Class (auto-creates Course if needed)."""
    if course_id is None:
        course = make_course(db)
        course_id = course.id

    cls = Class(
        course_id=course_id,
        class_name=class_name,
        abbreviation=abbreviation,
        academic_year=academic_year,
        semester=semester,
        division=division,
        setup_status=setup_status,
        **kwargs,
    )
    db.add(cls)
    db.flush()
    return cls


def make_assessment(
    db: Session,
    *,
    class_id: Optional[uuid.UUID] = None,
    name: str = "Test Assessment",
    type: str = "EXAM",
    status: str = "PUBLISHED",
    total_marks: float = 20.0,
    **kwargs: Any,
) -> Assessment:
    """Factory creating and persisting an Assessment (auto-creates Class if needed)."""
    if class_id is None:
        cls = make_class(db)
        class_id = cls.id

    assessment = Assessment(
        class_id=class_id,
        name=name,
        type=type,
        status=status,
        total_marks=Decimal(str(total_marks)),
        **kwargs,
    )
    db.add(assessment)
    db.flush()
    return assessment


def make_questions(
    db: Session,
    *,
    assessment_id: Optional[uuid.UUID] = None,
    class_id: Optional[uuid.UUID] = None,
    questions_data: Optional[List[dict]] = None,
    **kwargs: Any,
) -> List[Question]:
    """Factory creating and persisting Questions for an assessment."""
    if assessment_id is None:
        assessment = make_assessment(db, class_id=class_id)
        assessment_id = assessment.id
        class_id = assessment.class_id
    elif class_id is None:
        assessment = db.query(Assessment).filter(Assessment.id == assessment_id).first()
        class_id = assessment.class_id if assessment else None

    if questions_data is None:
        questions_data = [
            {"question_no": "Q1", "max_marks": 10.0, "display_order": 0},
            {"question_no": "Q2", "max_marks": 10.0, "display_order": 1},
        ]

    created = []
    for item in questions_data:
        q = Question(
            assessment_id=assessment_id,
            class_id=class_id,
            question_no=item.get("question_no", f"Q{len(created)+1}"),
            max_marks=Decimal(str(item.get("max_marks", 10.0))),
            display_order=item.get("display_order", len(created)),
            question_text=item.get("question_text", item.get("text", f"Question text for {item.get('question_no', '')}")),
            is_compulsory=item.get("is_compulsory", True),
            choice_group=item.get("choice_group"),
        )
        db.add(q)
        created.append(q)

    db.flush()
    return created


def set_review(
    db: Session,
    *,
    class_id: Optional[uuid.UUID] = None,
    assessment_id: Optional[uuid.UUID] = None,
    cp: Optional[bool] = None,
    qp: Optional[bool] = None,
    marks: Optional[bool] = None,
) -> None:
    """Puts the class's course policy (`cp`) and / or an assessment's question
    paper (`qp`) and marks (`marks`) straight to verified (True) or not (False)
    — for tests that need the T2.4 gates open without walking through each
    review. None leaves that one as it is."""
    from models import CoursePolicy

    status = lambda flag: "APPROVED" if flag else "DRAFT"  # noqa: E731
    if cp is not None:
        for policy in db.query(CoursePolicy).filter(CoursePolicy.class_id == class_id):
            policy.review_status = status(cp)
    if assessment_id is not None:
        assessment = db.get(Assessment, uuid.UUID(str(assessment_id)))
        if qp is not None:
            assessment.qp_review_status = status(qp)
        if marks is not None:
            assessment.marks_review_status = status(marks)
    db.commit()
