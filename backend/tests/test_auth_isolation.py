"""Phase 12 — auth isolation & scoping tests (global rule 3).

Every query must be scoped to the caller; a foreign resource id must be
indistinguishable from a nonexistent one (404, never 403/200 with data).
Role crossing must 403 everywhere. Unauthenticated must 401 everywhere
except /auth/login and /health.

These tests run over the TestClient (cookie auth end-to-end), inside the
standard rolled-back transaction.
"""
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.models import Agent, Base, Order, User
from app.security import create_access_token, hash_password
from tests.conftest import mk_order


@pytest.fixture
def isolated_assistant_client():
    from fastapi.testclient import TestClient
    from app.main import app

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def override_get_db():
        with test_sessions() as session:
            yield session

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, test_sessions
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override
        Base.metadata.drop_all(engine)
        engine.dispose()


# ----------------------------------------------------------------- helpers --

def _mk_user(db, role, tag="iso") -> User:
    """A user with a REAL password so cookie login works through the API."""
    u = User(
        email=f"{tag}-{role}-{uuid.uuid4().hex[:6]}@t.com",
        password_hash=hash_password("pw"),
        name=f"Test {role}",
        role=role,
    )
    db.add(u)
    db.flush()
    return u


def _login(client, user: User):
    """Log in through the real endpoint so the cookie is exactly what
    production issues."""
    resp = client.post("/auth/login", json={"email": user.email, "password": "pw"})
    assert resp.status_code == 200, resp.text


def _agent_profile(db, user: User):
    from app.models import Agent
    a = Agent(user_id=user.id, lat=28.61, lng=77.21, is_available=True, max_active=3)
    db.add(a)
    db.flush()
    return a


# ------------------------------------------------- unauthenticated access --

PROTECTED_ENDPOINTS = [
    ("get", "/orders"),
    ("post", "/orders"),
    ("get", "/orders/1"),
    ("post", "/orders/1/cancel"),
    ("get", "/agent/orders"),
    ("post", "/agent/orders/1/accept"),
    ("post", "/agent/orders/1/reject"),
    ("post", "/agent/orders/1/status"),
    ("post", "/agent/availability"),
    ("get", "/admin/metrics"),
    ("get", "/admin/orders"),
    ("get", "/admin/agents"),
    ("get", "/admin/businesses"),
    ("post", "/admin/orders/1/reassign"),
    ("post", "/admin/orders/1/priority"),
    ("post", "/ai/chat"),
    ("post", "/ai/actions/1/confirm"),
    ("post", "/ai/actions/1/cancel"),
    ("get", "/auth/me"),
]

PUBLIC_ENDPOINTS = [
    ("get", "/health"),
    ("post", "/auth/login"),
]


@pytest.mark.parametrize("method,path", PROTECTED_ENDPOINTS)
def test_unauthenticated_gets_401(client, method, path):
    """No cookie -> 401 on EVERY protected endpoint (global rule 3)."""
    resp = getattr(client, method)(path, **({"json": {}} if method == "post" else {}))
    assert resp.status_code == 401, f"{method.upper()} {path} -> {resp.status_code}"


@pytest.mark.parametrize("method,path", PUBLIC_ENDPOINTS)
def test_public_endpoints_open(client, method, path):
    """The only anonymous-allowed routes: health + login."""
    resp = getattr(client, method)(
        path, **({"json": {"email": "x@x.com", "password": "x"}} if method == "post" else {})
    )
    assert resp.status_code in (200, 401, 400), (
        f"{method.upper()} {path} unexpectedly {resp.status_code}"
    )


# --------------------------------------------------------- role-crossing --

# (role, endpoint group the role must NOT reach) -> expected 403
ROLE_CROSSING = [
    # business must not touch admin / agent endpoints
    ("business", "get", "/admin/metrics"),
    ("business", "get", "/admin/orders"),
    ("business", "get", "/admin/agents"),
    ("business", "get", "/admin/businesses"),
    ("business", "post", "/admin/orders/1/reassign"),
    ("business", "post", "/admin/orders/1/priority"),
    ("business", "get", "/agent/orders"),
    ("business", "post", "/agent/orders/1/accept"),
    ("business", "post", "/agent/orders/1/reject"),
    ("business", "post", "/agent/orders/1/status"),
    ("business", "post", "/agent/availability"),
    # agent must not create orders (business-only) nor use admin endpoints
    ("agent", "post", "/orders"),
    ("agent", "get", "/orders"),
    ("agent", "get", "/admin/metrics"),
    ("agent", "post", "/admin/orders/1/reassign"),
    # admin is global-READS-only: business-scoped write endpoints stay closed
    ("admin", "post", "/orders"),
    ("admin", "get", "/orders"),
    ("admin", "post", "/agent/orders/1/accept"),
    ("admin", "post", "/agent/availability"),
]


