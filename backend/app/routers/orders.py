"""Business order endpoints — thin wrappers over services/orders.py.

Validation and scoping live in the schemas + services; this router only
parses input, enforces the role, and maps service errors to HTTP codes.
"""
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_role
from ..models import User
from ..schemas import (
    OrderCreate,
    OrderDetailOut,
    OrderOut,
    PaginatedOrders,
)
from ..services import orders as orders_service
from ..services.status import InvalidTransition

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderOut)
def create_order(
    body: OrderCreate,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    business: User = Depends(require_role("business")),
):
    """Create an order (auto-assignment is wired in Phase 6).

    A retried POST with the same Idempotency-Key returns the ORIGINAL order
    with 200 (not 201) so the client can tell a duplicate apart.
    """
    order, created = orders_service.create_order(db, business, body, idempotency_key)
    db.commit()  # single commit covers order + history row (atomic)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return order


@router.get("", response_model=PaginatedOrders)
def list_orders(
    status_filter: str | None = Query(None, alias="status"),
    priority: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    business: User = Depends(require_role("business")),
):
    """Search/filter/paginate ONLY the caller's orders."""
    orders, total = orders_service.list_orders(
        db,
        business_id=business.id,
        status=status_filter,
        priority=priority,
        q=q,
        page=page,
        page_size=page_size,
    )
    return PaginatedOrders(
        items=orders, total=total, page=page, page_size=page_size,
    )


@router.get("/{order_id}", response_model=OrderDetailOut)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    business: User = Depends(require_role("business")),
):
    """Order detail including status history. Another business's order -> 404
    (never 403 — we don't confirm existence of foreign resources)."""
    order = orders_service.get_order_for_business(db, order_id, business.id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


@router.post("/{order_id}/cancel", response_model=OrderDetailOut)
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    business: User = Depends(require_role("business")),
):
    """Cancel only before pickup (PENDING/ASSIGNED/ACCEPTED)."""
    order = orders_service.get_order_for_business(db, order_id, business.id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    try:
        orders_service.cancel_order(db, order, actor_id=business.id)
        db.commit()
    except (orders_service.CancelNotAllowed, InvalidTransition) as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return order
