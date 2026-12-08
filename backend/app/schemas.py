"""Pydantic request/response schemas (v2).

Response models shape what the API returns — e.g. we never send
password_hash to the client.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Role = Literal["admin", "business", "agent"]
Priority = Literal["NORMAL", "HIGH", "URGENT"]
OrderStatus = Literal[
    "PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP",
    "DELIVERED", "CANCELLED", "DELIVERY_FAILED",
]


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: Role


# ---------------------------------------------------------------------------
# Orders (used from Phase 4 onwards, declared here once)
# ---------------------------------------------------------------------------
class OrderCreate(BaseModel):
    customer_name: str = Field(min_length=1, max_length=255)
    customer_phone: str = Field(min_length=10, max_length=15)
    pickup_address: str = Field(min_length=1)
    pickup_lat: float = Field(ge=-90, le=90)
    pickup_lng: float = Field(ge=-180, le=180)
    delivery_address: str = Field(min_length=1)
    delivery_lat: float = Field(ge=-90, le=90)
    delivery_lng: float = Field(ge=-180, le=180)
    expected_at: datetime
    priority: Priority = "NORMAL"


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    agent_id: int | None
    customer_name: str
    customer_phone: str
    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    delivery_address: str
    delivery_lat: float
    delivery_lng: float
    expected_at: datetime
    priority: Priority
    status: OrderStatus
    rejected_agent_ids: list[int] = []
    created_at: datetime
    updated_at: datetime


class OrderDetailOut(OrderOut):
    rejected_agent_ids: list[int] = []
    history: list["StatusHistoryOut"] = []


class StatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: OrderStatus | None
    to_status: OrderStatus
    changed_by: int
    note: str | None
    changed_at: datetime


class PaginatedOrders(BaseModel):
    items: list[OrderOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# Agent (used from Phase 6 onwards)
# ---------------------------------------------------------------------------
class AvailabilityRequest(BaseModel):
    is_available: bool


class StatusUpdateRequest(BaseModel):
    status: Literal["PICKED_UP", "DELIVERED", "DELIVERY_FAILED"]


# ---------------------------------------------------------------------------
# Admin (used from Phase 8 onwards)
# ---------------------------------------------------------------------------
class ReassignRequest(BaseModel):
    agent_id: int


class PriorityChangeRequest(BaseModel):
    priority: Priority
