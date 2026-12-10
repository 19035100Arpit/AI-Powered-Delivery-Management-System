"""Phase 8 tests: admin metrics (Section 8 delayed logic), workload table,
manual reassignment rules, priority change. Real MariaDB through the
transaction-rollback fixture; seeded demo agents hidden by the autouse
no_seeded_agents fixture below.
"""
import pytest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from sqlalchemy import event

from app.constants import ASSIGNED, PENDING
from app.services.admin import AdminActionError, change_priority, reassign_order
from app.services.metrics import admin_metrics, is_delayed, workload_per_agent
from tests.conftest import mk_order


@pytest.fixture(autouse=True)
def no_seeded_agents(db):
    """Hide the seeded demo agents/orders inside the test transaction so
    metric counts reflect exactly what the test constructs."""
    from sqlalchemy import delete
    from app.models import AssignmentLog, Agent, Order, User as U
    db.execute(delete(AssignmentLog))
    db.execute(delete(Order))
    db.execute(delete(Agent))
    db.execute(delete(U).where(U.role == "agent"))
    db.flush()
    yield


# ----------------------------------------------------------------- helpers --

def _agent(db, i=0, available=True, max_active=3, lat=28.61, lng=77.21):
    from app.models import Agent as A, User as U
    u = U(email=f"m8-agent{i}@t.com", password_hash="x", name=f"Agent {i}", role="agent")
    db.add(u); db.flush()
    a = A(user_id=u.id, lat=lat, lng=lng, is_available=available, max_active=max_active)
    db.add(a); db.flush()
    return u


def _biz(db):
    from app.models import User as U
    u = U(email="m8-biz@t.com", password_hash="x", name="Biz", role="business")
    db.add(u); db.flush()
    return u


def _order(db, business_id, status="PENDING", agent_id=None, priority="NORMAL",
           hours_ahead=24, pickup=(28.6315, 77.2167), delivery=(28.6519, 77.19)):
    """mk_order wrapper: expected_at N hours in the future; helper coords.
    mk_order does not take agent_id, so set it explicitly afterwards."""
    from app.models import utcnow
    o = mk_order(
        db, business_id, status=status, priority=priority,
        pickup_lat=pickup[0], pickup_lng=pickup[1],
        delivery_lat=delivery[0], delivery_lng=delivery[1],
        expected_at=utcnow() + timedelta(hours=hours_ahead),
    )
    o.agent_id = agent_id
    db.flush()
    return o


# ------------------------------------------------------------------ metrics --

def test_metrics_counts_match_fixture(db):
    """All 8 numbers vs a constructed state: 2 PENDING, 1 ASSIGNED, 1
    ACCEPTED, 1 PICKED_UP, 2 DELIVERED, 1 CANCELLED, 1 DELIVERY_FAILED;
    1 available agent, 1 offline."""
    biz = _biz(db)
    a1 = _agent(db, 1, available=True)
    a2 = _agent(db, 2, available=False)

    _order(db, biz.id, status="PENDING")
    _order(db, biz.id, status="PENDING")
    _order(db, biz.id, status="ASSIGNED", agent_id=a1.id)
    _order(db, biz.id, status="ACCEPTED", agent_id=a1.id)
    _order(db, biz.id, status="PICKED_UP", agent_id=a1.id)
    _order(db, biz.id, status="DELIVERED", agent_id=a1.id)
    _order(db, biz.id, status="DELIVERED", agent_id=a1.id)
    _order(db, biz.id, status="CANCELLED")
    _order(db, biz.id, status="DELIVERY_FAILED", agent_id=a1.id)

    m = admin_metrics(db)
    assert m["total_orders"] == 9
    assert m["pending_orders"] == 2
    assert m["active_orders"] == 3          # ASSIGNED + ACCEPTED + PICKED_UP
    assert m["completed_orders"] == 2
    assert m["failed_orders"] == 2          # DELIVERY_FAILED + CANCELLED
    assert m["available_agents"] == 1
    assert len(m["workload"]) == 2
    w1 = next(w for w in m["workload"] if w["agent_id"] == a1.id)
    assert w1["active_orders"] == 3 and w1["max_active"] == 3
    w2 = next(w for w in m["workload"] if w["agent_id"] == a2.id)
    assert w2["active_orders"] == 0 and w2["is_available"] is False