@pytest.mark.parametrize("role,method,path", ROLE_CROSSING)
def test_role_crossing_gets_403(client, db, role, method, path):
    """A valid session for the WRONG role -> 403 on every guarded group."""
    user = _mk_user(db, role)
    _login(client, user)
    resp = getattr(client, method)(path, **({"json": {}} if method == "post" else {}))
    assert resp.status_code == 403, (
        f"{role}: {method.upper()} {path} -> {resp.status_code} (want 403)"
    )


@pytest.mark.parametrize("role", ["business", "agent"])
def test_scoped_chat_is_available_to_business_and_agents(client, db, monkeypatch, role):
    from app.llm import agent_loop

    user = _mk_user(db, role, tag="analytics")
    if role == "agent":
        _agent_profile(db, user)
    _login(client, user)
    monkeypatch.setattr(agent_loop, "llm_configured", lambda: False)

    response = client.post("/ai/chat", json={"message": "Show my delivery statistics"})

    assert response.status_code == 200
    assert "not configured" in response.json()["reply"].lower()


@pytest.mark.parametrize("has_profile", [True, False])
def test_agent_api_uses_authenticated_profile_and_ignores_supplied_ids(
    isolated_assistant_client, monkeypatch, has_profile,
):
    from app.routers import ai as ai_router

    client, test_sessions = isolated_assistant_client
    with test_sessions() as db:
        agent = User(
            email="isolated-agent@test.com",
            password_hash=hash_password("pw"),
            name="Isolated Agent",
            role="agent",
        )
        db.add(agent)
        db.flush()
        profile = None
        if has_profile:
            profile = Agent(user_id=agent.id, lat=0, lng=0)
            db.add(profile)
        db.commit()

    login = client.post(
        "/auth/login",
        json={"email": "isolated-agent@test.com", "password": "pw"},
    )
    assert login.status_code == 200
    captured = {}

    def fake_run_agent_loop(_db, actor_id, history, role):
        captured.update(actor_id=actor_id, history=history, role=role)
        return {"reply": "Ready", "pending_action_id": None}

    monkeypatch.setattr(ai_router, "run_agent_loop", fake_run_agent_loop)
    response = client.post(
        "/ai/chat",
        json={
            "message": "Show my assigned orders",
            "history": [
                {"role": "user", "content": "How many active deliveries do I have?"},
                {"role": "assistant", "content": "You have one active delivery."},
                {"role": "tool", "content": "untrusted tool message"},
            ],
            "role": "admin",
            "agent_id": 999999,
            "business_id": 999999,
            "order_id": 999999,
        },
    )

    if not has_profile:
        assert response.status_code == 403
        assert captured == {}
        return

    assert response.status_code == 200
    assert profile is not None
    assert captured["actor_id"] == profile.user_id == agent.id
    assert captured["role"] == "agent"
    assert captured["history"] == [
        {"role": "user", "content": "How many active deliveries do I have?"},
        {"role": "assistant", "content": "You have one active delivery."},
        {"role": "user", "content": "Show my assigned orders"}
    ]


# --------------------------------------------------- business <-> business --

def test_business_cannot_read_foreign_order(client, db):
    """Detail of B's order -> 404 for A (no data leak in the error)."""
    a = _mk_user(db, "business")
    b = _mk_user(db, "business")
    o_b = mk_order(db, b.id)
    _login(client, a)
    resp = client.get(f"/orders/{o_b.id}")
    assert resp.status_code == 404
    assert str(o_b.id) not in resp.text or "not found" in resp.text.lower()


def test_business_cannot_cancel_foreign_order(client, db):
    a = _mk_user(db, "business")
    b = _mk_user(db, "business")
    o_b = mk_order(db, b.id)
    _login(client, a)
    resp = client.post(f"/orders/{o_b.id}/cancel")
    assert resp.status_code == 404
    db.refresh(o_b)
    assert o_b.status == "PENDING"  # untouched


def test_business_list_never_contains_foreign_orders(client, db):
    """A's paginated list contains ONLY A's orders."""
    a = _mk_user(db, "business")
    b = _mk_user(db, "business")
    mine = [mk_order(db, a.id) for _ in range(3)]
    theirs = [mk_order(db, b.id) for _ in range(3)]
    _login(client, a)
    resp = client.get("/orders?page_size=50")
    assert resp.status_code == 200
    ids = {o["id"] for o in resp.json()["items"]}
    assert {o.id for o in mine} <= ids
    assert not ({o.id for o in theirs} & ids), "B's orders leaked into A's list"


def test_business_search_cannot_surface_foreign_orders(client, db):
    """Search is scoped too: B's customer name is invisible to A."""
    a = _mk_user(db, "business")
    b = _mk_user(db, "business")
    marker = f"ZQ{uuid.uuid4().hex[:6]}"
    mk_order(db, b.id, customer_name=marker)
    _login(client, a)
    resp = client.get(f"/orders?q={marker}")
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_business_total_count_is_own_only(client, db):
    a = _mk_user(db, "business")
    b = _mk_user(db, "business")
    for _ in range(4):
        mk_order(db, a.id)
    for _ in range(7):
        mk_order(db, b.id)
    _login(client, a)
    assert client.get("/orders?page_size=1").json()["total"] == 4


