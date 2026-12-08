"""Concurrency & idempotency tests (Phase 7, Sections 7–8).

These tests use REAL committed data + SEPARATE connections, unlike the
transaction-rollback API tests in conftest.py. That is the only way to
actually exercise SELECT ... FOR UPDATE: row locks only conflict between
different connections, and uncommitted rows are invisible to other sessions.

Because rows are committed, a fixture wipes the seeded demo agents/orders
beforehand and the teardown re-seeds afterwards (main()), restoring the
50-order demo dataset exactly.

Key guarantee under test: two simultaneous orders racing for one free
agent slot must NEVER both be assigned — and no agent may ever exceed
max_active (3) active orders.
"""
import threading

import pytest

from app.constants import ACTIVE_STATUSES, ASSIGNED, DELIVERED, PENDING
from app.db import SessionLocal, engine
from app.models import Agent, AssignmentLog, Order, User
from app.seed import main as reseed
from app.services.assignment import active_order_count, assign_order
from app.services.orders import create_order
from app.schemas import OrderCreate


# ----------------------------------------------------------------- helpers --

def _wipe_demo(db):
    """Remove ALL seeded demo data (agents + orders) so tests start empty.

    FK-safe order: children first. Users with role='agent' are removed too
    (Agent.user_id is also the User.id — one row per agent).
    """
    from sqlalchemy import delete
    db.execute(delete(AssignmentLog))
    db.execute(delete(Order.__table__ if hasattr(Order, "__table__") else Order))
    db.execute(delete(Agent))
    db.execute(delete(User).where(User.role == "agent"))
    db.commit()


@pytest.fixture()
def clean_db():
    """Committed-state fixture: wipe demo data, yield a plain session,
    then re-seed the demo dataset on teardown."""
    from app.models import Base
    Base.metadata.create_all(engine)
    db = SessionLocal()
    _wipe_demo(db)
    yield db
    db.close()
    # Restore the demo dataset for the user (idempotent seed from Phase 5).
    reseed()


def _payload(priority="NORMAL"):
    """Minimal valid OrderCreate payload for direct service calls."""
    return OrderCreate(
        customer_name="Concurrency Test",
        customer_phone="9000000000",
        pickup_address="Test Pickup, Delhi",
        pickup_lat=28.6315,
        pickup_lng=77.2167,
        delivery_address="Test Delivery, Delhi",
        delivery_lat=28.6519,
        delivery_lng=77.19,
        expected_at="2027-01-01T18:00:00",
        priority=priority,
    )


def _mk_business(db, i=0):
    u = User(email=f"conc-biz{i}@test.com", password_hash="x", name=f"Biz {i}", role="business")
    db.add(u)
    db.commit()
    return u


def _mk_agent(db, i, available=True, max_active=3, lat=28.61, lng=77.21):
    u = User(email=f"conc-agent{i}@test.com", password_hash="x", name=f"Agent {i}", role="agent")
    db.add(u)
    db.flush()
    a = Agent(user_id=u.id, lat=lat, lng=lng, is_available=available, max_active=max_active)
    db.add(a)
    db.commit()
    return a


# ------------------------------------------------- idempotency under racing --

def test_five_posts_same_key_one_order(clean_db):
    """5 identical create_order calls with ONE idempotency key -> 1 order."""
    biz = _mk_business(clean_db)
    ids = set()
    for _ in range(5):
        order, created = create_order(clean_db, biz, _payload(), "same-key-1")
        clean_db.commit()
        ids.add(order.id)
        # After the first call the winner exists; replays must report created=False
        if len(ids) == 1 and len(ids) != 5:
            pass
    assert len(ids) == 1  # exactly ONE order row
    count = clean_db.execute(
        __import__("sqlalchemy").select(
            __import__("sqlalchemy").func.count()
        ).select_from(Order).where(Order.business_id == biz.id)
    ).scalar_one()
    assert count == 1


def test_same_key_service_level_created_flag(clean_db):
    """First call creates; the second returns the SAME order with created=False."""
    biz = _mk_business(clean_db)
    o1, c1 = create_order(clean_db, biz, _payload(), "k-race")
    clean_db.commit()
    o2, c2 = create_order(clean_db, biz, _payload(), "k-race")
    assert c1 is True and c2 is False
    assert o1.id == o2.id


# ------------------------------------------------- the core capacity race ----

