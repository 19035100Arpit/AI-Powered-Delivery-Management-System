"""Admin metrics (Section 8): totals, delayed estimate, per-agent workload.

Delayed definition (Section 8):
  an order is DELAYED when it is NOT terminal (still DELIVERED-able) AND
    expected_at < now()                                  (already late), OR
    now() + estimated_remaining_min > expected_at        (will be late)

  estimated_remaining_min = (agent→pickup + pickup→delivery haversine km)
                            / 30 km/h * 60
  A PENDING order has no agent: use pickup→delivery + the fixed wait
  penalty (PENDING_WAIT_PENALTY_MIN) instead.

All business logic here; routers/admin.py is a thin wrapper. Every query is
admin-scoped by definition (admins see all data — no extra filter needed).
"""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..constants import (
    ACCEPTED, ACTIVE_STATUSES, ASSIGNED, ASSUMED_SPEED_KMH, CANCELLED,
    DELIVERED, DELIVERY_FAILED, PENDING, PENDING_WAIT_PENALTY_MIN,
    PICKED_UP, TERMINAL_STATUSES,
)
from ..models import Agent, Order, User
from .geo import haversine_km


def now_utc() -> datetime:
    """Return an aware UTC datetime for comparisons with database values."""
    return datetime.now(timezone.utc)


def _as_utc_aware(value: datetime) -> datetime:
    """Normalize naive-UTC and timezone-aware database datetimes for comparison."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def estimated_remaining_min(order: Order, agent: Agent | None) -> float:
    """Minutes of work left for an order (Section 8 estimate).

    With an agent: (agent→pickup + pickup→delivery) ÷ 30 km/h.
    Without (PENDING): pickup→delivery + fixed wait penalty.
    """
    if agent is not None:
        distance_km = (
            haversine_km(agent.lat, agent.lng, order.pickup_lat, order.pickup_lng)
            + haversine_km(order.pickup_lat, order.pickup_lng,
                           order.delivery_lat, order.delivery_lng)
        )
    else:
        distance_km = haversine_km(
            order.pickup_lat, order.pickup_lng,
            order.delivery_lat, order.delivery_lng,
        ) + 0  # no agent leg; wait penalty added below
    travel_min = distance_km / ASSUMED_SPEED_KMH * 60.0
    if agent is None:
        travel_min += PENDING_WAIT_PENALTY_MIN
    return travel_min


def is_delayed(order: Order, agent: Agent | None, now: datetime | None = None) -> bool:
    """Section 8 delayed predicate. Terminal orders are never delayed."""
    if order.status in TERMINAL_STATUSES:
        return False
    now = _as_utc_aware(now or now_utc())
    expected_at = _as_utc_aware(order.expected_at)
    remaining = estimated_remaining_min(order, agent)
    return expected_at < now or now + _minutes(remaining) > expected_at


def _minutes(m: float) -> "object":
    """timedelta of m minutes (kept as a tiny helper for readability)."""
    from datetime import timedelta
    return timedelta(minutes=m)


def workload_per_agent(db: Session) -> list[dict]:
    """Every agent with active/max_active counts (for the workload table)."""
    rows = db.execute(
        select(Agent, User)
        .join(User, Agent.user_id == User.id)
        .order_by(User.id)
    ).all()
    result: list[dict] = []
    for agent, user in rows:
        active = db.execute(
            select(func.count()).select_from(Order).where(
                Order.agent_id == agent.user_id,
                Order.status.in_(ACTIVE_STATUSES),
            )
        ).scalar_one()
        result.append({
            "agent_id": agent.user_id,
            "name": user.name,
            "email": user.email,
            "is_available": agent.is_available,
            "active_orders": active,
            "max_active": agent.max_active,
        })
    return result


def delayed_order_ids(db: Session, now: datetime | None = None) -> list[int]:
    """Return IDs matching the exact delayed predicate used by admin metrics."""
    comparison_time = now or now_utc()
    rows = db.execute(
        select(Order, Agent)
        .outerjoin(Agent, Order.agent_id == Agent.user_id)
        .where(Order.status.notin_(TERMINAL_STATUSES))
    ).all()
    return [order.id for order, agent in rows if is_delayed(order, agent, comparison_time)]


def admin_metrics(db: Session) -> dict:
    """The 8 numbers GET /admin/metrics returns (Section 8)."""
    now = now_utc()

    total = db.execute(select(func.count()).select_from(Order)).scalar_one()
    pending = db.execute(
        select(func.count()).select_from(Order).where(Order.status == PENDING)
    ).scalar_one()
    active = db.execute(
        select(func.count()).select_from(Order).where(Order.status.in_(ACTIVE_STATUSES))
    ).scalar_one()
    completed = db.execute(
        select(func.count()).select_from(Order).where(Order.status == DELIVERED)
    ).scalar_one()
    failed = db.execute(
        select(func.count()).select_from(Order).where(
            Order.status.in_([DELIVERY_FAILED, CANCELLED])
        )
    ).scalar_one()

    # Delayed needs the order + its agent (for the travel estimate): join.
    delayed = len(delayed_order_ids(db, now))

    available_agents = db.execute(
        select(func.count()).select_from(Agent).where(Agent.is_available.is_(True))
    ).scalar_one()

    return {
        "total_orders": total,
        "pending_orders": pending,
        "active_orders": active,
        "completed_orders": completed,
        "failed_orders": failed,
        "delayed_orders": delayed,
        "available_agents": available_agents,
        "workload": workload_per_agent(db),
    }
