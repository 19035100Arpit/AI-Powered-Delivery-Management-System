"""Phase 8 API tests: admin endpoints — role guard, metrics shape,
reassign/priority over HTTP (400 mapping), businesses/agents lists.
"""
import pytest

from tests.conftest import mk_order


@pytest.fixture(autouse=True)
def no_seeded_agents(db):
    from sqlalchemy import delete
    from app.models import AssignmentLog, Agent, Order, User as U
    db.execute(delete(AssignmentLog))
    db.execute(delete(Order))
    db.execute(delete(Agent))
    db.execute(delete(U).where(U.role == "agent"))
    db.flush()
    yield


@pytest.fixture(autouse=True)
def only_test_businesses(db):
    """The seeded demo businesses (business1..3@demo.com) are committed rows
    invisible to /admin/businesses assertions — hide them inside the test
    transaction (the demo data is restored after rollback)."""
    from sqlalchemy import delete
    from app.models import User as U
    db.execute(delete(U).where(U.email.like("%@demo.com")))
    db.flush()
    yield


@pytest.fixture()
def client(db):
    from app.db import get_db
    from fastapi.testclient import TestClient
    from app.main import app

    def override():
        yield db

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _make_users(db):
    """admin + business + 2 agents with real password 'pw' for login."""
    from app.models import Agent as A, User as U
    from app.security import hash_password

    admin = U(email="a8@t.com", password_hash=hash_password("pw"), name="Admin", role="admin")
    biz = U(email="b8@t.com", password_hash=hash_password("pw"), name="Biz", role="business")
    db.add_all([admin, biz]); db.flush()

    a1 = U(email="ag8-1@t.com", password_hash=hash_password("pw"), name="Ag1", role="agent")
    a2 = U(email="ag8-2@t.com", password_hash=hash_password("pw"), name="Ag2", role="agent")
    db.add_all([a1, a2]); db.flush()
    db.add_all([
        A(user_id=a1.id, lat=28.61, lng=77.21, is_available=True, max_active=3),
        A(user_id=a2.id, lat=28.62, lng=77.22, is_available=False, max_active=3),
    ]); db.flush()
    return admin, biz, a1, a2


def _login(client, email):
    r = client.post("/auth/login", json={"email": email, "password": "pw"})
    assert r.status_code == 200, r.text


def test_admin_role_guard(client, db):
    admin, biz, a1, a2 = _make_users(db)
    _login(client, biz.email)
    r = client.get("/admin/metrics")
    assert r.status_code == 403
    r = client.post("/admin/orders/1/reassign", json={"agent_id": 1})
    assert r.status_code == 403

    _login(client, admin.email)
    assert client.get("/admin/metrics").status_code == 200


def test_metrics_endpoint_shape(client, db):
    admin, biz, a1, a2 = _make_users(db)
    _login(client, admin.email)
    m = client.get("/admin/metrics").json()
    for key in ["total_orders", "pending_orders", "active_orders", "completed_orders",
                "failed_orders", "delayed_orders", "available_agents", "workload"]:
        assert key in m
    assert isinstance(m["workload"], list)


def test_admin_orders_filters_and_scoping(client, db):
    admin, biz, a1, a2 = _make_users(db)
    o = mk_order(db, biz.id, status="PENDING", customer_name="Priya Nair")
    mk_order(db, biz.id, status="DELIVERED", customer_name="Other One")

    _login(client, admin.email)
    lst = client.get("/admin/orders").json()
    assert lst["total"] == 2
    lst = client.get("/admin/orders", params={"q": "priya"}).json()
    assert lst["total"] == 1
    lst = client.get("/admin/orders", params={"status": "DELIVERED"}).json()
    assert lst["total"] == 1

    detail = client.get(f"/admin/orders/{o.id}")
    assert detail.status_code == 200 and detail.json()["id"] == o.id
    assert client.get("/admin/orders/999999").status_code == 404


