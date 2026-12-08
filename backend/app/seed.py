"""Dummy data seeder (Section 9) — run with: python -m app.seed

Idempotent: if the admin account already exists, the database is wiped and
recreated from scratch (clean slate), so running it twice yields identical
data. "Wipe and recreate is fine" per the spec.

Consistency rules enforced BY CONSTRUCTION:
* Every status change goes through change_status() — so every order's
  history chain follows ALLOWED_TRANSITIONS automatically.
* History timestamps are back-dated to increasing instants (we pass explicit
  times) so a chain like PENDING->ASSIGNED->ACCEPTED->PICKED_UP->DELIVERED
  has strictly increasing changed_at values.
* Agented orders get an assignment_logs row whose breakdown is produced by
  the REAL scoring function (services.assignment.score_agent) where possible.
* PENDING orders never get an agent; no agent exceeds 3 active orders.

Prints demo credentials and verification counts at the end.
"""
import math
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.constants import (
    ACCEPTED, ACTIVE_STATUSES, ASSIGNED, CANCELLED, DELIVERED, DELIVERY_FAILED,
    NORMAL, PENDING, PICKED_UP, HIGH, URGENT,
    PRIORITY_BOOST, W_DISTANCE, W_DISTANCE_URGENT, W_LOAD,
)
from app.db import SessionLocal, engine
from app.models import (
    Agent, AssignmentLog, Base, Order, OrderStatusHistory, PendingAction, User,
)
from app.security import hash_password
from app.services.status import change_status

random.seed(42)  # deterministic dummy data

# ---------------------------------------------------------------------------
# Accounts (Section 9)
# ---------------------------------------------------------------------------
ADMIN_EMAIL, ADMIN_PW = "admin@demo.com", "Admin@123"
BUSINESS_EMAILS = ["business1@demo.com", "business2@demo.com", "business3@demo.com"]
BUSINESS_PW = "Business@123"
AGENT_PW = "Agent@123"

# ---------------------------------------------------------------------------
# Delhi-area geography (~15 km span) — simulated coordinates, no maps.
# ---------------------------------------------------------------------------
CITY_CENTER = (28.6139, 77.2090)  # Delhi
AREAS = [
    # (name-ish suffix, lat, lng) — spread across the city
    ("Connaught Place", 28.6315, 77.2167),
    ("Karol Bagh", 28.6519, 77.1900),
    ("Dwarka", 28.5921, 77.0460),
    ("Saket", 28.5245, 77.2066),
    ("Rohini", 28.7495, 77.0565),
    ("Lajpat Nagar", 28.5677, 77.2431),
    ("Mayur Vihar", 28.6070, 77.2960),
    ("Rohini Sector 7", 28.7026, 77.1187),
    ("Vasant Kunj", 28.5215, 77.1585),
    ("Pitampura", 28.7036, 77.1319),
    ("Nehru Place", 28.5494, 77.2519),
    ("Janakpuri", 28.6219, 77.0878),
]

CUSTOMER_NAMES = [
    "Aarav Sharma", "Priya Patel", "Rohan Mehta", "Ananya Iyer", "Vikram Singh",
    "Sneha Reddy", "Karan Malhotra", "Isha Gupta", "Arjun Nair", "Meera Joshi",
    "Rahul Verma", "Pooja Desai", "Aditya Rao", "Neha Kapoor", "Siddharth Khan",
    "Tanvi Bhatt", "Manish Tiwari", "Kavya Menon", "Rajesh Pillai", "Divya Saxena",
]

BUSINESS_NAMES = ["QuickKart Retail", "FreshDaily Grocers", "MedPlus Pharmacy"]


def jitter_coord(lat: float, lng: float) -> tuple[float, float]:
    """Small random offset (~±1.5 km) around a base coordinate."""
    return lat + random.uniform(-0.013, 0.013), lng + random.uniform(-0.014, 0.014)


