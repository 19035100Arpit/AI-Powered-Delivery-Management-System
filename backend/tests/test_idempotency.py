"""Basic idempotency tests at the service level (Phase 4); the concurrency
suite in Phase 7 proves the same guarantee under racing requests."""
import pytest

from app.schemas import OrderCreate
from app.services.orders import create_order
from tests.conftest import mk_order as _unused  # noqa: F401 (conftest import check)



@pytest.fixture(autouse=True)
def no_seeded_agents(db):
    """Phase 6: order creation auto-assigns. These tests assume PENDING
    creation, so hide seeded demo agents inside the test transaction."""
    from sqlalchemy import delete
    from app.models import AssignmentLog, Order, Agent, User as U
    db.execute(delete(AssignmentLog))
    db.execute(delete(Order))
    db.execute(delete(Agent))
    db.execute(delete(U).where(U.role == "agent"))
    db.flush()
    yield

def _payload():
    return OrderCreate(
        customer_name="Neha Gupta",
        customer_phone="9876500000",
        pickup_address="Saket, Delhi",
        pickup_lat=28.5245,
        pickup_lng=77.2066,
        delivery_address="Dwarka, Delhi",
        delivery_lat=28.5921,
        delivery_lng=77.0460,
        expected_at="2026-12-09T18:00:00",
        priority="HIGH",
    )


def test_same_key_returns_existing_not_duplicate(db, business_user):
    o1, created1 = create_order(db, business_user, _payload(), "key-abc")
    db.commit()

    o2, created2 = create_order(db, business_user, _payload(), "key-abc")

    assert created1 is True and created2 is False
    assert o1.id == o2.id


def test_different_key_creates_new_order(db, business_user):
    create_order(db, business_user, _payload(), "key-1")
    o2, created = create_order(db, business_user, _payload(), "key-2")
    assert created is True
    assert o2.id is not None


def test_missing_key_refused(db, business_user):
    with pytest.raises(ValueError):
        create_order(db, business_user, _payload(), "")


def test_created_order_starts_pending_with_history(db, business_user):
    o, _ = create_order(db, business_user, _payload(), "key-hist")
    db.flush()
    assert o.status == "PENDING"
    assert len(o.history) == 1
    assert o.history[0].from_status is None

# Phase 7: the RACING idempotency test (two threads, one key, one order row)
# lives in tests/test_concurrency.py::test_same_key_concurrent_creates_one_order
# — it needs real committed data on separate connections, which the
# shared-transaction fixture here (used by the autouse no_seeded_agents
# fixture) cannot provide.