def test_admin_order_group_and_delayed_filters_match_metrics(client, db):
    from datetime import timedelta
    from app.models import utcnow

    admin, biz, a1, a2 = _make_users(db)
    future = utcnow() + timedelta(days=1)
    for order_status in ("PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP"):
        mk_order(db, biz.id, status=order_status, expected_at=future)
    mk_order(db, biz.id, status="DELIVERED", expected_at=utcnow() - timedelta(days=1))
    mk_order(db, biz.id, status="CANCELLED", expected_at=utcnow() - timedelta(days=1))
    mk_order(db, biz.id, status="DELIVERY_FAILED", expected_at=utcnow() - timedelta(days=1))
    delayed = mk_order(
        db, biz.id, status="ASSIGNED",
        expected_at=utcnow() - timedelta(hours=1),
    )
    delayed.agent_id = a1.id

    _login(client, admin.email)
    all_orders = client.get("/admin/orders").json()
    active = client.get("/admin/orders", params={"status": "ACTIVE"}).json()
    assert active["total"] == 4
    assert {order["status"] for order in active["items"]} == {
        "ASSIGNED", "ACCEPTED", "PICKED_UP",
    }

    failed = client.get("/admin/orders", params={"status": "FAILED_CANCELLED"}).json()
    assert failed["total"] == 2
    assert {order["status"] for order in failed["items"]} == {
        "CANCELLED", "DELIVERY_FAILED",
    }

    delayed_orders = client.get("/admin/orders", params={"delayed": "true"}).json()
    metrics = client.get("/admin/metrics").json()
    completed = client.get("/admin/orders", params={"status": "DELIVERED"}).json()
    assert all_orders["total"] == metrics["total_orders"]
    assert active["total"] == metrics["active_orders"]
    assert completed["total"] == metrics["completed_orders"]
    assert failed["total"] == metrics["failed_orders"]
    assert delayed_orders["total"] == metrics["delayed_orders"]
    assert [order["id"] for order in delayed_orders["items"]] == [delayed.id]


def test_agents_and_businesses_lists(client, db):
    admin, biz, a1, a2 = _make_users(db)
    _login(client, admin.email)
    agents = client.get("/admin/agents").json()
    assert len(agents) == 2
    assert {a["agent_id"] for a in agents} == {a1.id, a2.id}
    assert all("active_orders" in a and "max_active" in a for a in agents)
    available = client.get("/admin/agents", params={"available": "true"}).json()
    assert [agent["agent_id"] for agent in available] == [a1.id]
    assert client.get("/admin/agents", params={"available": "false"}).json()[0]["agent_id"] == a2.id
    assert len(available) == client.get("/admin/metrics").json()["available_agents"]
    businesses = client.get("/admin/businesses").json()
    assert [b["id"] for b in businesses] == [biz.id]
    assert all("password_hash" not in b for b in businesses)


def test_reassign_endpoint_400_and_success(client, db):
    admin, biz, a1, a2 = _make_users(db)
    o = mk_order(db, biz.id, status="ASSIGNED", agent_id=a1.id)
    delivered = mk_order(db, biz.id, status="DELIVERED", agent_id=a1.id)

    _login(client, admin.email)
    # offline agent -> 400
    r = client.post(f"/admin/orders/{o.id}/reassign", json={"agent_id": a2.id})
    assert r.status_code == 400 and "not available" in r.json()["detail"]
    # terminal order -> 400
    r = client.post(f"/admin/orders/{delivered.id}/reassign", json={"agent_id": a1.id})
    assert r.status_code == 400
    # success: bring a2 online, then reassign to it
    from app.models import Agent
    db.get(Agent, a2.id).is_available = True
    db.flush()
    r = client.post(f"/admin/orders/{o.id}/reassign", json={"agent_id": a2.id})
    assert r.status_code == 200, r.text
    assert r.json()["agent_id"] == a2.id


def test_priority_endpoint(client, db):
    admin, biz, a1, a2 = _make_users(db)
    o = mk_order(db, biz.id, status="PENDING")
    _login(client, admin.email)
    r = client.post(f"/admin/orders/{o.id}/priority", json={"priority": "HIGH"})
    assert r.status_code == 200 and r.json()["priority"] == "HIGH"
    r = client.post(f"/admin/orders/{o.id}/priority", json={"priority": "HIGH"})
    assert r.status_code == 400 and "already" in r.json()["detail"]
