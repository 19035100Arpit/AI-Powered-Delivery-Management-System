"""Order business logic: idempotent create, scoped listing/search, detail
with history, cancel-before-pickup.

Scoping rule (project rule 3): every query here filters on the CALLER's
user id taken from the JWT — never on an id supplied by the client. An
order that belongs to someone else is simply not visible: 404.

Note: Phase 4 creates orders as PENDING without an agent. The assignment
engine (Phase 6) hooks in right after create_order().
"""
from sqlalchemy import or_, select, func
from sqlalchemy.orm import Session, noload

from ..constants import CANCELLABLE_STATUSES
from ..models import Order, OrderStatusHistory, User, utcnow
from .status import change_status


class CancelNotAllowed(Exception):
    """Raised when cancelling an order that is already past pickup (or terminal)."""


def create_order(
    db: Session,
    business: User,
    data,  # schemas.OrderCreate
    idempotency_key: str,
) -> tuple[Order, bool]:
    """Create an order for this business. Returns (order, created).

    Idempotency (Section 8): the client sends a UUID in the Idempotency-Key
    header. UNIQUE(business_id, idempotency_key) in the DB is the real
    guarantee — if the insert hits that constraint, a concurrent request
    won the race and we return ITS order with created=False (router sends 200).

    The header itself is required by the router (422 if missing); a NULL
    key would bypass the unique constraint in MySQL, so we refuse it here too.
    """
    if not idempotency_key:
        raise ValueError("Idempotency-Key header is required")

    # Fast path: same key retried sequentially -> return the existing order.
    existing = db.execute(
        select(Order).where(
            Order.business_id == business.id,
            Order.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    order = Order(
        business_id=business.id,          # server-side ownership, never client-supplied
        customer_name=data.customer_name,
        customer_phone=data.customer_phone,
        pickup_address=data.pickup_address,
        pickup_lat=data.pickup_lat,
        pickup_lng=data.pickup_lng,
        delivery_address=data.delivery_address,
        delivery_lat=data.delivery_lat,
        delivery_lng=data.delivery_lng,
        expected_at=data.expected_at,
        priority=data.priority,
        status="PENDING",
        rejected_agent_ids=[],
        idempotency_key=idempotency_key,
    )
    db.add(order)
    try:
        db.flush()
    except Exception:
        # IntegrityError on the unique constraint = a concurrent duplicate.
        # Roll back the failed insert and fetch the winner's row.
        db.rollback()
        existing = db.execute(
            select(Order).where(
                Order.business_id == business.id,
                Order.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False
        raise  # genuinely unexpected DB error

    # Initial history row (from_status NULL = order was born as PENDING).
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status="PENDING",
            changed_by=business.id,
            note="Order created",
        )
    )
    db.flush()

    # Section 7 trigger: a fresh order goes straight into the assignment
    # engine (same transaction). If no agent qualifies it stays PENDING.
    from .assignment import assign_order  # local import avoids a module cycle
    assign_order(db, order.id)

    return order, True


def list_orders(
    db: Session,
    business_id: int,
    status: str | None = None,
    priority: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Order], int]:
    """List ONLY this business's orders with optional filters + pagination.

    `q` searches customer name, phone, either address, or the numeric order id
    (so a user can paste an id into the same search box).
    Returns (orders, total_matching).
    """
    stmt = select(Order).options(
        noload(Order.history), noload(Order.assignment_logs),
    ).where(Order.business_id == business_id)

    if status:
        stmt = stmt.where(Order.status == status)
    if priority:
        stmt = stmt.where(Order.priority == priority)
    if q:
        like = f"%{q}%"
        conditions = [
            Order.customer_name.ilike(like),
            Order.customer_phone.ilike(like),
            Order.pickup_address.ilike(like),
            Order.delivery_address.ilike(like),
        ]
        if q.isdigit():
            # Exact id match when the query is numeric
            conditions.append(Order.id == int(q))
        stmt = stmt.where(or_(*conditions))

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()

    orders = db.execute(
        stmt.order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return list(orders), total


def get_order_for_business(db: Session, order_id: int, business_id: int) -> Order | None:
    """Fetch an order only if it belongs to this business (else None -> 404)."""
    return db.execute(
        select(Order)
        .options(noload(Order.assignment_logs))
        .where(Order.id == order_id, Order.business_id == business_id)
    ).scalar_one_or_none()


def cancel_order(db: Session, order: Order, actor_id: int, note: str | None = None) -> Order:
    """Business cancel — allowed only before pickup (PENDING/ASSIGNED/ACCEPTED).

    Goes through change_status() so the transition is validated and the
    history row is written atomically.
    """
    if order.status not in CANCELLABLE_STATUSES:
        raise CancelNotAllowed(
            f"Order cannot be cancelled in status {order.status} "
            f"(allowed before pickup: {', '.join(CANCELLABLE_STATUSES)})"
        )
    return change_status(db, order, "CANCELLED", actor_id, note=note or "Cancelled by business")
