"""Admin actions: manual reassignment and priority change (Section 8).

Both go through the SAME validated primitives as every other flow:
* status changes only via change_status() (validates + writes history);
* agent checks reuse the assignment engine's helpers.

Reassign rules:
* the order must not be terminal (nothing to reassign after DELIVERED /
  CANCELLED / DELIVERY_FAILED);
* the target agent must exist, be available and be under capacity —
  EXCEPT the order's current agent (a no-op self-reassign is pointless);
* ASSIGNED/ACCEPTED/PICKED_UP orders go DIRECTLY to the new agent — no
  illegal intermediate PENDING state in the history (spec edge case);
* every reassignment writes an assignment_logs row with reason
  "manual reassignment by admin" (plus the §7 scoring breakdown style).
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import (
    ACCEPTED, ACTIVE_STATUSES, ASSIGNED, DELIVERED, DELIVERY_FAILED,
    PENDING, PICKED_UP, PRIORITIES, TERMINAL_STATUSES,
)
from ..models import Agent, AssignmentLog, Order, User
from ..services.assignment import active_order_count
from ..services.status import change_status


class AdminActionError(Exception):
    """Invalid admin action -> HTTP 400 at the router boundary."""


def _get_agent(db: Session, agent_id: int) -> Agent:
    """Fetch an agent profile or raise (unknown target)."""
    agent = db.get(Agent, agent_id)
    if agent is None:
        raise AdminActionError(f"Agent #{agent_id} does not exist")
    return agent


def validate_reassign(db: Session, order: Order, agent: Agent) -> None:
    """Pure validation, NO mutation: shared by propose (dry check) and
    confirm (re-validation right before execution)."""
    if order.status in TERMINAL_STATUSES:
        raise AdminActionError(
            f"Order is {order.status} (terminal) — nothing to reassign"
        )
    if order.agent_id == agent.user_id:
        raise AdminActionError("Order is already assigned to that agent")
    if not agent.is_available:
        raise AdminActionError(
            f"Agent #{agent.user_id} is not available (offline)"
        )
    if active_order_count(db, agent.user_id) >= agent.max_active:
        raise AdminActionError(
            f"Agent #{agent.user_id} is at capacity "
            f"({active_order_count(db, agent.user_id)}/{agent.max_active} active)"
        )


def reassign_order(db: Session, order_id: int, new_agent_id: int, admin_id: int) -> Order:
    """Move an order to a specific agent (Section 8, admin-only).

    Validation FIRST (all 400s), then ONE transactional move:
    1. order exists and is not terminal;
    2. target agent exists, is available, and has a free slot
       (unless it is a re-assignment of the order's own agent — a no-op
       we refuse as meaningless rather than silently "succeeding").
    The move goes directly: ASSIGNED->ASSIGNED (agent swap, same status),
    ACCEPTED/PICKED_UP keep their status too. change_status() handles the
    same-status no-op case; we clear/set agent_id ourselves so the history
    row records WHO (the admin) and WHY (manual reassignment).
    """
    order = db.get(Order, order_id)
    if order is None:
        raise AdminActionError("Order not found")

    agent = _get_agent(db, new_agent_id)
    validate_reassign(db, order, agent)

    old_agent_id = order.agent_id
    current = order.status  # ASSIGNED / ACCEPTED / PICKED_UP / PENDING

    # History note BEFORE change_status (which validates + writes the row).
    note = (
        f"Manual reassignment by admin: agent {old_agent_id} -> {new_agent_id}"
        if old_agent_id
        else f"Manual reassignment by admin: agent {new_agent_id}"
    )

    # Direct move: same status, new owner. change_status() accepts a
    # same->same transition as a no-op and writes the history row with the
    # note, so the audit trail is complete without illegal intermediates.
    order.agent_id = new_agent_id
    change_status(db, order, current, actor_id=admin_id, note=note)

    # Full breakdown in the log, mirroring the auto-assignment format.
    distance_km = None
    if agent is not None:
        from .geo import haversine_km
        distance_km = round(haversine_km(
            agent.lat, agent.lng, order.pickup_lat, order.pickup_lng
        ), 3)
    db.add(AssignmentLog(
        order_id=order.id,
        agent_id=new_agent_id,
        score=None,  # manual: no score computed
        breakdown={
            "manual": True,
            "by_admin_id": admin_id,
            "previous_agent_id": old_agent_id,
            "distance_km": distance_km,
            "active_orders": active_order_count(db, new_agent_id),
            "priority": order.priority,
        },
        reason="manual reassignment by admin",
    ))
    db.flush()
    return order


def validate_priority(db: Session, order: Order, new_priority: str) -> None:
    """Pure validation, NO mutation — shared by propose + confirm."""
    if order.status in TERMINAL_STATUSES:
        raise AdminActionError(
            f"Order is {order.status} (terminal) — priority cannot change"
        )
    if new_priority not in PRIORITIES:
        raise AdminActionError(f"Unknown priority {new_priority}")
    if order.priority == new_priority:
        raise AdminActionError(f"Priority is already {new_priority}")


def change_priority(db: Session, order_id: int, new_priority: str, admin_id: int) -> Order:
    """Admin priority change (Section 8). Status is untouched; a history row
    records the priority change for the audit trail (written directly —
    priority is not a STATUS transition, so change_status()'s no-op guard
    must not swallow it; the row still lands in the SAME transaction)."""
    from ..models import OrderStatusHistory
    from ..models import utcnow

    order = db.get(Order, order_id)
    if order is None:
        raise AdminActionError("Order not found")
    validate_priority(db, order, new_priority)

    old = order.priority
    order.priority = new_priority
    order.history.append(OrderStatusHistory(
        order_id=order.id,
        from_status=order.status,
        to_status=order.status,
        changed_by=admin_id,
        note=f"Priority changed by admin: {old} -> {new_priority}",
        changed_at=utcnow(),
    ))
    db.flush()
    return order