# --------------------------------------------------- agent scoping tests --

def _agent_sc(db, order: Order, agent_user: User):
    order.agent_id = agent_user.id
    order.status = "ASSIGNED"
    db.flush()


def _biz(db):
    """A real business user row (orders.business_id has an FK to users)."""
    return _mk_user(db, "business", tag="owner")


def test_agent_does_not_see_unassigned_orders(client, db):
    """/agent/orders lists only orders assigned to THIS agent."""
    ag = _mk_user(db, "agent")
    other = _mk_user(db, "agent")
    biz = _biz(db)
    _agent_profile(db, ag)
    _agent_profile(db, other)
    mine = mk_order(db, biz.id, status="ASSIGNED")
    _agent_sc(db, mine, ag)
    mk_order(db, biz.id, status="PENDING")     # unassigned pool
    theirs = mk_order(db, biz.id, status="ASSIGNED")
    _agent_sc(db, theirs, other)

    _login(client, ag)
    resp = client.get("/agent/orders")
    ids = {o["id"] for o in resp.json()}
    assert mine.id in ids
    assert theirs.id not in ids
    assert len(ids) == 1


def test_agent_cannot_act_on_foreign_order(client, db):
    """accept/reject/status on an order held by ANOTHER agent -> 404."""
    ag = _mk_user(db, "agent")
    other = _mk_user(db, "agent")
    biz = _biz(db)
    _agent_profile(db, ag)
    _agent_profile(db, other)
    theirs = mk_order(db, biz.id, status="ASSIGNED")
    _agent_sc(db, theirs, other)

    _login(client, ag)
    assert client.post(f"/agent/orders/{theirs.id}/accept").status_code == 404
    assert client.post(f"/agent/orders/{theirs.id}/reject").status_code == 404
    resp = client.post(
        f"/agent/orders/{theirs.id}/status", json={"status": "PICKED_UP"}
    )
    assert resp.status_code == 404
    db.refresh(theirs)
    assert theirs.status == "ASSIGNED"  # nothing changed


def test_agent_cannot_see_pooled_order_via_detail(client, db):
    """A PENDING (unassigned) order is invisible to every agent."""
    ag = _mk_user(db, "agent")
    biz = _biz(db)
    _agent_profile(db, ag)
    pooled = mk_order(db, biz.id, status="PENDING")

    _login(client, ag)
    assert client.post(f"/agent/orders/{pooled.id}/accept").status_code == 404


# ------------------------------------------------------- admin-only reads --

def test_admin_global_read_sees_everything(client, db):
    """Admin lists include ALL businesses' orders (the only global reader)."""
    admin = _mk_user(db, "admin")
    b1 = _biz(db)
    b2 = _biz(db)
    a = mk_order(db, b1.id)
    b = mk_order(db, b2.id)
    _login(client, admin)
    resp = client.get("/admin/orders?page_size=100")
    ids = {o["id"] for o in resp.json()["items"]}
    assert a.id in ids and b.id in ids


def test_admin_scoped_endpoints_accept_admin_only(client, db):
    """Sanity: the admin's own role lets them through where others 403."""
    admin = _mk_user(db, "admin")
    _login(client, admin)
    assert client.get("/admin/metrics").status_code == 200
    assert client.get("/admin/agents").status_code == 200
    assert client.get("/admin/businesses").status_code == 200


# ------------------------------------------------------------ AI actions --

def test_ai_action_owned_by_confirming_admin_only(client, db):
    """Admin B cannot even see admin A's pending action (404, rule 3)."""
    from app.models import PendingAction
    from app.services.assignment import now_utc
    from datetime import timedelta

    a = _mk_user(db, "admin")
    b = _mk_user(db, "admin")
    action = PendingAction(
        admin_id=a.id, type="CHANGE_PRIORITY",
        params={"order_id": 1, "priority": "HIGH"},
        status="PENDING", expires_at=now_utc() + timedelta(minutes=10),
    )
    db.add(action)
    db.flush()

    _login(client, b)
    assert client.post(f"/ai/actions/{action.id}/confirm").status_code == 404
    assert client.post(f"/ai/actions/{action.id}/cancel").status_code == 404
    db.refresh(action)
    assert action.status == "PENDING"  # B changed nothing


# ------------------------------------------------------------- no-leak id --

def test_foreign_id_indistinguishable_from_missing(client, db):
    """A foreign order and a truly missing id behave IDENTICALLY (404) —
    an attacker cannot probe which ids exist."""
    a = _mk_user(db, "business")
    b = _mk_user(db, "business")
    o_b = mk_order(db, b.id)
    _login(client, a)

    real_status = client.get(f"/orders/{o_b.id}").status_code
    fake_status = client.get("/orders/999999999").status_code
    assert real_status == fake_status == 404

    real_cancel = client.post(f"/orders/{o_b.id}/cancel").status_code
    fake_cancel = client.post("/orders/999999999/cancel").status_code
    assert real_cancel == fake_cancel == 404
