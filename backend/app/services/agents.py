"""Agent-facing business logic: queue, accept/reject, status updates,
availability toggle — with the assignment triggers wired in (Section 7).

Scoping: every lookup filters on the CALLING agent's user id from the JWT.
An order assigned to someone else is invisible -> 404.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session, noload

from ..constants import (
    ACCEPTED, ACTIVE_STATUSES, ASSIGNED, DELIVERED, DELIVERY_FAILED,
    PENDING, PICKED_UP,
)
from ..models import Agent, Order
from .assignment import assign_order, reassign_pending
from .status import change_status


class AgentActionError(Exception):
    """Invalid agent action (e.g. accept while not ASSIGNED) -> HTTP 400."""


def get_agent_profile(db: Session, user_id: int) -> Agent:
    agent = db.get(Agent, user_id)
    if agent is None:
        # Role says agent but no profile row — data integrity issue.
        raise AgentActionError("Agent profile not found")
    return agent


def list_agent_orders(db: Session, agent_user_id: int) -> list[Order]:
    """Only THIS agent's orders, active ones first.

    Order placement in the response: active orders (newest first) so the
    agent's work queue is on top, then history.
    """
    orders = db.execute(
        select(Order)
        .options(noload(Order.history), noload(Order.assignment_logs))
        .where(Order.agent_id == agent_user_id)
    ).scalars().all()
    active = [o for o in orders if o.status in ACTIVE_STATUSES]
    done = [o for o in orders if o.status not in ACTIVE_STATUSES]
    active.sort(key=lambda o: o.created_at, reverse=True)
    done.sort(key=lambda o: o.created_at, reverse=True)
    return active + done


def _get_own_order(db: Session, order_id: int, agent_user_id: int) -> Order:
    """Fetch an order only if it is currently assigned to the caller.

    FOR UPDATE (Phase 7 finding): a snapshot read would let two concurrent
    actions both see status=ASSIGNED and both mutate the order (double
    history rows, corrupt state). The locking read serializes them — the
    second caller waits for the first to commit, then sees the NEW status
    and the transition validation rejects its stale intent.
    """
    order = db.execute(
        select(Order).where(
            Order.id == order_id, Order.agent_id == agent_user_id
        ).with_for_update()
    ).scalar_one_or_none()
    if order is None:
        # Not theirs (or not assigned at all) — 404, never 403: we don't
        # confirm the existence of other agents' orders.
        raise LookupError("Order not found")
    return order


def accept_order(db: Session, order_id: int, agent_user_id: int) -> Order:
    """ASSIGNED -> ACCEPTED. Only the assigned agent, only from ASSIGNED."""
    order = _get_own_order(db, order_id, agent_user_id)
    change_status(db, order, ACCEPTED, actor_id=agent_user_id,
                  note="Agent accepted the delivery")
    return order


def reject_order(db: Session, order_id: int, agent_user_id: int) -> Order:
    """ASSIGNED -> PENDING (Section 6: reject edge).

    Per Section 7: add the agent to rejected_agent_ids, set PENDING, clear
    agent_id (change_status does that), then try to re-assign to someone else.
    """
    order = _get_own_order(db, order_id, agent_user_id)
    change_status(db, order, PENDING, actor_id=agent_user_id,
                  note="Agent rejected the delivery")
    rejected = list(order.rejected_agent_ids or [])
    if agent_user_id not in rejected:
        rejected.append(agent_user_id)
    order.rejected_agent_ids = rejected
    db.flush()

    # Try to hand it to another eligible agent immediately.
    assign_order(db, order.id)
    return order


def update_delivery_status(
    db: Session, order_id: int, agent_user_id: int, new_status: str
) -> Order:
    """ACCEPTED -> PICKED_UP, PICKED_UP -> DELIVERED | DELIVERY_FAILED.

    On finishing (DELIVERED / DELIVERY_FAILED) the agent frees a slot, so
    we reassign pending orders afterwards (Section 7 trigger list).
    """
    order = _get_own_order(db, order_id, agent_user_id)

    if new_status == PICKED_UP and order.status != ACCEPTED:
        raise AgentActionError("Can pick up only after accepting (ACCEPTED)")
    if new_status in (DELIVERED, DELIVERY_FAILED) and order.status != PICKED_UP:
        raise AgentActionError("Can finish only after pickup (PICKED_UP)")

    change_status(db, order, new_status, actor_id=agent_user_id,
                  note=f"Agent updated status to {new_status}")

    if new_status in (DELIVERED, DELIVERY_FAILED):
        # A slot just freed up — give waiting PENDING orders a chance.
        reassign_pending(db)
    return order


def set_availability(db: Session, agent_user_id: int, is_available: bool) -> Agent:
    """Toggle availability; when going OFFLINE, Section 7 requires moving the
    agent's ASSIGNED and ACCEPTED orders back to PENDING (with a history
    note) and reassigning everything pending. Going ONLINE just retries
    pending orders."""
    agent = get_agent_profile(db, agent_user_id)
    agent.is_available = is_available
    db.flush()

    if not is_available:
        held = db.execute(
            select(Order).where(
                Order.agent_id == agent_user_id,
                Order.status.in_([ASSIGNED, ACCEPTED]),
            )
        ).scalars().all()
        for order in held:
            change_status(
                db, order, PENDING, actor_id=agent_user_id,
                note="Agent became unavailable",
            )
        db.flush()

    # Going offline: freed slots / returned orders need new owners.
    # Going online: this agent is a fresh candidate for pending orders.
    reassign_pending(db)
    return agent