def test_workload_and_metrics_use_constant_database_round_trips(db):
    biz = _biz(db)
    agents = [_agent(db, i) for i in range(5)]
    for i, agent in enumerate(agents):
        for _ in range(i % 3):
            _order(db, biz.id, status="ASSIGNED", agent_id=agent.id)

    connection = db.connection()
    statements = []

    def record_statement(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(connection, "before_cursor_execute", record_statement)
    try:
        workloads = workload_per_agent(db)
        workload_statement_count = len(statements)
        statements.clear()
        metrics = admin_metrics(db)
        metrics_statement_count = len(statements)
    finally:
        event.remove(connection, "before_cursor_execute", record_statement)

    assert workload_statement_count == 2
    assert metrics_statement_count == 5
    assert [agent["active_orders"] for agent in workloads] == [0, 1, 2, 0, 1]
    assert metrics["total_orders"] == 4
    assert metrics["active_orders"] == 4


def test_delayed_past_expected_at_excludes_terminal(db):
    """Delayed = non-terminal AND (expected_at < now OR remaining will pass
    expected_at). Terminal orders are NEVER delayed."""
    biz = _biz(db)
    a1 = _agent(db, 1)

    # Active, expected_at 1h in the PAST -> delayed.
    late_active = _order(db, biz.id, status="PICKED_UP", agent_id=a1.id, hours_ahead=-1)
    # Delivered even later in the past -> NOT delayed.
    late_done = _order(db, biz.id, status="DELIVERED", agent_id=a1.id, hours_ahead=-1)
    # Cancelled -> never delayed.
    late_cancelled = _order(db, biz.id, status="CANCELLED", hours_ahead=-1)

    assert is_delayed(late_active, None) is True
    assert is_delayed(late_done, a1) is False
    assert is_delayed(late_cancelled, None) is False

    m = admin_metrics(db)
    assert m["delayed_orders"] == 1  # only late_active


def test_is_delayed_handles_naive_and_aware_datetimes():
    now = datetime.now(timezone.utc)
    expected_future = now + timedelta(hours=2)
    order = SimpleNamespace(
        status=PENDING,
        expected_at=expected_future,
        pickup_lat=28.6315,
        pickup_lng=77.2167,
        delivery_lat=28.6519,
        delivery_lng=77.19,
    )

    for expected_at in (expected_future, expected_future.replace(tzinfo=None)):
        order.expected_at = expected_at
        for comparison_now in (now, now.replace(tzinfo=None)):
            assert is_delayed(order, None, comparison_now) is False

    order.expected_at = (now - timedelta(hours=1)).replace(tzinfo=None)
    assert is_delayed(order, None, now) is True


def test_delayed_estimation_pending_vs_agented(db):
    """Remaining-time rule: an agented order that can no longer make its ETA
    (long route vs 30 km/h) counts as delayed; a PENDING one additionally
    carries the fixed wait penalty."""
    biz = _biz(db)
    # Agent 20 km from pickup; pickup->delivery 10 km.
    a1 = _agent(db, 1, lat=28.45, lng=77.21)
    # ~ (20 + 10) km / 30 km/h = ~60 min remaining. ETA in 30 min -> delayed.
    agged = _order(db, biz.id, status="ASSIGNED", agent_id=a1.id, hours_ahead=0.5)
    # PENDING no agent: 10 km route -> ~20 min + 10 penalty = ~30 min.
    # ETA in 45 min -> NOT delayed.
    pend = _order(db, biz.id, status="PENDING", hours_ahead=0.75)

    m = admin_metrics(db)
    ids_delayed = m["delayed_orders"]
    assert ids_delayed == 1  # only the agented one


# ---------------------------------------------------------------- reassign --

def test_reassign_moves_order_and_writes_logs(db):
    """Reassign an ASSIGNED order to another agent: history row + log with
    'manual reassignment by admin'; no illegal intermediate PENDING row."""
    from sqlalchemy import select
    from app.models import AssignmentLog, User as U
    biz = _biz(db)
    a1 = _agent(db, 1)
    a2 = _agent(db, 2, lat=28.62, lng=77.22)
    admin_u = U(email="m8-admin@t.com", password_hash="x", name="Admin", role="admin")
    db.add(admin_u); db.flush()

    o = _order(db, biz.id, status="ASSIGNED", agent_id=a1.id)
    db.flush()

    reassign_order(db, o.id, a2.id, admin_u.id)
    db.flush()
    db.refresh(o)

    assert o.agent_id == a2.id
    assert o.status == ASSIGNED  # direct move: no PENDING intermediate
    tos = [h.to_status for h in o.history]
    assert "PENDING" not in tos[1:], "no illegal intermediate PENDING in history"
    logs = db.execute(
        select(AssignmentLog).where(AssignmentLog.order_id == o.id)
        .order_by(AssignmentLog.id)
    ).scalars().all()
    assert logs[-1].reason == "manual reassignment by admin"
    assert logs[-1].agent_id == a2.id
    assert logs[-1].breakdown["manual"] is True


def test_reassign_rejects_unavailable_full_and_terminal(db):
    """400-equivalent errors: offline agent, at-capacity agent, terminal
    order, unknown agent, self-reassign."""
    biz = _biz(db)
    a1 = _agent(db, 1)
    a_off = _agent(db, 2, available=False)
    a_full = _agent(db, 3, max_active=1)
    from app.models import User as U
    admin_u = U(email="m8-admin2@t.com", password_hash="x", name="Admin", role="admin")
    db.add(admin_u); db.flush()

    # Fill a_full to capacity.
    _order(db, biz.id, status="ASSIGNED", agent_id=a_full.id)

    movable = _order(db, biz.id, status="ASSIGNED", agent_id=a1.id)
    delivered = _order(db, biz.id, status="DELIVERED", agent_id=a1.id)

    with pytest.raises(AdminActionError, match="not available"):
        reassign_order(db, movable.id, a_off.id, admin_u.id)
    with pytest.raises(AdminActionError, match="capacity"):
        reassign_order(db, movable.id, a_full.id, admin_u.id)
    with pytest.raises(AdminActionError, match="terminal"):
        reassign_order(db, delivered.id, a_full.id, admin_u.id)
    with pytest.raises(AdminActionError, match="does not exist"):
        reassign_order(db, movable.id, 999999, admin_u.id)
    with pytest.raises(AdminActionError, match="already assigned"):
        reassign_order(db, movable.id, a1.id, admin_u.id)


def test_reassign_pending_order_picks_it_up(db):
    """Reassigning a PENDING order (no agent) directly to an agent works —
    admin override, score irrelevant (spec edge case)."""
    from app.models import User as U
    biz = _biz(db)
    a1 = _agent(db, 1)
    admin_u = U(email="m8-admin3@t.com", password_hash="x", name="Admin", role="admin")
    db.add(admin_u); db.flush()
    o = _order(db, biz.id, status="PENDING", agent_id=None)

    reassign_order(db, o.id, a1.id, admin_u.id)
    db.refresh(o)
    assert o.agent_id == a1.id and o.status == PENDING


# ---------------------------------------------------------------- priority --

def test_priority_change_persists_and_history(db):
    from app.models import User as U
    biz = _biz(db)
    admin_u = U(email="m8-admin4@t.com", password_hash="x", name="Admin", role="admin")
    db.add(admin_u); db.flush()
    o = _order(db, biz.id, status="PENDING")

    change_priority(db, o.id, "URGENT", admin_u.id)
    db.refresh(o)
    assert o.priority == "URGENT"
    notes = [h.note for h in o.history if h.note and "priority" in h.note.lower()]
    assert notes and "NORMAL -> URGENT" in notes[-1]

    with pytest.raises(AdminActionError, match="already"):
        change_priority(db, o.id, "URGENT", admin_u.id)


def test_priority_change_blocked_on_terminal(db):
    from app.models import User as U
    biz = _biz(db)
    admin_u = U(email="m8-admin5@t.com", password_hash="x", name="Admin", role="admin")
    db.add(admin_u); db.flush()
    o = _order(db, biz.id, status="DELIVERED")
    with pytest.raises(AdminActionError, match="terminal"):
        change_priority(db, o.id, "HIGH", admin_u.id)
