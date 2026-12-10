"""Assignment engine (Section 7).

assign_order(db, order_id) runs in ONE transaction:

  1. Lock the order row (SELECT ... FOR UPDATE). If it is not PENDING,
     someone else assigned/cancelled it already — return without touching it.
  2. Lock candidate agent rows in a CONSISTENT ORDER (by user_id) to avoid
     deadlocks when two assignments run concurrently.
  3. Filter out: unavailable agents, agents at capacity (active >= max_active),
     and agents in the order's rejected_agent_ids.
  4. Score each remaining agent (lower is better):

       score = W_DISTANCE * distance_km + W_LOAD * active_orders
               - PRIORITY_BOOST[priority] * (1 / (1 + distance_km))

     For URGENT the distance weight is raised (W_DISTANCE_URGENT) so urgent
     orders go to the NEAREST agent, not just the least busy one.
  5. Lowest score wins: set agent_id, change_status(PENDING->ASSIGNED) via
     the ONE status function (writes the history row), insert an
     assignment_logs row with the full breakdown + human-readable reason.
  6. No candidate qualifies -> order stays PENDING.

reassign_pending(db) loops PENDING orders (URGENT > HIGH > NORMAL, then
created_at) and retries assignment — called when an agent rejects, changes
availability, or finishes an order.

"Active order" = status in (ASSIGNED, ACCEPTED, PICKED_UP).
"""
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import (
    ACCEPTED, ACTIVE_STATUSES, ASSIGNED, HIGH, NORMAL, PENDING,
    PRIORITY_BOOST, URGENT, W_DISTANCE, W_DISTANCE_URGENT, W_LOAD,
)
from ..models import Agent, AssignmentLog, Order
from .geo import haversine_km
from .status import change_status


class AssignmentError(Exception):
    """Unexpected internal failure; caller rolls back and order stays PENDING."""


def active_order_count(db: Session, agent_user_id: int) -> int:
    """How many orders this agent currently holds (ASSIGNED/ACCEPTED/PICKED_UP).

    FOR UPDATE matters for correctness, not just locking (Phase 7 finding):
    a plain SELECT under REPEATABLE READ reads a SNAPSHOT that can predate
    another transaction's commit, so two concurrent assignments both count
    0 active orders and both take the last slot. A locking read always sees
    the LATEST committed rows, and it also locks those rows so a concurrent
    capacity check must wait for us to commit first.
    """
    return len(
        db.execute(
            select(Order.id).where(
                Order.agent_id == agent_user_id,
                Order.status.in_(ACTIVE_STATUSES),
            ).with_for_update()
        ).scalars().all()
    )


def _active_order_counts_for_update(
    db: Session, agent_user_ids: list[int],
) -> dict[int, int]:
    """Lock active orders for candidates in one stable, ordered read."""
    if not agent_user_ids:
        return {}
    rows = db.execute(
        select(Order.agent_id)
        .where(
            Order.agent_id.in_(agent_user_ids),
            Order.status.in_(ACTIVE_STATUSES),
        )
        .order_by(Order.agent_id, Order.id)
        .with_for_update()
    ).scalars()
    return dict(Counter(rows))


def score_candidate(
    agent: Agent,
    active_orders: int,
    priority: str,
    pickup_lat: float,
    pickup_lng: float,
) -> tuple[float, float]:
    """Return (score, distance_km). Lower score = more suitable.

    Formula documented in README and Section 7. URGENT raises the distance
    weight so the nearest agent wins even if busier.
    """
    distance_km = haversine_km(agent.lat, agent.lng, pickup_lat, pickup_lng)
    w_distance = W_DISTANCE_URGENT if priority == URGENT else W_DISTANCE
    score = (
        w_distance * distance_km
        + W_LOAD * active_orders
        - PRIORITY_BOOST[priority] * (1 / (1 + distance_km))
    )
    return score, distance_km


