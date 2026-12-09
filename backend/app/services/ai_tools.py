"""AI assistant tools (Section 10) — the model's hands.

SEVEN read-only tools + TWO proposal tools. The proposal tools NEVER touch
order data: they validate and, when valid, insert a pending_actions row
(10-minute expiry). Execution happens ONLY through
routers/ai.py POST /ai/actions/{id}/confirm, which calls the SAME
services/admin.py functions the manual UI uses (global rule 4).

Every function returns a STRING (a JSON blob or a readable summary or an
"Error: ..." line) because these results go straight back into the model's
context. Exceptions are caught by agent_loop._dispatch_tool.
"""
import json
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..constants import ORDER_STATUSES, PRIORITIES, TERMINAL_STATUSES
from ..models import Agent, AssignmentLog, Order, PendingAction, User
from ..services.assignment import score_candidate, active_order_count, now_utc
from ..services.admin import AdminActionError
from ..services.metrics import is_delayed, workload_per_agent

PROPOSAL_TTL_MINUTES = 10


# ---------------------------------------------------------------- read-only --

def count_orders(db: Session, admin_id: int, status: str | None = None,
                 priority: str | None = None) -> str:
    """Order count with optional status/priority filters."""
    stmt = select(func.count()).select_from(Order)
    if status:
        if status not in (
            "PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP",
            "DELIVERED", "CANCELLED", "DELIVERY_FAILED",
        ):
            return f"Error: unknown status {status}"
        stmt = stmt.where(Order.status == status)
    if priority:
        if priority not in PRIORITIES:
            return f"Error: unknown priority {priority}"
        stmt = stmt.where(Order.priority == priority)
    n = db.execute(stmt).scalar_one()
    return json.dumps({"count": n, "status": status, "priority": priority})


def get_orders_by_status(
    db: Session, admin_id: int, status: str, limit: int = 25,
) -> str:
    """List orders for one status, with a bounded result and total matches."""
    if status not in ORDER_STATUSES:
        return f"Error: unknown status {status}"
    if not 1 <= limit <= 50:
        return "Error: limit must be between 1 and 50"

    filter_by_status = Order.status == status
    total_matches = db.execute(
        select(func.count()).select_from(Order).where(filter_by_status)
    ).scalar_one()
    rows = db.execute(
        select(Order, User.name)
        .outerjoin(User, Order.agent_id == User.id)
        .where(filter_by_status)
        .order_by(Order.expected_at, Order.id)
        .limit(limit)
    ).all()

    orders = [
        {
            "order_id": order.id,
            "customer": order.customer_name,
            "status": order.status,
            "priority": order.priority,
            "agent_id": order.agent_id,
            "agent_name": agent_name,
            "expected_at": order.expected_at.isoformat(),
            "delivery_address": order.delivery_address,
        }
        for order, agent_name in rows
    ]
    return json.dumps({
        "status": status,
        "total_matches": total_matches,
        "returned": len(orders),
        "orders": orders,
    })


def get_at_risk_orders(db: Session, admin_id: int, limit: int = 10) -> str:
    """Non-terminal orders that are delayed now (§8 delayed definition)."""
    rows = db.execute(
        select(Order, Agent)
        .outerjoin(Agent, Order.agent_id == Agent.user_id)
        .where(Order.status.notin_(TERMINAL_STATUSES))
        .order_by(Order.expected_at)
    ).all()
    at_risk = [
        {
            "order_id": o.id,
            "status": o.status,
            "priority": o.priority,
            "agent_id": o.agent_id,
            "customer": o.customer_name,
            "expected_at": o.expected_at.isoformat(),
            "delivery_address": o.delivery_address,
        }
        for o, a in rows if is_delayed(o, a)
    ][:limit]
    return json.dumps({"at_risk_count_total": len(at_risk), "orders": at_risk})


def get_agent_workloads(db: Session, admin_id: int) -> str:
    """Workload table the admin dashboard shows, as JSON for the model."""
    return json.dumps({"agents": workload_per_agent(db)})


def get_order(db: Session, admin_id: int, order_id: int) -> str:
    """One order's detail. Admins see all; unknown id -> error string."""
    o = db.get(Order, order_id)
    if o is None:
        return f"Error: order #{order_id} does not exist"
    return json.dumps({
        "order_id": o.id,
        "status": o.status,
        "priority": o.priority,
        "agent_id": o.agent_id,
        "customer_name": o.customer_name,
        "customer_phone": o.customer_phone,
        "pickup_address": o.pickup_address,
        "delivery_address": o.delivery_address,
        "expected_at": o.expected_at.isoformat(),
        "created_at": o.created_at.isoformat(),
    })


