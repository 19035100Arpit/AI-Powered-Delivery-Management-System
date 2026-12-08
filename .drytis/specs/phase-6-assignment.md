# Phase 6 — Assignment engine & agent endpoints

## Goal
`services/geo.py` (haversine km). `services/assignment.py`: assign_order(db, order_id) in ONE
transaction per spec §7 (lock order FOR UPDATE; return if not PENDING; lock candidates in
user_id order; filter availability/capacity/rejected; score =
W_DISTANCE*d + W_LOAD*active − PRIORITY_BOOST[p]*(1/(1+d)), URGENT raises distance weight;
lowest score wins; change_status PENDING→ASSIGNED via change_status; assignment_logs row with
breakdown {distance_km, active_orders, priority, weights, score, other candidates} and
human-readable reason; none eligible → stays PENDING). reassign_pending(db) loops PENDING
orders by priority then created_at. Triggers wired: order created, agent reject
(add to rejected_agent_ids, →PENDING, clear agent, re-assign), agent availability=false
(ASSIGNED+ACCEPTED →PENDING with note, reassign_pending), agent available=true and
DELIVERED/DELIVERY_FAILED → reassign_pending. `services/agents.py` + `routers/agent.py`:
GET /agent/orders (own, active first), accept, reject, POST /agent/orders/{id}/status
(PICKED_UP|DELIVERED|DELIVERY_FAILED only), POST /agent/availability.

## Files
`services/geo.py`, `services/assignment.py`, `services/agents.py`, `routers/agent.py`,
`tests/test_assignment.py`, `tests/test_concurrency.py` (basic version; full suite Phase 7).

## Acceptance criteria (running app)
- [ ] New business order is auto-assigned: status ASSIGNED, an agent set, an assignment_logs row with a readable reason
- [ ] Agent sees only own orders; accept → ACCEPTED; reject → order leaves them, goes PENDING then (if another candidate) ASSIGNED to a different agent
- [ ] Agent going unavailable: their ASSIGNED/ACCEPTED orders return to PENDING and get reassigned elsewhere
- [ ] Agent at capacity (3 active) never receives a new assignment
- [ ] If all eligible agents rejected, order stays PENDING with all rejecters in rejected_agent_ids
- [ ] Agent status buttons only accept PICKED_UP→DELIVERED / PICKED_UP→DELIVERY_FAILED / ASSIGNED→ACCEPTED paths; invalid ones 400

## Tests
- [ ] test_assignment: nearest eligible agent wins (scored); urgent ordering; capacity cap; rejection flow; unavailable flow
- [ ] test: no candidate → order remains PENDING, no assignment_logs row

## Edge cases
- Transaction rollback if scoring fails (order stays PENDING, no partial state).
- reject on someone else's order → 404.
