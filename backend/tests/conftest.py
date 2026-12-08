"""Shared pytest fixtures.

We use the REAL MariaDB (not SQLite): the assignment engine relies on
SELECT ... FOR UPDATE row locks, which SQLite does not honour. Each test
runs inside a transaction that is rolled back afterwards, so tests never
pollute dev data.

Pattern (standard SQLAlchemy testing recipe):
  connection -> outer transaction -> Session bound to it.
  Tests commit freely inside the session; teardown rolls back the outer
  transaction, discarding everything.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import engine, get_db
from app.models import Agent, Base, User, utcnow


@pytest.fixture(scope="session", autouse=True)
def create_tables():
    """Ensure all tables exist once per test session."""
    Base.metadata.create_all(engine)


@pytest.fixture()
def db():
    connection = engine.connect()
    transaction = connection.begin()
    # join_transaction_mode="create_savepoint": endpoint code may call
    # session.commit() freely — each commit only releases a SAVEPOINT on
    # this connection, and the outer transaction rollback below discards
    # EVERYTHING, so tests never pollute the dev database.
    Session = sessionmaker(
        bind=connection, expire_on_commit=False, future=True,
        join_transaction_mode="create_savepoint",
    )
    session = Session()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db):
    """TestClient whose requests share the test transaction.

    Normally the app would use its own SessionLocal (separate connection),
    which could not see rows created inside this test's uncommitted
    transaction. Overriding get_db routes every request through the same
    session, so a user created in a test is visible to the API immediately.
    """
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def business_user(db):
    u = User(email="biz@test.com", password_hash="x", name="Test Business", role="business")
    db.add(u)
    db.flush()
    return u


@pytest.fixture()
def agent_user(db):
    u = User(email="agent@test.com", password_hash="x", name="Test Agent", role="agent")
    db.add(u)
    db.flush()
    a = Agent(user_id=u.id, lat=28.61, lng=77.21, is_available=True, max_active=3)
    db.add(a)
    db.flush()
    return u


@pytest.fixture()
def admin_user(db):
    u = User(email="admin@test.com", password_hash="x", name="Test Admin", role="admin")
    db.add(u)
    db.flush()
    return u


def mk_order(db, business_id, key=None, status="PENDING", **kw):
    """Small helper for tests: a valid minimal order.

    key defaults to None (NULL idempotency_key bypasses the unique constraint
    in MySQL) so tests can create many orders without key collisions.
    """
    from app.models import Order
    o = Order(
        business_id=business_id,
        customer_name=kw.get("customer_name", "Asha Sharma"),
        customer_phone=kw.get("customer_phone", "9876543210"),
        pickup_address=kw.get("pickup_address", "Connaught Place, Delhi"),
        pickup_lat=kw.get("pickup_lat", 28.6315),
        pickup_lng=kw.get("pickup_lng", 77.2167),
        delivery_address=kw.get("delivery_address", "Karol Bagh, Delhi"),
        delivery_lat=kw.get("delivery_lat", 28.6519),
        delivery_lng=kw.get("delivery_lng", 77.1900),
        expected_at=kw.get("expected_at", utcnow()),
        priority=kw.get("priority", "NORMAL"),
        status=status,
        rejected_agent_ids=kw.get("rejected_agent_ids", []),
        idempotency_key=kw.get("idempotency_key", key),    )
    db.add(o)
    db.flush()
    return o