def haversine_km(lat1, lng1, lat2, lng2) -> float:
    """Local copy so the seeder has no import-cycle with services.geo."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def score_agent(agent_lat, agent_lng, active, priority, pickup_lat, pickup_lng):
    """Mirror of services.assignment scoring (kept inline: seed runs before
    Phase 6 wires the service, but must produce the SAME numbers).

    score = W_DISTANCE*d + W_LOAD*active - PRIORITY_BOOST[p] * (1/(1+d))
    URGENT raises the distance weight to W_DISTANCE_URGENT.
    """
    d = haversine_km(agent_lat, agent_lng, pickup_lat, pickup_lng)
    w_distance = W_DISTANCE_URGENT if priority == URGENT else W_DISTANCE
    return (
        w_distance * d
        + W_LOAD * active
        - PRIORITY_BOOST[priority] * (1 / (1 + d))
    ), d


# Exact status mix from Section 9. The listed counts sum to 48, but the spec
# requires 50 orders total — the extra 2 go to DELIVERED (the "about" bucket).
STATUS_MIX = [
    (PENDING, 8), (ASSIGNED, 6), (ACCEPTED, 6), (PICKED_UP, 5),
    (DELIVERED, 17), (CANCELLED, 4), (DELIVERY_FAILED, 4),
]
# 2 of the active ones are DELAYED: expected_at in the past while still active
DELAYED_COUNT = 2

# Per-status history chains (paths through ALLOWED_TRANSITIONS).
# The seeder replays these via change_status(), so validity is guaranteed.
CHAINS = {
    PENDING: [PENDING],
    ASSIGNED: [PENDING, ASSIGNED],
    ACCEPTED: [PENDING, ASSIGNED, ACCEPTED],
    PICKED_UP: [PENDING, ASSIGNED, ACCEPTED, PICKED_UP],
    DELIVERED: [PENDING, ASSIGNED, ACCEPTED, PICKED_UP, DELIVERED],
    DELIVERY_FAILED: [PENDING, ASSIGNED, ACCEPTED, PICKED_UP, DELIVERY_FAILED],
    CANCELLED: None,  # special: cancel from PENDING, ASSIGNED or ACCEPTED
}

HISTORY_NOTES = {
    PENDING: "Order created",
    ASSIGNED: "Auto-assigned to nearest suitable agent",
    ACCEPTED: "Agent accepted the delivery",
    PICKED_UP: "Package picked up from business",
    DELIVERED: "Delivered to customer",
    DELIVERY_FAILED: "Customer unavailable at delivery address",
    CANCELLED: "Cancelled by business before pickup",
}

# Time offsets (in hours) per chain position, back-dated from "now" so that
# timestamps increase along the chain. Ordered dict position = chain index.
CHAIN_HOURS = [0.0, 0.5, 1.0, 2.0, 26.0]  # delivered ~26h after creation


def wipe(db):
    """Delete all rows, children first (FKs), then reset auto-increment."""
    for model in (PendingAction, AssignmentLog, OrderStatusHistory, Order, Agent, User):
        db.query(model).delete()
    db.commit()


def make_users(db):
    users = {}
    admin = User(
        email=ADMIN_EMAIL, password_hash=hash_password(ADMIN_PW),
        name="Demo Admin", role="admin",
    )
    db.add(admin)
    users["admin"] = admin

    businesses = []
    for i, email in enumerate(BUSINESS_EMAILS):
        u = User(email=email, password_hash=hash_password(BUSINESS_PW),
                 name=BUSINESS_NAMES[i], role="business")
        db.add(u)
        businesses.append(u)
    users["businesses"] = businesses

    agents = []
    # 10 agents spread around the city; agents 9 & 10 are unavailable.
    for i in range(1, 11):
        u = User(email=f"agent{i}@demo.com", password_hash=hash_password(AGENT_PW),
                 name=f"Agent {i}", role="agent")
        db.add(u)
        db.flush()
        base = AREAS[(i - 1) % len(AREAS)]
        lat, lng = jitter_coord(base[1], base[2])
        db.add(Agent(
            user_id=u.id, lat=lat, lng=lng,
            is_available=(i <= 8),      # 8 available, 2 unavailable
            max_active=3,
        ))
        agents.append(u)
    users["agents"] = agents
    db.flush()
    return users


def build_orders(db, users):
    """Create exactly 50 orders with the required status mix."""
    businesses = users["businesses"]
    agents = users["agents"][:8]  # only available agents can hold orders
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    statuses = []
    for s, n in STATUS_MIX:
        statuses.extend([s] * n)
    random.shuffle(statuses)
    # Create capacity-hungry (active) orders first, while agent slots are free.
    # Otherwise late PENDING/ASSIGNED chains collapse when all 8x3 slots are taken.
    active_first = [s for s in statuses if s in (ASSIGNED, ACCEPTED, PICKED_UP, DELIVERED, DELIVERY_FAILED)]
    rest = [s for s in statuses if s not in (ASSIGNED, ACCEPTED, PICKED_UP, DELIVERED, DELIVERY_FAILED)]
    statuses = active_first + rest

    # Agents' active-order ledger — never exceed max_active (3).
    active_count = {a.id: 0 for a in agents}
    rejected_pool = {a.id: 0 for a in agents}  # for realism on PENDING orders

    orders = []
    for idx, status in enumerate(statuses):
        business = businesses[idx % len(businesses)]
        pickup_area = random.choice(AREAS)
        delivery_area = random.choice(AREAS)
        pk_lat, pk_lng = jitter_coord(pickup_area[1], pickup_area[2])
        dl_lat, dl_lng = jitter_coord(delivery_area[1], delivery_area[2])

        # expected_at: between a few hours in the past and +2 days.
        # 2 of the ACTIVE orders become DELAYED (expected in the past).
        is_delayed_candidate = status in (ASSIGNED, ACCEPTED, PICKED_UP)
        delayed = False
        if is_delayed_candidate:
            already = sum(1 for entry in orders if entry["delayed"])
            if already < DELAYED_COUNT:
                expected_at = now - timedelta(hours=random.uniform(1, 4))
                delayed = True
            else:
                # Non-delayed ACTIVE orders must stay in the future, otherwise
                # they'd count as delayed too. Others may be in the past
                # (terminal orders with a missed-but-irrelevant ETA).
                expected_at = now + timedelta(hours=random.uniform(1, 48))
        else:
            # Terminal/cancelled orders: ETA may be anywhere in the window.
            expected_at = now + timedelta(hours=random.uniform(-6, 48))

        priority = random.choices([NORMAL, HIGH, URGENT], weights=[6, 2, 1])[0]

        order = Order(
            business_id=business.id,
            customer_name=random.choice(CUSTOMER_NAMES),
            customer_phone=f"9{random.randint(100000000, 999999999)}",  # 10 digits, starts with 9
            pickup_address=f"{random.randint(1, 150)}, {pickup_area[0]}, New Delhi",
            pickup_lat=pk_lat, pickup_lng=pk_lng,
            delivery_address=f"{random.randint(1, 150)}, {delivery_area[0]}, New Delhi",
            delivery_lat=dl_lat, delivery_lng=dl_lng,
            expected_at=expected_at,
            priority=priority,
            status="PENDING",            # real status applied via change_status below
            rejected_agent_ids=[],
            idempotency_key=f"seed-{idx + 1:03d}",
            created_at=now - timedelta(hours=CHAIN_HOURS[0] + random.uniform(0, 1)),
        )
        db.add(order)
        db.flush()

        chain = CHAINS[status]
        if status == CANCELLED:
            # Cancel from a random pre-pickup state (PENDING/ASSIGNED/ACCEPTED).
            cancel_from = random.choice([PENDING, ASSIGNED, ASSIGNED, ACCEPTED])
            chain = [PENDING] + ([ASSIGNED] if cancel_from != PENDING else []) \
                + ([ACCEPTED] if cancel_from == ACCEPTED else [])
            chain = chain + [CANCELLED]

        agent = None
        # --- Initial history row ---
        created_h = OrderStatusHistory(
            order_id=order.id, from_status=None, to_status=PENDING,
            changed_by=business.id, note=HISTORY_NOTES[PENDING],
            changed_at=order.created_at,
        )
        db.add(created_h)

        prev = PENDING
        t_base = order.created_at
        agent = None
        for step, target in enumerate((chain[1:] if chain[0] == PENDING else chain)):
            if target == prev:
                continue
            if target == ASSIGNED:
                # Choose ONE agent for the whole chain (they accept, pick up, deliver).
                candidates = [a for a in agents if active_count[a.id] < 3]
                if not candidates:
                    break  # order stays PENDING (chain ends here)
                scored = sorted(
                    candidates,
                    key=lambda a: score_agent(
                        _agent_row(db, a.id).lat, _agent_row(db, a.id).lng,
                        active_count[a.id], order.priority, order.pickup_lat, order.pickup_lng,
                    )[0],
                )
                agent = scored[0]
                row_agent = _agent_row(db, agent.id)
                score, dist = score_agent(
                    row_agent.lat, row_agent.lng, active_count[agent.id],
                    order.priority, order.pickup_lat, order.pickup_lng,
                )
                t = t_base + timedelta(hours=CHAIN_HOURS[min(step + 1, len(CHAIN_HOURS) - 1)])
                change_status(db, order, target, actor_id=agent.id,
                              note=HISTORY_NOTES[target])
                _backdate_last_history(db, order, t)
                order.agent_id = agent.id
                db.add(AssignmentLog(
                    order_id=order.id, agent_id=agent.id,
                    score=round(score, 4),
                    breakdown={
                        "distance_km": round(dist, 3),
                        "active_orders": active_count[agent.id],
                        "priority": order.priority,
                        "weights": {
                            "w_distance": W_DISTANCE_URGENT if order.priority == URGENT else W_DISTANCE,
                            "w_load": W_LOAD,
                            "priority_boost": PRIORITY_BOOST[order.priority],
                        },
                        "score": round(score, 4),
                        "candidates": [
                            {"agent_id": a.id, "score": round(score_agent(
                                _agent_row(db, a.id).lat, _agent_row(db, a.id).lng,
                                active_count[a.id], order.priority,
                                order.pickup_lat, order.pickup_lng)[0], 4)}
                            for a in scored[:5]
                        ],
                    },
                    reason=f"Auto-assigned: lowest score {score:.2f} "
                           f"({dist:.1f} km from pickup, {active_count[agent.id]} active)",
                ))
                active_count[agent.id] += 1
            elif target in (ACCEPTED, PICKED_UP):
                # Same agent continues the chain (they accepted it).
                t = t_base + timedelta(hours=CHAIN_HOURS[min(step + 1, len(CHAIN_HOURS) - 1)])
                change_status(db, order, target, actor_id=agent.id,
                              note=HISTORY_NOTES[target])
                _backdate_last_history(db, order, t)
            elif target == CANCELLED:
                t = t_base + timedelta(hours=CHAIN_HOURS[min(step + 1, len(CHAIN_HOURS) - 1)])
                change_status(db, order, CANCELLED, actor_id=business.id,
                              note=HISTORY_NOTES[CANCELLED])
                _backdate_last_history(db, order, t)
                if agent is not None:
                    active_count[agent.id] -= 1  # cancel releases the slot
                    agent = None
            else:  # DELIVERED / DELIVERY_FAILED
                t = t_base + timedelta(hours=CHAIN_HOURS[min(step + 1, len(CHAIN_HOURS) - 1)])
                change_status(db, order, target, actor_id=agent.id,
                              note=HISTORY_NOTES[target])
                _backdate_last_history(db, order, t)
                if agent is not None:
                    active_count[agent.id] -= 1  # finished releases the slot
                    agent = None
            prev = target

        orders.append({"order": order, "delayed": delayed})
    db.flush()
    return orders


def _agent_row(db, user_id) -> Agent:
    return db.get(Agent, user_id)


def _backdate_last_history(db, order, when: datetime):
    """change_status stamps changed_at=now(); the seeder needs increasing
    past timestamps, so rewrite the just-created row's changed_at."""
    row = max(order.history, key=lambda h: h.id)
    row.changed_at = when
    db.flush()