def explain_assignment(db: Session, admin_id: int, order_id: int) -> str:
    """The stored assignment log: scoring breakdown + human reason (§7)."""
    o = db.get(Order, order_id)
    if o is None:
        return f"Error: order #{order_id} does not exist"
    logs = db.execute(
        select(AssignmentLog)
        .where(AssignmentLog.order_id == order_id)
        .order_by(AssignmentLog.id)
    ).scalars().all()
    if not logs:
        return (f"Order #{order_id} has no assignment log "
                f"(status {o.status}, agent {o.agent_id}).")
    last = logs[-1]
    return json.dumps({
        "order_id": order_id,
        "agent_id": last.agent_id,
        "reason": last.reason,
        "breakdown": last.breakdown,
        "manual": bool(last.breakdown and last.breakdown.get("manual")),
    })


def suggest_agent(db: Session, admin_id: int, order_id: int) -> str:
    """Read-only §7 scoring: who WOULD win this order (no assignment)."""
    o = db.get(Order, order_id)
    if o is None:
        return f"Error: order #{order_id} does not exist"
    if o.status in TERMINAL_STATUSES:
        return f"Error: order #{order_id} is {o.status} (terminal)"

    agents = db.execute(select(Agent).order_by(Agent.user_id)).scalars().all()
    candidates = []
    for a in agents:
        if not a.is_available:
            continue
        active = active_order_count(db, a.user_id)
        if active >= a.max_active:
            continue
        score, dist = score_candidate(a, active, o.priority, o.pickup_lat, o.pickup_lng)
        candidates.append({"agent_id": a.user_id, "score": round(score, 4),
                           "distance_km": round(dist, 3), "active": active})
    if not candidates:
        return json.dumps({"suggestion": None, "reason": "No eligible agent "
                           "(all offline or at capacity)."})
    best = min(candidates, key=lambda c: c["score"])
    return json.dumps({"suggestion": best, "candidates": candidates})


# ------------------------------------------------------------- proposals ----

def _create_pending_action(db: Session, admin_id: int, type_: str,
                           params: dict, summary: str) -> str:
    """Insert one PENDING pending_action with 10-minute expiry."""
    action = PendingAction(
        admin_id=admin_id,
        type=type_,
        params=params,
        status="PENDING",
        expires_at=now_utc() + timedelta(minutes=PROPOSAL_TTL_MINUTES),
    )
    db.add(action)
    db.flush()  # get the id without committing (router commits)
    return json.dumps({
        "pending_action_id": action.id,
        "type": type_,
        "params": params,
        "summary": summary,
        "expires_in_minutes": PROPOSAL_TTL_MINUTES,
        "note": "The admin must confirm this action in the UI before it executes.",
    })


def propose_reassign(db: Session, admin_id: int, order_id: int, agent_id: int) -> str:
    """PROPOSE a reassignment. Validated FIRST (§10) with a PURE check —
    no dry-run execution, no rollback — so nothing but the pending_action
    is written. Confirm re-runs the SAME validation before executing."""
    from ..services.admin import validate_reassign

    o = db.get(Order, order_id)
    if o is None:
        return f"Error: order #{order_id} does not exist"
    a = db.get(Agent, agent_id)
    if a is None:
        return f"Error: agent #{agent_id} does not exist"

    try:
        validate_reassign(db, o, a)
    except AdminActionError as exc:
        return f"Error: proposal refused — {exc}"

    return _create_pending_action(
        db, admin_id, "REASSIGN",
        {"order_id": order_id, "agent_id": agent_id},
        f"Move order #{order_id} to agent #{agent_id}",
    )


def propose_priority_change(db: Session, admin_id: int, order_id: int,
                            priority: str) -> str:
    """PROPOSE a priority change. Same pure validate-first rule."""
    from ..services.admin import validate_priority

    o = db.get(Order, order_id)
    if o is None:
        return f"Error: order #{order_id} does not exist"

    try:
        validate_priority(db, o, priority)
    except AdminActionError as exc:
        return f"Error: proposal refused — {exc}"

    return _create_pending_action(
        db, admin_id, "CHANGE_PRIORITY",
        {"order_id": order_id, "priority": priority},
        f"Change order #{order_id} priority to {priority}",
    )
