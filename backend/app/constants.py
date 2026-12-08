"""Shared constants: statuses, priorities, the transition table and the
scoring weights used by the assignment engine (Phase 6).

The ALLOWED_TRANSITIONS map is THE definition of the order lifecycle —
services/status.change_status() refuses any move not listed here and
writes a history row for every move that is.
"""
from typing import Final

# --- Statuses ---------------------------------------------------------------
PENDING = "PENDING"
ASSIGNED = "ASSIGNED"
ACCEPTED = "ACCEPTED"
PICKED_UP = "PICKED_UP"
DELIVERED = "DELIVERED"
CANCELLED = "CANCELLED"
DELIVERY_FAILED = "DELIVERY_FAILED"

ORDER_STATUSES: Final = (
    PENDING, ASSIGNED, ACCEPTED, PICKED_UP, DELIVERED, CANCELLED, DELIVERY_FAILED,
)

# --- Priorities -------------------------------------------------------------
NORMAL = "NORMAL"
HIGH = "HIGH"
URGENT = "URGENT"
PRIORITIES: Final = (NORMAL, HIGH, URGENT)

# --- Status machine (Section 6, verbatim) ------------------------------------
ALLOWED_TRANSITIONS: Final[dict[str, set[str]]] = {
    "PENDING":   {"ASSIGNED", "CANCELLED"},
    "ASSIGNED":  {"ACCEPTED", "PENDING", "CANCELLED"},   # -> PENDING = agent rejected
    "ACCEPTED":  {"PICKED_UP", "PENDING", "CANCELLED"},  # -> PENDING = agent became unavailable
    "PICKED_UP": {"DELIVERED", "DELIVERY_FAILED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
    "DELIVERY_FAILED": set(),
}

# A business may cancel only BEFORE pickup (Section 6).
CANCELLABLE_STATUSES: Final = (PENDING, ASSIGNED, ACCEPTED)

# "Active order" for an agent = being worked on but not finished (Section 5).
ACTIVE_STATUSES: Final = (ASSIGNED, ACCEPTED, PICKED_UP)
TERMINAL_STATUSES: Final = (DELIVERED, CANCELLED, DELIVERY_FAILED)

# --- Assignment scoring weights (Section 7) ----------------------------------
# score = W_DISTANCE * distance_km + W_LOAD * active_orders
#         - PRIORITY_BOOST[priority] * (1 / (1 + distance_km))
# Lower score wins. For URGENT the distance weight is raised so urgent
# orders go to the nearest agent, not just the least-busy one.
W_DISTANCE: Final = 1.0
W_DISTANCE_URGENT: Final = 3.0   # raised weight when priority == URGENT
W_LOAD: Final = 0.5

PRIORITY_BOOST: Final[dict[str, float]] = {
    NORMAL: 0.2,
    HIGH: 0.5,
    URGENT: 1.0,
}

# --- Travel-time estimate (metrics, Phase 8) ---------------------------------
# Assumed average speed for the delayed-order estimate: 30 km/h.
ASSUMED_SPEED_KMH: Final = 30.0
# Fixed penalty (minutes) added to the remaining-time estimate for PENDING
# orders that have no agent yet (they also have to wait for pickup).
PENDING_WAIT_PENALTY_MIN: Final = 10.0
