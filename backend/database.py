"""SQLAlchemy database connection foundation (engine, session, base).

No application models are defined here. This module only wires up the
connection so that future modules can build on `Base` and `get_db`.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from config import get_database_url, get_db_connect_timeout_seconds

# A database that cannot be reached fails fast (5 s to connect, 10 s to get
# a pooled connection) instead of hanging the request; main.py answers 503
# "Database unavailable, please try again".
ENGINE_OPTIONS = {
    "connect_args": {"connect_timeout": get_db_connect_timeout_seconds()},
    "pool_pre_ping": True,
    "pool_timeout": 10,
}

engine = create_engine(get_database_url(), **ENGINE_OPTIONS)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