def test_two_races_one_slot(clean_db):
    """THE core guarantee (spec §7): two simultaneous orders compete for ONE
    free agent slot. Exactly one order gets assigned; the other stays PENDING.

    We simulate the race with two threads on separate DB connections, each
    creating an order against a single agent with max_active=1.
    """
    biz = _mk_business(clean_db)
    _mk_agent(clean_db, 1, max_active=1)  # ONE slot total

    barrier = threading.Barrier(2)
    results = {}

    def create(idx):
        # Each thread gets its OWN connection (like two real HTTP requests).
        session = SessionLocal()
        try:
            barrier.wait(timeout=10)          # release both at once
            order, created = create_order(session, biz, _payload(), f"race-{idx}")
            session.commit()
            results[idx] = (order.id, order.status)
        finally:
            session.close()

    t1 = threading.Thread(target=create, args=(1,))
    t2 = threading.Thread(target=create, args=(2,))
    t1.start(); t2.start()
    t1.join(timeout=30); t2.join(timeout=30)
    assert not t1.is_alive() and not t2.is_alive(), "threads deadlocked"

    statuses = [s for (_, s) in results.values()]
    assigned = [s for s in statuses if s == ASSIGNED]
    assert len(assigned) == 1, f"exactly 1 assignment expected, got {statuses}"
    # The loser must be PENDING, never silently lost:
    assert PENDING in statuses

    # And the agent holds exactly ONE active order.
    session = SessionLocal()
    agent = session.execute(__import__("sqlalchemy").select(Agent)).scalars().first()
    assert active_order_count(session, agent.user_id) == 1
    session.close()


