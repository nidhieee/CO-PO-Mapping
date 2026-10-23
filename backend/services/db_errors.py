"""What a database error means, and the startup schema check (NEW-23).

Only a connection-level error (the database cannot be reached, dropped the
connection, no pooled connection in time) is "Database unavailable" (503).
A statement that names a column or table the database does not have means
the migrations were not applied: 500 to the client, and one ERROR in the
log with the command that fixes it. Any other database error is a plain
500. The client never sees SQL or the driver's message.

`check_schema_version` compares the database's alembic_version with the
code's head revision once at startup (API and worker), in the background
with a 2 s connect timeout: behind -> one WARNING with the command;
unreachable, equal or unknown -> nothing. It never blocks startup.
"""

import logging
import threading
import time
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, exc as sa_exc, text
from sqlalchemy.pool import NullPool

SCHEMA_BEHIND_MESSAGE = "Database schema is behind the code: run python -m alembic upgrade head"
SERVER_ERROR_MESSAGE = "Server error"

# PostgreSQL SQLSTATEs: undefined_column, undefined_table, undefined_function
_SCHEMA_SQLSTATES = {"42703", "42P01", "42883"}
_BACKEND_DIR = Path(__file__).resolve().parent.parent


def is_connection_error(exc: BaseException) -> bool:
    """The database could not be reached or dropped the connection."""
    return isinstance(exc, (
        sa_exc.OperationalError, sa_exc.InterfaceError, sa_exc.TimeoutError, sa_exc.DisconnectionError,
    ))


def is_schema_error(exc: BaseException) -> bool:
    """A statement failed because the schema is behind the code (a migration
    was not applied): an undefined column / table / function, or ANY other
    ProgrammingError while the database's alembic_version is behind the
    code's head (NEW-24: a missing column can surface as another error, e.g.
    "WITHIN GROUP is required…" for a missing jobs.mode)."""
    if not isinstance(exc, sa_exc.ProgrammingError):
        return False
    orig = getattr(exc, "orig", None)
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if state in _SCHEMA_SQLSTATES:
        return True
    return schema_behind_cached()


SCHEMA_CHECK_TTL_SECONDS = 60
_schema_cache: dict = {"checked_at": None, "behind": False}
_schema_lock = threading.Lock()


def schema_behind_cached(url=None, *, now=time.monotonic, timeout_seconds: int = 2) -> bool:
    """Is the database's alembic_version behind the code's head? Read at most
    once a minute (2 s connect timeout); unreachable or unknown -> False."""
    with _schema_lock:
        checked = _schema_cache["checked_at"]
        if checked is not None and now() - checked < SCHEMA_CHECK_TTL_SECONDS:
            return _schema_cache["behind"]
        behind = False
        try:
            if url is None:
                from config import get_database_url

                url = get_database_url()
            behind = schema_is_behind(database_revision(url, timeout_seconds), head_revision(), _known_revisions())
        except Exception:
            behind = False
        _schema_cache.update(checked_at=now(), behind=behind)
        return behind


def reset_schema_cache() -> None:
    with _schema_lock:
        _schema_cache.update(checked_at=None, behind=False)


def log_database_error(logger: logging.Logger, exc: BaseException, where: str) -> None:
    """One log line for a database error; the schema case names the fix."""
    if is_schema_error(exc):
        logger.error("%s (%s: %s)", SCHEMA_BEHIND_MESSAGE, where, type(exc).__name__)
    elif is_connection_error(exc):
        logger.error("Database unavailable during %s: %s", where, type(exc).__name__)
    else:
        logger.exception("Database error during %s", where)


def head_revision() -> Optional[str]:
    """The code's alembic head (None if it cannot be worked out)."""
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
        return ScriptDirectory.from_config(cfg).get_current_head()
    except Exception:
        return None


def _known_revisions() -> set[str]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    return {rev.revision for rev in ScriptDirectory.from_config(cfg).walk_revisions()}


def database_revision(url, timeout_seconds: int = 2) -> Optional[str]:
    """alembic_version of the database at `url`; None when unreachable or unset."""
    engine = create_engine(url, connect_args={"connect_timeout": timeout_seconds}, poolclass=NullPool)
    try:
        with engine.connect() as conn:
            return conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
    finally:
        engine.dispose()


def schema_is_behind(current: Optional[str], head: Optional[str], known: set[str]) -> bool:
    """Behind = the database is at an older revision this code knows. Equal,
    unknown (a newer or other branch) or nothing to compare -> not behind."""
    return bool(current and head and current != head and current in known)


def check_schema_version(logger: logging.Logger, url=None, *, timeout_seconds: int = 2) -> bool:
    """Logs one WARNING when the database is behind the code. Returns True
    then; False when equal, unknown or the database is unreachable (silent)."""
    try:
        if url is None:
            from config import get_database_url

            url = get_database_url()
        current = database_revision(url, timeout_seconds)
        head = head_revision()
        if schema_is_behind(current, head, _known_revisions()):
            logger.warning("Database schema is behind the code (database %s, code %s): run python -m alembic upgrade head",
                           current, head)
            return True
    except Exception:
        # Unreachable or anything else: say nothing, never block startup
        pass
    return False


def check_schema_version_in_background(logger: logging.Logger) -> threading.Thread:
    """`check_schema_version` on a daemon thread: startup does not wait for it."""
    thread = threading.Thread(target=check_schema_version, args=(logger,), name="schema-check", daemon=True)
    thread.start()
    return thread
