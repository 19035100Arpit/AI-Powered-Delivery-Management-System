"""Assignment engine tests (Section 7): scored choice, URGENT weighting,
rejection flow, unavailable-agent flow, capacity cap, PENDING fallback.

Uses the transactional db fixture; all triggers run inside it.
"""
import pytest
from sqlalchemy import event

from app.constants import ACCEPTED, ASSIGNED, DELIVERED, PENDING, URGENT, NORMAL
from app.models import Agent, AssignmentLog, Order, User
from app.services.agents import accept_order, reject_order, set_availability, update_delivery_status
from app.services.assignment import assign_order, reassign_pending, score_candidate
from app.services.orders import create_order
from app.schemas import OrderCreate
from tests.conftest import mk_order


@pytest.fixture(autouse=True)
def isolated_pool(db):
    """Remove seeded demo agents/orders so the engine only sees the agents
    each test creates. Runs INSIDE the rolled-back transaction, so the
    real seed data is untouched on disk."""
    from sqlalchemy import delete
    db.execute(delete(AssignmentLog))
    db.execute(delete(Order))
    db.execute(delete(Agent))
    db.execute(delete(User).where(User.role == "agent"))
    db.execute(delete(User).where(User.role == "business"))
    db.flush()
    yield


def _mk_agent(db, email, lat, lng, available=True, max_active=3):
    u = User(email=email, password_hash="x", name=email, role="agent")
    db.add(u)
    db.flush()
    a = Agent(user_id=u.id, lat=lat, lng=lng, is_available=available, max_active=max_active)
    db.add(a)
    db.flush()
    return u, a


def _mk_payload(priority=NORMAL):
    return OrderCreate(
        customer_name="Test", customer_phone="9876543210",
        pickup_address="Pickup", pickup_lat=28.6315, pickup_lng=77.2167,  # CP
        delivery_address="Drop", delivery_lat=28.6519, delivery_lng=77.19,
        expected_at="2026-12-15T18:00:00",
        priority=priority,
    )


def test_nearest_eligible_agent_wins(db, business_user):
    """Two available agents at different distances: nearer one scores lower."""
    far_user, _ = _mk_agent(db, "far@t.com", lat=28.80, lng=77.10)   # ~20 km
    near_user, _ = _mk_agent(db, "near@t.com", lat=28.63, lng=77.22)  # ~1 km

    order, _ = create_order(db, business_user, _mk_payload(), "key-1")
    db.flush()

    assert order.status == ASSIGNED
    assert order.agent_id == near_user.id
    # Exactly one assignment log with a readable reason + breakdown
    log = db.query(AssignmentLog).filter_by(order_id=order.id).one()
    assert log.agent_id == near_user.id
    assert log.breakdown["distance_km"] is not None
    assert "Auto-assigned" in log.reason
    assert "distance_km" in log.breakdown and "weights" in log.breakdown
    # Runner-up recorded for explainability
    assert log.breakdown["candidates"][0]["agent_id"] == far_user.id


def test_unavailable_agent_never_assigned(db, business_user):
    """Only agent is unavailable -> order stays PENDING."""
    _mk_agent(db, "off@t.com", lat=28.63, lng=77.22, available=False)
    order, _ = create_order(db, business_user, _mk_payload(), "key-2")
    assert order.status == PENDING
    assert order.agent_id is None


def test_urgent_raises_distance_weight(db, business_user):
    """URGENT multiplies the distance term by 3 (W_DISTANCE_URGENT), verified
    directly through score_candidate's outputs on identical geometry/load."""
    _, a = _mk_agent(db, "w@t.com", lat=28.63, lng=77.22)
    s_normal, d = score_candidate(a, active_orders=2, priority=NORMAL,
                                  pickup_lat=28.6315, pickup_lng=77.2167)
    s_urgent, d2 = score_candidate(a, active_orders=2, priority=URGENT,
                                   pickup_lat=28.6315, pickup_lng=77.2167)
    assert d == d2  # same geometry
    # distance term: 3*d vs 1*d; boost term identical (same boost magnitude
    # scaled differently is not the case — boosts differ per priority, so
    # assert on the weights map instead of raw scores):
    from app.constants import W_DISTANCE, W_DISTANCE_URGENT
    assert W_DISTANCE_URGENT == 3 * W_DISTANCE
    assert s_urgent != s_normal