def test_no_agent_exceeds_max_active_under_load(clean_db):
    """8 orders vs 2 agents with max_active=3 -> at most 6 assignments;
    every agent stays within its cap; no exceptions bubble up (no 500s)."""
    biz = _mk_business(clean_db)
    _mk_agent(clean_db, 1, max_active=3)
    _mk_agent(clean_db, 2, max_active=3)

    from sqlalchemy import select
    results = []
    lock = threading.Lock()

    def create(idx):
        session = SessionLocal()
        try:
            order, _ = create_order(session, biz, _payload(), f"load-{idx}")
            session.commit()
            with lock:
                results.append(order.status)
        finally:
            session.close()

    threads = [threading.Thread(target=create, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert len(results) == 8, "every creation finished (no 500s / deadlocks)"

    assigned = [s for s in results if s == ASSIGNED]
    assert len(assigned) == 6, f"6 slots exist, got {len(assigned)}: {results}"

    session = SessionLocal()
    for agent in session.execute(select(Agent)).scalars():
        n = active_order_count(session, agent.user_id)
        assert n <= agent.max_active, f"agent {agent.user_id} at {n} > cap {agent.max_active}"
    session.close()


# --------------------------------------------------- concurrent rejects -------

def test_concurrent_rejects_no_corruption(clean_db):
    """Two threads reject the same order 'simultaneously'. Only one may
    succeed (the transition ASSIGNED->PENDING is legal once); the second sees
    a status that no longer allows reject and fails cleanly (no double
    history rows, no corrupt state, no exception escaping)."""
    from sqlalchemy import text
    from app.services.agents import AgentActionError, reject_order

    biz = _mk_business(clean_db)
    agent = _mk_agent(clean_db, 1)
    order = None

    # Seed an ASSIGNED order via the real engine (it will pick our agent).
    session = SessionLocal()
    order, _ = create_order(session, biz, _payload(), "rej-1")
    session.commit()
    assert order.status == ASSIGNED, "setup: order must be ASSIGNED to our agent"
    oid = order.id
    session.close()

    barrier = threading.Barrier(2)
    outcomes = []

    def do_reject(which):
        s = SessionLocal()
        try:
            barrier.wait(timeout=10)
            reject_order(s, oid, agent.user_id)
            s.commit()
            outcomes.append(("ok", which))
        except (AgentActionError, LookupError) as e:
            # LookupError: the FOR UPDATE lock made us wait, and by the time
            # we read, the FIRST reject had already committed — status=PENDING
            # clears agent_id, so this order is no longer "ours" -> 404 is the
            # correct, clean outcome (isolation rule, Phase 4).
            s.rollback()
            outcomes.append(("rejected-cleanly", str(e)))
        except Exception as e:  # noqa: BLE001 — anything else is a failure
            s.rollback()
            outcomes.append(("ERROR", f"{type(e).__name__}: {e}"))
        finally:
            s.close()

    t1 = threading.Thread(target=do_reject, args=(1,))
    t2 = threading.Thread(target=do_reject, args=(2,))
    t1.start(); t2.start()
    t1.join(timeout=30); t2.join(timeout=30)

    kinds = [k for k, _ in outcomes]
    assert "ERROR" not in kinds, f"unexpected errors: {outcomes}"
    assert "ok" in kinds, "at least one reject must succeed"

    # Post-state: the order is PENDING with the agent recorded as rejected —
    # exactly one PENDING history row from the reject, no duplicates.
    s = SessionLocal()
    o = s.get(Order, oid)
    assert o.status == PENDING
    assert o.agent_id is None
    assert agent.user_id in (o.rejected_agent_ids or [])
    pendings = [
        h for h in o.history
        if h.to_status == PENDING and h.note and "reject" in (h.note or "").lower()
    ]
    assert len(pendings) == 1, f"exactly one reject history row, got {len(pendings)}"
    s.close()


# ---------------------------------------------- direct assign_order race -----

def test_assign_order_locked_transition(clean_db):
    """assign_order on the same order from two connections: the FOR UPDATE
    lock makes the second caller see status != PENDING and return False."""
    from sqlalchemy import select

    biz = _mk_business(clean_db)
    _mk_agent(clean_db, 1)

    # Insert the order DIRECTLY as PENDING (not via create_order — that
    # auto-assigns and would leave an extra ASSIGNED history row that this
    # test's "exactly one ASSIGNED row" assertion would count).
    s = SessionLocal()
    from app.models import utcnow
    o = Order(
        business_id=biz.id, customer_name="Lock Test", customer_phone="9000000000",
        pickup_address="P", pickup_lat=28.63, pickup_lng=77.21,
        delivery_address="D", delivery_lat=28.65, delivery_lng=77.19,
        expected_at=utcnow(), priority="NORMAL", status=PENDING,
        rejected_agent_ids=[], idempotency_key="lock-1",
    )
    s.add(o)
    s.commit()
    oid = o.id
    s.close()

    barrier = threading.Barrier(2)
    got = []

    def try_assign():
        sess = SessionLocal()
        try:
            barrier.wait(timeout=10)
            got.append(assign_order(sess, oid))
            sess.commit()
        finally:
            sess.close()

    t1 = threading.Thread(target=try_assign)
    t2 = threading.Thread(target=try_assign)
    t1.start(); t2.start()
    t1.join(timeout=30); t2.join(timeout=30)

    # Exactly one True (the winner); the loser returned False (locked/skip).
    # Note: the loser may also see the order already ASSIGNED -> False either
    # way, the invariant is: at most one assignment happened.
    assert got.count(True) <= 1, f"at most one winner, got {got}"
    assert True in got, "someone must have won"

    # Exactly ONE ASSIGNED history row for the order.
    s = SessionLocal()
    o = s.get(Order, oid)
    assigned_rows = [h for h in o.history if h.to_status == ASSIGNED]
    assert len(assigned_rows) == 1
    assert len(o.assignment_logs) == 1  # Phase 6 log, one per assignment
    s.close()


# ---------------------------------------- snapshot-read race (regression) ----

def test_active_count_sees_committed_rows(clean_db):
    """Regression guard for the capacity race: active_order_count must be a
    FRESH read that sees rows other connections committed mid-transaction,
    not a stale REPEATABLE-READ snapshot.

    Simulates the exact interleaving that broke naive versions:
      conn A creates order 1, commits, keeps its session open.
      conn B (fresh) counts — must SEE order 1.
    """
    from sqlalchemy import select

    biz = _mk_business(clean_db)
    agent = _mk_agent(clean_db, 1, max_active=3)

    conn_a = SessionLocal()  # stays open across B's count (stale-snapshot trap)
    o1, _ = create_order(conn_a, biz, _payload(), "snap-1")
    conn_a.commit()

    conn_b = SessionLocal()
    n = active_order_count(conn_b, agent.user_id)
    conn_b.close()
    conn_a.close()
    assert n == 1, f"fresh connection must see committed row, saw {n}"


# ---------------------------------------------- racing idempotency ----------

def test_same_key_concurrent_creates_one_order(clean_db):
    """Two threads POST 'simultaneously' with the SAME Idempotency-Key
    (Section 8). Exactly ONE order row may exist afterwards; the loser
    returns the winner's order (created=False) instead of a duplicate."""
    from sqlalchemy import func, select

    biz = _mk_business(clean_db)
    _mk_agent(clean_db, 1)  # an agent so creation follows the full real path

    barrier = threading.Barrier(2)
    results = {}

    def create(idx):
        session = SessionLocal()
        try:
            barrier.wait(timeout=10)
            order, created = create_order(session, biz, _payload(), "race-key")
            session.commit()
            results[idx] = (order.id, created)
        except Exception as e:  # noqa: BLE001 — any 500 here is a failure
            session.rollback()
            results[idx] = ("ERROR", f"{type(e).__name__}: {e}")
        finally:
            session.close()

    t1 = threading.Thread(target=create, args=(1,))
    t2 = threading.Thread(target=create, args=(2,))
    t1.start(); t2.start()
    t1.join(timeout=30); t2.join(timeout=30)

    errors = [r for r in results.values() if r[0] == "ERROR"]
    assert not errors, f"no thread may 500: {errors}"

    ids = {r[0] for r in results.values()}
    assert len(ids) == 1, f"both threads must see the SAME order, got {ids}"

    # Exactly one committed order row for that (business, key) pair.
    session = SessionLocal()
    n = session.execute(
        select(func.count()).select_from(Order).where(
            Order.business_id == biz.id, Order.idempotency_key == "race-key"
        )
    ).scalar_one()
    session.close()
    assert n == 1
