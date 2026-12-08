"""Phase 2 smoke test: models create the six tables and enforce the
idempotency unique constraint. Run: pytest tests/test_schema.py -q"""
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.models import Agent, Base, Order, User, utcnow


EXPECTED_TABLES = {
    "users", "agents", "orders", "order_status_history", "assignment_logs", "pending_actions",
}


def _make_business(db, email="biz@test.com"):
    u = User(email=email, password_hash="x", name="Biz", role="business")
    db.add(u)
    db.flush()
    return u


def _make_order(db, business_id, key):
    o = Order(
        business_id=business_id,
        customer_name="A", customer_phone="9999999999",
        pickup_address="P", pickup_lat=28.6, pickup_lng=77.2,
        delivery_address="D", delivery_lat=28.7, delivery_lng=77.3,
        expected_at=utcnow(), priority="NORMAL", status="PENDING",
        rejected_agent_ids=[], idempotency_key=key,
    )
    db.add(o)
    return o


def test_create_all_is_idempotent_and_complete(db):
    # db fixture already ran create_all once; run it again — must be a no-op.
    from app.models import Base
    from app.db import engine
    Base.metadata.create_all(engine)

    tables = set(inspect(engine).get_table_names())
    assert EXPECTED_TABLES.issubset(tables)


def test_duplicate_business_idempotency_key_rejected(db):
    biz = _make_business(db)
    _make_order(db, biz.id, "key-1")
    db.flush()  # first insert is fine

    _make_order(db, biz.id, "key-1")  # same (business_id, idempotency_key)
    with pytest.raises(IntegrityError):
        db.flush()


def test_same_key_different_business_allowed(db):
    b1 = _make_business(db, "b1@test.com")
    b2 = _make_business(db, "b2@test.com")
    _make_order(db, b1.id, "shared-key")
    _make_order(db, b2.id, "shared-key")
    db.flush()  # uniqueness is per (business_id, key), not global


def test_pending_order_needs_no_agent_and_history_is_optional(db):
    biz = _make_business(db, "b3@test.com")
    o = _make_order(db, biz.id, "k3")
    db.flush()
    assert o.id is not None and o.agent_id is None


def test_agent_defaults(db):
    u = User(email="ag@test.com", password_hash="x", name="Ag", role="agent")
    db.add(u)
    db.flush()
    a = Agent(user_id=u.id, lat=28.6, lng=77.2)
    db.add(a)
    db.flush()
    assert a.is_available is True and a.max_active == 3
