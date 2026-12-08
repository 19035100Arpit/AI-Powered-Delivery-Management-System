"""API tests for /agent endpoints: scoped queue, accept/reject, status
transitions, availability toggle, ownership 404s, role guards."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import User
from app.services.assignment import assign_order
from app.services.orders import create_order
from app.schemas import OrderCreate
from app.security import hash_password
from app.constants import PENDING, ASSIGNED
from tests.conftest import mk_order


@pytest.fixture(autouse=True)
def isolated_pool(db):
    """Same isolation as test_assignment: remove seeded demo data."""
    from sqlalchemy import delete
    from app.models import Agent, AssignmentLog, Order
    db.execute(delete(AssignmentLog))
    db.execute(delete(Order))
    db.execute(delete(Agent))
    db.execute(delete(User).where(User.role.in_(["agent", "business"])))
    db.flush()
    yield


@pytest.fixture()
def client(db):
    from app.db import get_db

    def override():
        yield db

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _mk_agent(db, email, lat=28.63, lng=77.22, available=True):
    u = User(email=email, password_hash=hash_password("pw"), name=email, role="agent")
    db.add(u)
    db.flush()
    from app.models import Agent
    a = Agent(user_id=u.id, lat=lat, lng=lng, is_available=available, max_active=3)
    db.add(a)
    db.flush()
    return u


def _login(client, email):
    r = client.post("/auth/login", json={"email": email, "password": "pw"})
    assert r.status_code == 200, r.text


def _payload():
    return OrderCreate(
        customer_name="T", customer_phone="9876543210",
        pickup_address="P", pickup_lat=28.6315, pickup_lng=77.2167,
        delivery_address="D", delivery_lat=28.6519, delivery_lng=77.19,
        expected_at="2026-12-15T18:00:00", priority="NORMAL",
    )


def test_agent_sees_only_own_orders_active_first(client, db, business_user):
    mine = _mk_agent(db, "mine@t.com")
    other = _mk_agent(db, "other@t.com", lat=28.9, lng=77.4)

    o1 = mk_order(db, business_user.id, status=PENDING)
    o1.agent_id = mine.id
    from app.services.status import change_status
    change_status(db, o1, ASSIGNED, actor_id=mine.id)
    o2 = mk_order(db, business_user.id, status=PENDING)
    o2.agent_id = other.id
    change_status(db, o2, ASSIGNED, actor_id=other.id)

    _login(client, mine.email)
    r = client.get("/agent/orders")
    assert r.status_code == 200
    ids = [o["id"] for o in r.json()]
    assert ids == [o1.id]  # other agent's order invisible


def test_accept_reject_and_status_transitions(client, db, business_user):
    a = _mk_agent(db, "flow@t.com")
    order = mk_order(db, business_user.id, status=PENDING)
    assign_order(db, order.id)
    assert order.agent_id == a.id

    _login(client, a.email)

    # ASSIGNED -> ACCEPTED
    r = client.post(f"/agent/orders/{order.id}/accept")
    assert r.status_code == 200 and r.json()["status"] == "ACCEPTED"

    # ACCEPTED -> PICKED_UP
    r = client.post(f"/agent/orders/{order.id}/status", json={"status": "PICKED_UP"})
    assert r.status_code == 200 and r.json()["status"] == "PICKED_UP"

    # PICKED_UP -> DELIVERED
    r = client.post(f"/agent/orders/{order.id}/status", json={"status": "DELIVERED"})
    assert r.status_code == 200 and r.json()["status"] == "DELIVERED"

    # DELIVERED is terminal -> any further move is 400
    r = client.post(f"/agent/orders/{order.id}/status", json={"status": "DELIVERY_FAILED"})
    assert r.status_code == 400


def test_invalid_transitions_rejected(client, db, business_user):
    a = _mk_agent(db, "invalid@t.com")
    order = mk_order(db, business_user.id, status=PENDING)
    assign_order(db, order.id)

    _login(client, a.email)
    # ASSIGNED -> PICKED_UP directly is illegal (must accept first)
    r = client.post(f"/agent/orders/{order.id}/status", json={"status": "PICKED_UP"})
    assert r.status_code == 400
    assert "accept" in r.json()["detail"].lower()

    # ASSIGNED -> DELIVERED illegal
    r = client.post(f"/agent/orders/{order.id}/status", json={"status": "DELIVERED"})
    assert r.status_code == 400


def test_reject_returns_order_to_pool_and_reassigns(client, db, business_user):
    a = _mk_agent(db, "rej@t.com")
    b = _mk_agent(db, "receiver@t.com", lat=28.9, lng=77.4)  # farther
    order = mk_order(db, business_user.id, status=PENDING)
    assign_order(db, order.id)
    assert order.agent_id == a.id

    _login(client, a.email)
    r = client.post(f"/agent/orders/{order.id}/reject")
    assert r.status_code == 200
    body = r.json()
    # After rejection the order was reassigned to b (the only other agent)
    assert body["status"] == "ASSIGNED"
    assert body["agent_id"] == b.id
    assert a.id in (body.get("rejected_agent_ids") or [])


def test_foreign_order_action_is_404(client, db, business_user):
    a = _mk_agent(db, "honest@t.com")
    b = _mk_agent(db, "owner@t.com", lat=28.9, lng=77.4)
    order = mk_order(db, business_user.id, status=PENDING)
    order.agent_id = b.id
    from app.services.status import change_status
    change_status(db, order, ASSIGNED, actor_id=b.id)

    _login(client, a.email)
    for path in ("accept", "reject"):
        r = client.post(f"/agent/orders/{order.id}/{path}")
        assert r.status_code == 404  # never 403: no existence confirmation
    r = client.post(f"/agent/orders/{order.id}/status", json={"status": "PICKED_UP"})
    assert r.status_code == 404


def test_availability_toggle_offline_reassigns(client, db, business_user):
    a = _mk_agent(db, "going@t.com")
    b = _mk_agent(db, "stays@t.com", lat=28.9, lng=77.4)
    o1 = mk_order(db, business_user.id, status=PENDING)
    o1.agent_id = a.id
    from app.services.status import change_status
    change_status(db, o1, ASSIGNED, actor_id=a.id)

    _login(client, a.email)
    r = client.post("/agent/availability", json={"is_available": False})
    assert r.status_code == 200

    # o1 was ASSIGNED to a; now it must be reassigned to b (a is offline).
    assert o1.status == ASSIGNED
    assert o1.agent_id == b.id
    assert a.id in (o1.rejected_agent_ids or []) or o1.agent_id != a.id

    r = client.post("/agent/availability", json={"is_available": True})
    assert r.status_code == 200


def test_business_cannot_call_agent_endpoints(client, db, business_user):
    business_user.password_hash = hash_password("pw")
    db.flush()
    r = client.post("/auth/login", json={"email": business_user.email, "password": "pw"})
    assert r.status_code == 200
    assert client.get("/agent/orders").status_code == 403
    assert client.post("/agent/availability", json={"is_available": False}).status_code == 403
