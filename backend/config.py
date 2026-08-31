"""Minimal environment configuration loader.

Loads variables from backend/.env into the process environment (without
overriding any that are already set, e.g. by the OS or a deployment
platform) and exposes typed accessors. No secret values are ever printed,
logged, or returned by this module.
"""

import os
from pathlib import Path

from sqlalchemy.engine import URL

_ENV_PATH = Path(__file__).resolve().parent / ".env"
_env_loaded = False


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _ensure_env_loaded() -> None:
    global _env_loaded
    if not _env_loaded:
        _load_env_file(_ENV_PATH)
        _env_loaded = True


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
    _ensure_env_loaded()
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        raise RuntimeError(
            "DATABASE_URL is not set. Define it in backend/.env."
        )
    return _parse_database_url(raw)
