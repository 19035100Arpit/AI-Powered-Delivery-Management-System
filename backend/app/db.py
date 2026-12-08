"""Database engine and session management.

One engine per process; `get_db` yields a session per request and always
closes it. Services receive the session so a whole request can share one
transaction (important for `change_status` and the assignment engine).
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

# check_same_thread etc. not needed for pymysql; pool_pre_ping avoids
# stale connections after the DB restarts.
engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
