"""Admin endpoints (Section 8) — thin wrappers over services/metrics.py and
services/admin.py. All require the admin role; admins see ALL data (no
extra scoping filter — the role check IS the scope).
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, noload

from ..db import get_db
from ..deps import require_role
from ..models import Order, User
from ..constants import (
    ACTIVE_STATUSES, CANCELLED, DELIVERY_FAILED, ORDER_STATUSES,
)
from ..schemas import (
    OrderDetailOut, PaginatedOrders, PriorityChangeRequest,
    ReassignRequest, UserOut,
)
from ..services import admin as admin_service
from ..services import metrics as metrics_service
from ..services.assignment import reassign_pending
from ..services.status import InvalidTransition

router = APIRouter(prefix="/admin", tags=["admin"])
ORDER_STATUS_GROUPS = {
    "ACTIVE": ACTIVE_STATUSES,
    "FAILED_CANCELLED": (DELIVERY_FAILED, CANCELLED),
}


@router.get("/metrics")
def metrics(db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))):
    """The 8 metric numbers incl. per-agent workload (Section 8)."""
    return metrics_service.admin_metrics(db)


@router.get("/orders", response_model=PaginatedOrders)
def list_orders(
    status_filter: str | None = Query(None, alias="status"),
    priority: str | None = None,
    q: str | None = None,
    business_id: int | None = None,
    agent_id: int | None = None,
    delayed: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """ALL orders with optional filters + pagination (admin view)."""
    stmt = select(Order).options(
        noload(Order.history), noload(Order.assignment_logs),
    )
    if status_filter:
        statuses = ORDER_STATUS_GROUPS.get(
            status_filter,
            tuple(value.strip() for value in status_filter.split(",")),
        )
        if not statuses or any(value not in ORDER_STATUSES for value in statuses):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Unknown order status filter",
            )
        stmt = stmt.where(Order.status.in_(statuses))
    if delayed:
        delayed_ids = metrics_service.delayed_order_ids(db)
        stmt = stmt.where(Order.id.in_(delayed_ids))
    if priority:
        stmt = stmt.where(Order.priority == priority)
    if business_id:
        stmt = stmt.where(Order.business_id == business_id)
    if agent_id:
        stmt = stmt.where(Order.agent_id == agent_id)
    if q:
        like = f"%{q}%"
        conditions = [
            Order.customer_name.ilike(like),
            Order.customer_phone.ilike(like),
            Order.pickup_address.ilike(like),
            Order.delivery_address.ilike(like),
        ]
        if q.isdigit():
            conditions.append(Order.id == int(q))
        stmt = stmt.where(or_(*conditions))

    from sqlalchemy import func
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    orders = db.execute(
        stmt.order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return PaginatedOrders(items=orders, total=total, page=page, page_size=page_size)


@router.get("/orders/{order_id}", response_model=OrderDetailOut)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Any order's full detail incl. history (admin sees all)."""
    order = db.get(Order, order_id, options=[noload(Order.assignment_logs)])
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


@router.get("/agents", response_model=list[dict])
def list_agents(
    available: bool | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """All agents with live workload; optionally filter by availability."""
    agents = metrics_service.workload_per_agent(db)
    if available is not None:
        agents = [agent for agent in agents if agent["is_available"] is available]
    return agents


@router.get("/businesses", response_model=list[UserOut])
def list_businesses(db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))):
    """All business accounts."""
    return db.execute(
        select(User).where(User.role == "business").order_by(User.id)
    ).scalars().all()


@router.post("/orders/{order_id}/reassign", response_model=OrderDetailOut)
def reassign_order(
    order_id: int,
    body: ReassignRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Manual reassignment to {agent_id} (Section 8).

    Validation failures (unknown agent, offline, full, terminal order,
    self-reassign) -> 400. On success, if the caller moved an order OUT of
    PENDING or freed a slot implicitly, pending orders get a reassignment
    chance (Section 7 trigger list).
    """
    try:
        order = admin_service.reassign_order(db, order_id, body.agent_id, admin.id)
        db.commit()
    except admin_service.AdminActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except InvalidTransition as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    # Section 7 trigger: an admin action may have freed/taken slots.
    reassign_pending(db)
    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/priority", response_model=OrderDetailOut)
def change_priority(
    order_id: int,
    body: PriorityChangeRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Change an order's priority (Section 8). 400 on terminal/self-same."""
    try:
        order = admin_service.change_priority(db, order_id, body.priority, admin.id)
        db.commit()
    except admin_service.AdminActionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return order