def test_reject_flow_reassigns_to_other_agent(db, business_user):
    """A rejects -> order PENDING + A in rejected_agent_ids -> B gets it."""
    a_user, _ = _mk_agent(db, "rej-a@t.com", lat=28.63, lng=77.22)
    b_user, _ = _mk_agent(db, "rej-b@t.com", lat=28.64, lng=77.21)

    order, _ = create_order(db, business_user, _mk_payload(), "key-3")
    assert order.agent_id == a_user.id  # a is nearer

    reject_order(db, order.id, a_user.id)
    db.flush()

    assert a_user.id in (order.rejected_agent_ids or [])
    assert order.agent_id == b_user.id      # reassigned to the other agent
    assert order.status == ASSIGNED
    # History: PENDING->ASSIGNED->PENDING->ASSIGNED
    chain = [(h.from_status, h.to_status) for h in sorted(order.history, key=lambda h: h.id)]
    assert chain == [(None, PENDING), (PENDING, ASSIGNED), (ASSIGNED, PENDING), (PENDING, ASSIGNED)]


def test_reject_by_all_eligible_stays_pending(db, business_user):
    """Both agents reject -> PENDING, both recorded in rejected_agent_ids."""
    a_user, _ = _mk_agent(db, "all-a@t.com", lat=28.63, lng=77.22)
    b_user, _ = _mk_agent(db, "all-b@t.com", lat=28.64, lng=77.21)

    order, _ = create_order(db, business_user, _mk_payload(), "key-4")
    reject_order(db, order.id, a_user.id)
    reject_order(db, order.id, b_user.id)
    db.flush()

    assert order.status == PENDING
    assert order.agent_id is None
    assert set(order.rejected_agent_ids) == {a_user.id, b_user.id}


def test_capacity_cap_three_active(db, business_user):
    """An agent with 3 active orders never receives a 4th, even if nearest."""
    full_user, _ = _mk_agent(db, "full@t.com", lat=28.631, lng=77.2168)
    free_user, _ = _mk_agent(db, "free@t.com", lat=28.65, lng=77.30)

    # Fill the nearest agent to capacity (direct state manipulation: this
    # tests the ENGINE's cap, not the accept flow).
    for i in range(3):
        o = mk_order(db, business_user.id, status=PENDING)
        o.agent_id = full_user.id
        change_status_helper(db, o, ASSIGNED, full_user.id)
    db.flush()

    order, _ = create_order(db, business_user, _mk_payload(), "key-5")
    assert order.agent_id == free_user.id
    assert order.agent_id != full_user.id