def assign_order(db: Session, order_id: int) -> bool:
    """Try to assign one order. Returns True if an agent was assigned.

    Locking notes:
    * The ORDER row is locked first (FOR UPDATE) so two concurrent
      assignments of the same order cannot both proceed; the loser sees
      status != PENDING and exits.
    * Agents are locked in user_id order — every transaction locks rows
      in the same sequence, so lock cycles (and the deadlocks they cause)
      cannot form.
    * MySQL/MariaDB does not support `FOR UPDATE OF a`, so agents are
      locked via a separate ordered SELECT ... FOR UPDATE after filtering
      on availability (matching the intent of the Section 7 SQL).
    """
    order = db.execute(
        select(Order).where(Order.id == order_id).with_for_update()
    ).scalar_one_or_none()

    if order is None:
        return False
    if order.status != PENDING:
        return False  # already assigned / cancelled — nothing to do

    # Candidate availability snapshot, locked in consistent (user_id) order.
    candidates = db.execute(
        select(Agent)
        .where(Agent.is_available.is_(True))
        .order_by(Agent.user_id)
        .with_for_update()
    ).scalars().all()

    rejected = set(order.rejected_agent_ids or [])
    eligible: list[tuple[Agent, int, float, float]] = []  # (agent, active, score, dist)
    eligible_agents = [
        agent for agent in candidates
        if agent.user_id not in rejected and agent.user_id != order.agent_id
    ]
    active_counts = _active_order_counts_for_update(
        db, [agent.user_id for agent in eligible_agents],
    )

    for agent in eligible_agents:
        active = active_counts.get(agent.user_id, 0)
        if active >= agent.max_active:
            continue  # capacity cap (Section 7: max_active, default 3)
        score, dist = score_candidate(
            agent, active, order.priority, order.pickup_lat, order.pickup_lng
        )
        eligible.append((agent, active, score, dist))

    if not eligible:
        # Every eligible agent rejected or is at capacity: stays PENDING.
        # The admin can still reassign manually (Phase 8).
        return False

    eligible.sort(key=lambda t: t[2])  # by score, lower wins
    winner, active, score, dist = eligible[0]

    change_status(
        db, order, ASSIGNED, actor_id=winner.user_id,
        note=f"Auto-assigned to agent #{winner.user_id}",
    )
    order.agent_id = winner.user_id

    breakdown = {
        "distance_km": round(dist, 3),
        "active_orders": active,
        "priority": order.priority,
        "weights": {
            "w_distance": W_DISTANCE_URGENT if order.priority == URGENT else W_DISTANCE,
            "w_load": W_LOAD,
            "priority_boost": PRIORITY_BOOST[order.priority],
        },
        "score": round(score, 4),
        # Runner-up candidates, for explainability (Section 7 breakdown spec)
        "candidates": [
            {
                "agent_id": a.user_id,
                "score": round(s, 4),
                "distance_km": round(d, 3),
                "active_orders": act,
            }
            for (a, act, s, d) in eligible[1:6]
        ],
    }
    reason = (
        f"Auto-assigned: lowest score {score:.2f} — {dist:.1f} km from pickup, "
        f"{active} active order(s), priority {order.priority}"
    )
    db.add(AssignmentLog(
        order_id=order.id,
        agent_id=winner.user_id,
        score=round(score, 4),
        breakdown=breakdown,
        reason=reason,
    ))
    db.flush()
    return True


def reassign_pending(db: Session) -> int:
    """Retry assignment for every PENDING order, most urgent first.

    Ordering: priority (URGENT > HIGH > NORMAL), then oldest first — so a
    scarce free slot goes to the most important, longest-waiting order.
    Returns the number of orders that got assigned.
    """
    priority_rank = {URGENT: 0, HIGH: 1, NORMAL: 2}
    pending_orders = db.execute(
        select(Order)
        .where(Order.status == PENDING)
        .order_by(Order.created_at)
    ).scalars().all()

    assigned = 0
    # Sort in Python (priority is a string column; rank map keeps SQL simple)
    for order in sorted(pending_orders, key=lambda o: (priority_rank[o.priority], o.created_at)):
        if assign_order(db, order.id):
            assigned += 1
    db.flush()
    return assigned


def now_utc():
    """Naive-UTC now, matching the models' datetime convention."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