def verify_and_print(db, users):
    """Print credentials, per-status counts and per-agent active counts."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    print("\n" + "=" * 62)
    print("DEMO CREDENTIALS")
    print("=" * 62)
    print(f"  Admin    : {ADMIN_EMAIL} / {ADMIN_PW}")
    for e in BUSINESS_EMAILS:
        print(f"  Business : {e} / {BUSINESS_PW}")
    print(f"  Agents   : agent1@demo.com .. agent10@demo.com / {AGENT_PW}")
    print("             (agents 9 and 10 are unavailable)")

    print("\nORDERS PER STATUS (target: 8/6/6/5/17/4/4 = 50)")
    for s, _ in STATUS_MIX:
        n = db.execute(select(Order).where(Order.status == s)).scalars().all()
        print(f"  {s:<16} {len(n)}")

    delayed = db.execute(select(Order).where(Order.status.in_(ACTIVE_STATUSES))).scalars().all()
    delayed = [o for o in delayed if o.expected_at < now]
    print(f"  Delayed (active, past expected_at): {len(delayed)}  (target {DELAYED_COUNT})")

    print("\nAGENT ACTIVE-ORDER COUNTS (cap 3)")
    agents = db.execute(select(Agent)).scalars().all()
    ok = True
    for a in sorted(agents, key=lambda x: x.user_id):
        n = db.execute(
            select(Order).where(Order.agent_id == a.user_id, Order.status.in_(ACTIVE_STATUSES))
        ).scalars().all()
        flag = "OK" if len(n) <= a.max_active else "VIOLATION"
        ok = ok and len(n) <= a.max_active
        print(f"  agent{a.user_id}: active={len(n)}/{a.max_active}  available={a.is_available}  [{flag}]")

    # Consistency checks
    print("\nCONSISTENCY CHECKS")
    orders = db.execute(select(Order)).scalars().all()
    problems = []
    for o in orders:
        hist = sorted(o.history, key=lambda h: h.changed_at)
        if o.status == PENDING and o.agent_id is not None:
            problems.append(f"order {o.id}: PENDING with agent")
        if o.status != PENDING and o.agent_id is None and o.status not in (CANCELLED,):
            problems.append(f"order {o.id}: {o.status} without agent")
        if o.agent_id is not None and db.query(AssignmentLog).filter_by(order_id=o.id).count() == 0:
            problems.append(f"order {o.id}: agented without assignment_logs")
        for h in hist:
            if h.from_status is not None:
                allowed = ALLOWED_SAFE.get(h.from_status, set())
                if h.to_status not in allowed:
                    problems.append(f"order {o.id}: illegal {h.from_status}->{h.to_status}")
        times = [h.changed_at for h in hist]
        if times != sorted(times):
            problems.append(f"order {o.id}: history not time-ordered")
    if problems:
        ok = False
        for p in problems[:20]:
            print("  FAIL:", p)
    print("  ALL CONSISTENT" if ok and not problems else f"  {len(problems)} PROBLEM(S)")
    print("=" * 62 + "\n")
    return ok


# ALLOWED_TRANSITIONS without importing services.status (avoids cycle at module load)
from app.constants import ALLOWED_TRANSITIONS as ALLOWED_SAFE  # noqa: E402


def main():
    # Idempotency: presence of the admin account means data already seeded.
    db = SessionLocal()
    try:
        if db.execute(select(User).where(User.email == ADMIN_EMAIL)).scalar_one_or_none():
            print("Seed data found — wiping and recreating (idempotent run).")
            wipe(db)
        else:
            # Still wipe to guarantee a clean slate on a partially-used DB.
            wipe(db)

        Base.metadata.create_all(engine)
        users = make_users(db)
        orders = build_orders(db, users)
        db.commit()
        print(f"Seeded {len(orders)} orders, 1 admin, 3 businesses, 10 agents.")
        verify_and_print(db, users)
    finally:
        db.close()


if __name__ == "__main__":
    main()
