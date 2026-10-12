"""Environment configuration.

Every setting for the backend, the frontend and the dev scripts lives in
ONE file: `.env` in the repository root (gitignored; `.env.example` is the
committed template). This module loads it into the process environment —
without overriding variables that are already set, e.g. by the OS, CI or a
deployment platform — and exposes typed accessors. No secret values are
ever printed, logged, or returned by this module.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

REPO_ROOT = Path(__file__).resolve().parent.parent
ROOT_ENV_PATH = REPO_ROOT / ".env"


def load_root_env() -> None:
    """Loads the root .env. Real environment variables win; a missing file
    is fine (CI and deployments set real variables instead)."""
    load_dotenv(ROOT_ENV_PATH, override=False)


# Loaded on import, so modules that read os.environ at import time
# (REPORTS_DIR, OLLAMA_NUM_CTX, ENABLE_LEGACY_ROUTES) see the file's values
# as long as `config` is imported first.
load_root_env()


def _parse_database_url(raw: str) -> URL:
    """Parse a raw postgres connection string into a SQLAlchemy URL.

    Parsed field-by-field (rather than handed to SQLAlchemy/psycopg as a
    plain string) so that reserved characters such as an unencoded '@' in
    the password can't be misread as the userinfo/host separator, and so
    SQLAlchemy applies correct percent-encoding when it builds the DBAPI
    connection arguments.
    """
    scheme, _, rest = raw.partition("://")
    drivername = "postgresql+psycopg" if scheme in ("postgres", "postgresql") else scheme

    creds_host, _, database = rest.partition("/")
    if "@" in creds_host:
        creds, host_port = creds_host.rsplit("@", 1)
    else:
        creds, host_port = "", creds_host

    if ":" in creds:
        username, password = creds.split(":", 1)
    else:
        username, password = creds, None

    if ":" in host_port:
        host, port_str = host_port.split(":", 1)
        port = int(port_str)
    else:
        host, port = host_port, None

    return URL.create(
        drivername=drivername,
        username=username or None,
        password=password,
        host=host or None,
        port=port,
        database=database or None,
    )


def get_database_url() -> URL:
    """Return the DATABASE_URL from the environment as a SQLAlchemy URL.

    Raises a RuntimeError (without revealing any secret value) if it is
    not configured. The driver is normalized to the installed `psycopg`
    (v3) package so callers don't need psycopg2 as well.
    """
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        raise RuntimeError(
            "DATABASE_URL is not set. Define it in the .env file in the repository root."
        )
    return _parse_database_url(raw)


def get_env(name: str) -> str:
    """A setting from the environment / the root .env, or "" when unset."""
    return (os.environ.get(name) or "").strip()


def get_supabase_url() -> str:
    """The Supabase project URL (SUPABASE_URL) without a trailing slash, or ""."""
    return get_env("SUPABASE_URL").rstrip("/")
