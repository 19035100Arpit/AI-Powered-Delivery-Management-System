"""SQLAlchemy 2.0 models — the ORM mirror of backend/schema.sql.

Production (Supabase) uses the Postgres DDL in schema.sql. The dev database
in this workspace is MariaDB, so the models here are written portably:

* Enum columns -> String columns; valid values are enforced in Python
  (Pydantic schemas + constants.ALLOWED_TRANSITIONS), which is where the
  spec's business rules live anyway.
* Postgres-only types (int[], jsonb) -> portable JSON columns.
* Timestamps -> timezone-naive DATETIME in UTC (MariaDB has no real timestamptz);
  every writer uses datetime.now(timezone.utc) and strips tzinfo.

Column names and constraints match schema.sql exactly.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def utcnow() -> datetime:
    """Uniform UTC timestamp for created_at / updated_at defaults."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(255), nullable=False)
    # One of: admin / business / agent (validated by Pydantic + deps.require_role)
    role = Column(String(20), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    # One-to-one extension for agents (None for admin/business users)
    agent_profile = relationship(
        "Agent", back_populates="user", uselist=False, lazy="joined"
    )


class Agent(Base):
    __tablename__ = "agents"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    is_available = Column(Boolean, nullable=False, default=True)
    # Capacity cap used by the assignment engine (Section 7)
    max_active = Column(Integer, nullable=False, default=3)

    user = relationship("User", back_populates="agent_profile")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        # Idempotent creation: same business + same Idempotency-Key = same order
        UniqueConstraint("business_id", "idempotency_key", name="uq_orders_business_idempotency"),
        Index("ix_orders_business", "business_id"),
        Index("ix_orders_agent_status", "agent_id", "status"),
        Index("ix_orders_status", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    business_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    agent_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    customer_name = Column(String(255), nullable=False)
    customer_phone = Column(String(20), nullable=False)

    pickup_address = Column(Text, nullable=False)
    pickup_lat = Column(Float, nullable=False)
    pickup_lng = Column(Float, nullable=False)

    delivery_address = Column(Text, nullable=False)
    delivery_lat = Column(Float, nullable=False)
    delivery_lng = Column(Float, nullable=False)

    expected_at = Column(DateTime, nullable=False)

    # NORMAL / HIGH / URGENT — validated by Pydantic
    priority = Column(String(10), nullable=False, default="NORMAL")
    # PENDING / ASSIGNED / ACCEPTED / PICKED_UP / DELIVERED / CANCELLED / DELIVERY_FAILED
    # All writes go through services.status.change_status() (Section 6).
    status = Column(String(20), nullable=False, default="PENDING")

    # Agents who rejected this order; JSON list of ints (int[] in schema.sql)
    rejected_agent_ids = Column(JSON, nullable=False, default=list)

    # Client-generated UUID from the Idempotency-Key header
    idempotency_key = Column(String(64), nullable=True)

    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    business = relationship("User", foreign_keys=[business_id])
    agent = relationship("User", foreign_keys=[agent_id])
    history = relationship(
        "OrderStatusHistory", back_populates="order", lazy="selectin",
        order_by="OrderStatusHistory.changed_at",
    )
    assignment_logs = relationship("AssignmentLog", back_populates="order", lazy="selectin")


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"
    __table_args__ = (Index("ix_history_order", "order_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    # NULL for the initial PENDING row
    from_status = Column(String(20), nullable=True)
    to_status = Column(String(20), nullable=False)
    changed_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    note = Column(Text, nullable=True)
    changed_at = Column(DateTime, nullable=False, default=utcnow)

    order = relationship("Order", back_populates="history")
    changed_by_user = relationship("User", foreign_keys=[changed_by])


class AssignmentLog(Base):
    __tablename__ = "assignment_logs"
    __table_args__ = (Index("ix_assignment_logs_order", "order_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    agent_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    score = Column(Numeric(10, 4), nullable=True)
    # Scoring breakdown: distance_km, active_orders, priority, weights, score, candidates
    breakdown = Column(JSON, nullable=True)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    order = relationship("Order", back_populates="assignment_logs")
    agent = relationship("User", foreign_keys=[agent_id])


class PendingAction(Base):
    __tablename__ = "pending_actions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    admin_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    # REASSIGN / CHANGE_PRIORITY
    type = Column(String(30), nullable=False)
    # {"order_id": ..., "agent_id": ...} or {"order_id": ..., "priority": ...}
    params = Column(JSON, nullable=False)
    # PENDING / CONFIRMED / CANCELLED / FAILED / EXPIRED
    status = Column(String(20), nullable=False, default="PENDING")
    result = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    expires_at = Column(DateTime, nullable=False)

    admin = relationship("User", foreign_keys=[admin_id])
