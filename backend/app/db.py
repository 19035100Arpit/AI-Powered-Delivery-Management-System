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
#
# isolation_level="READ COMMITTED" (Phase 7 finding): MariaDB 11.8 enables
# innodb_snapshot_isolation by default, so under REPEATABLE READ a
# read-then-lock sequence can fail with "error 1020: record has changed
# since last read" when another request committed in between. Our engine
# is written lock-first (SELECT ... FOR UPDATE), which needs each statement
# to see the LATEST committed rows. READ COMMITTED does exactly that — and
# it is also the default isolation level of Postgres/Supabase in production,
# so dev and prod behave identically.
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
    isolation_level="READ COMMITTED",
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
