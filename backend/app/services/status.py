"""change_status() — the ONE function every status change must go through.

Guarantees (Section 6):
1. The transition PENDING->DELIVERED etc. is validated against
   ALLOWED_TRANSITIONS; an invalid move raises InvalidTransition
   (HTTP 400 at the router boundary).
2. A row is written to order_status_history IN THE SAME DATABASE
   TRANSACTION as the order update — either both happen or neither.
3. Returning an order to PENDING always clears agent_id (the order is
   back in the unassigned pool).

Callers (services/orders.py, services/agents.py, services/assignment.py,
admin reassign) pass an actor_id so the history row records WHO changed it.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..constants import ALLOWED_TRANSITIONS, PENDING
from ..models import Order, OrderStatusHistory


class InvalidTransition(Exception):
    """Raised when the requested status move is not in ALLOWED_TRANSITIONS.

    Routers catch this and return HTTP 400 with the message.
    """


def change_status(
    db: Session,
    order: Order,
    new_status: str,
    actor_id: int,
    note: str | None = None,
) -> Order:
    """Validate + apply a status change and write its history row.

    The caller owns the transaction: this function only flushes (so the
    history row gets its timestamp/defaults) and lets the caller commit.
    That is what keeps the order update and the history write atomic.
    """
    current = order.status

    if new_status == current:
        # Same-status call: normally a no-op, BUT an explicit note means the
        # caller wants the event AUDITED (e.g. a manual reassignment, where
        # ASSIGNED->ASSIGNED with a new agent is a real change of who holds
        # the order). Record the history row WITHOUT transition validation
        # (it is not a transition); never flip agent_id here.
        if not note:
            return order
        order.history.append(
            OrderStatusHistory(
                order_id=order.id,
                from_status=current,
                to_status=current,
                changed_by=actor_id,
                note=note,
                changed_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
        )
        db.flush()
        return order

    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if new_status not in allowed:
        raise InvalidTransition(
            f"Invalid status transition {current} -> {new_status}. "
            f"Allowed: {sorted(allowed) or 'none (terminal status)'}"
        )

    # 1. Apply the change.
    order.status = new_status

    # 2. Back to the unassigned pool -> the previous agent no longer holds it.
    if new_status == PENDING:
        order.agent_id = None

    # 3. History row in the SAME transaction (no separate commit here).
    #    Appended to order.history (not just db.add) so the ORM collection
    #    stays consistent within the calling session.
    order.history.append(
        OrderStatusHistory(
            order_id=order.id,
            from_status=current,
            to_status=new_status,
            changed_by=actor_id,
            note=note,
            # Explicit UTC timestamp keeps history ordering deterministic in tests
            changed_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
    )
    db.flush()
    return order