def test_assignment_batches_active_order_locks(db, business_user):
    agents = [
        _mk_agent(db, f"batch-{i}@t.com", lat=28.63, lng=77.22)[1]
        for i in range(5)
    ]
    order = mk_order(db, business_user.id, status=PENDING)
    statements = []
    connection = db.connection()

    def record_statement(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(connection, "before_cursor_execute", record_statement)
    try:
        assigned = assign_order(db, order.id)
    finally:
        event.remove(connection, "before_cursor_execute", record_statement)

    active_order_reads = [
        statement for statement in statements
        if "from orders" in statement.lower() and "where orders.agent_id" in statement.lower()
    ]
    assert assigned is True
    assert order.agent_id == agents[0].user_id
    assert len(active_order_reads) == 1
    assert "for update" in active_order_reads[0].lower()


def change_status_helper(db, order, target, actor_id):
    from app.services.status import change_status
    change_status(db, order, target, actor_id=actor_id)


def test_unavailable_flow_returns_orders_to_pending(db, business_user):
    """Agent goes offline with ASSIGNED + ACCEPTED orders -> both return to
    PENDING (with history notes) and get reassigned to the other agent."""
    off_user, _ = _mk_agent(db, "off-flow@t.com", lat=28.63, lng=77.22)
    other_user, _ = _mk_agent(db, "other-flow@t.com", lat=28.64, lng=77.21)

    o1, _ = create_order(db, business_user, _mk_payload(), "key-6")
    o2, _ = create_order(db, business_user, _mk_payload(), "key-7")
    accept_order(db, o1.id, off_user.id)   # o1: ASSIGNED -> ACCEPTED
    db.flush()
    assert o1.status == ACCEPTED and o2.status == ASSIGNED

    set_availability(db, off_user.id, False)
    db.flush()

    # Both orders left the offline agent and landed on the online one.
    assert o1.agent_id == other_user.id
    assert o2.agent_id == other_user.id
    assert o1.status == ASSIGNED and o2.status == ASSIGNED
    # History notes present
    notes = [h.note for h in o1.history]
    assert any("unavailable" in (n or "") for n in notes)


def test_completing_order_triggers_reassign_pending(db, business_user):
    """All agents full -> create order stays PENDING -> one delivery finishes
    -> reassign_pending gives the freed slot to the waiting order."""
    a_user, _ = _mk_agent(db, "busy-a@t.com", lat=28.63, lng=77.22)
    b_user, _ = _mk_agent(db, "busy-b@t.com", lat=28.64, lng=77.21)

    # Fill both agents to capacity
    for i in range(3):
        o = mk_order(db, business_user.id, status=PENDING)
        o.agent_id = a_user.id
        change_status_helper(db, o, ASSIGNED, a_user.id)
    for i in range(3):
        o = mk_order(db, business_user.id, status=PENDING)
        o.agent_id = b_user.id
        change_status_helper(db, o, ASSIGNED, b_user.id)

    waiting, _ = create_order(db, business_user, _mk_payload(), "key-8")
    assert waiting.status == PENDING  # nobody free

    # Agent a delivers one order -> slot frees -> waiting order assigned to a.
    one = db.query(Order).filter_by(agent_id=a_user.id, status=ASSIGNED).first()
    accept_order(db, one.id, a_user.id)
    update_delivery_status(db, one.id, a_user.id, "PICKED_UP")
    update_delivery_status(db, one.id, a_user.id, "DELIVERED")
    db.flush()

    assert waiting.status == ASSIGNED
    assert waiting.agent_id == a_user.id


def test_assign_order_is_noop_if_not_pending(db, business_user):
    """Non-PENDING order passed to assign_order -> untouched."""
    a_user, _ = _mk_agent(db, "noop@t.com", lat=28.63, lng=77.22)
    order = mk_order(db, business_user.id, status=ASSIGNED)
    order.agent_id = a_user.id
    change_status_helper(db, order, ACCEPTED, a_user.id)

    assert assign_order(db, order.id) is False
    assert order.status == ACCEPTED


def test_reassign_pending_orders_by_priority_then_age(db, business_user):
    """One free slot, two waiting orders (URGENT older vs NORMAL newer):
    URGENT must win the slot."""
    a_user, _ = _mk_agent(db, "prio@t.com", lat=28.63, lng=77.22)
    # Fill to cap
    for i in range(3):
        o = mk_order(db, business_user.id, status=PENDING)
        o.agent_id = a_user.id
        change_status_helper(db, o, ASSIGNED, a_user.id)

    normal = mk_order(db, business_user.id, status=PENDING, priority=NORMAL)
    urgent = mk_order(db, business_user.id, status=PENDING, priority=URGENT)

    # Free one slot by delivering
    one = db.query(Order).filter_by(agent_id=a_user.id, status=ASSIGNED).first()
    accept_order(db, one.id, a_user.id)
    update_delivery_status(db, one.id, a_user.id, "PICKED_UP")
    update_delivery_status(db, one.id, a_user.id, "DELIVERED")

    assert urgent.status == ASSIGNED and urgent.agent_id == a_user.id
    assert normal.status == PENDING
