"""API-level tests for the business order endpoints, using TestClient with a
real (transaction-rolled-back) database session.

The client override pattern: get_db is swapped for a session bound to an
outer transaction so requests that commit() inside don't actually persist.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import mk_order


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

@pytest.fixture()
def client(db):
    """TestClient whose dependency override reuses the rolled-back session."""
    from app.db import get_db

    def override():
        yield db

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _login(client, email):
    """Log in via /auth/login and keep the session cookie in the client."""
    from app.security import hash_password

    # The user rows are created directly in the test session with a known
    # bcrypt hash, so login is exercised end-to-end.
    resp = client.post("/auth/login", json={"email": email, "password": "pw"})
    assert resp.status_code == 200, resp.text
    return resp


@pytest.fixture()
def business_with_password(db, business_user):
    from app.security import hash_password

    business_user.password_hash = hash_password("pw")
    db.flush()
    return business_user


def _order_payload(key_suffix=""):
    return {
        "customer_name": "Rohit Verma",
        "customer_phone": "9876543210",
        "pickup_address": "Connaught Place, Delhi",
        "pickup_lat": 28.6315,
        "pickup_lng": 77.2167,
        "delivery_address": "Karol Bagh, Delhi",
        "delivery_lat": 28.6519,
        "delivery_lng": 77.19,
        "expected_at": "2026-12-10T18:00:00",
        "priority": "NORMAL",
    }


def test_create_requires_idempotency_key(client, business_with_password):
    _login(client, business_with_password.email)
    r = client.post("/orders", json=_order_payload())
    assert r.status_code == 422  # missing header


def test_create_then_same_key_returns_same_order(client, business_with_password):
    _login(client, business_with_password.email)
    headers = {"Idempotency-Key": "uuid-1234"}

    r1 = client.post("/orders", json=_order_payload(), headers=headers)
    assert r1.status_code == 201
    assert r1.json()["status"] == "PENDING"

    r2 = client.post("/orders", json=_order_payload(), headers=headers)
    assert r2.status_code == 200  # replay, not a new order
    assert r2.json()["id"] == r1.json()["id"]

    # And the list shows exactly ONE order
    lst = client.get("/orders").json()
    assert lst["total"] == 1


def test_create_writes_initial_history_row(client, business_with_password):
    _login(client, business_with_password.email)
    r = client.post("/orders", json=_order_payload(), headers={"Idempotency-Key": "h-1"})
    oid = r.json()["id"]

    detail = client.get(f"/orders/{oid}").json()
    assert len(detail["history"]) == 1
    assert detail["history"][0]["to_status"] == "PENDING"
    assert detail["history"][0]["from_status"] is None


def test_list_is_scoped_and_filters_work(client, db, business_with_password, agent_user):
    _login(client, business_with_password.email)
    mine = mk_order(db, business_with_password.id, key="m1", customer_name="Zara Khan")
    other_business = None
    from app.models import User
    other_business = User(email="other@t.com", password_hash="x", name="Other", role="business")
    db.add(other_business); db.flush()
    mk_order(db, other_business.id, key="o1", customer_name="Secret Person")

    # Scoped list: only mine
    lst = client.get("/orders").json()
    assert lst["total"] == 1
    assert lst["items"][0]["customer_name"] == "Zara Khan"

    # q matches name substring
    lst = client.get("/orders", params={"q": "zara"}).json()
    assert lst["total"] == 1

    # q matches numeric id
    lst = client.get("/orders", params={"q": str(mine.id)}).json()
    assert lst["total"] == 1

    # q with no match
    lst = client.get("/orders", params={"q": "nothing-matches"}).json()
    assert lst["total"] == 0


def test_detail_of_foreign_order_is_404(client, db, business_with_password):
    from app.models import User
    other = User(email="b2@t.com", password_hash="x", name="B2", role="business")
    db.add(other); db.flush()
    foreign = mk_order(db, other.id, key="f1")

    _login(client, business_with_password.email)
    r = client.get(f"/orders/{foreign.id}")
    assert r.status_code == 404


def test_cancel_pending_ok_and_picked_up_blocked(client, db, business_with_password):
    _login(client, business_with_password.email)
    cancellable = mk_order(db, business_with_password.id, key="c1", status="PENDING")
    picked = mk_order(db, business_with_password.id, key="c2", status="PICKED_UP")

    r = client.post(f"/orders/{cancellable.id}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELLED"
    # History shows the cancel
    hist = client.get(f"/orders/{cancellable.id}").json()["history"]
    assert hist[-1]["to_status"] == "CANCELLED"

    r = client.post(f"/orders/{picked.id}/cancel")
    assert r.status_code == 400
    assert "PICKED_UP" in r.json()["detail"]


def test_cancel_foreign_order_is_404(client, db, business_with_password):
    from app.models import User
    other = User(email="b3@t.com", password_hash="x", name="B3", role="business")
    db.add(other); db.flush()
    foreign = mk_order(db, other.id, key="f2", status="PENDING")

    _login(client, business_with_password.email)
    r = client.post(f"/orders/{foreign.id}/cancel")
    assert r.status_code == 404  # isolation BEFORE status checks


def test_pagination(client, db, business_with_password):
    _login(client, business_with_password.email)
    for i in range(5):
        mk_order(db, business_with_password.id, key=f"p{i}")
    page1 = client.get("/orders", params={"page": 1, "page_size": 2}).json()
    page3 = client.get("/orders", params={"page": 3, "page_size": 2}).json()
    assert page1["total"] == 5 and len(page1["items"]) == 2
    assert len(page3["items"]) == 1


def test_role_guard_blocks_agent_from_business_endpoints(client, db, agent_user):
    from app.security import hash_password
    agent_user.password_hash = hash_password("pw")
    db.flush()
    _login(client, agent_user.email)
    r = client.get("/orders")
    assert r.status_code == 403
