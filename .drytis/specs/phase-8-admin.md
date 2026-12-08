# Phase 8 — Admin backend

## Goal
`services/metrics.py`: totals (total, pending, active, completed, failed, delayed,
available agents, workload per agent). Delayed logic per spec §8: non-terminal AND
(expected_at < now() OR now() + estimated_remaining_min > expected_at); remaining time from
(agent→pickup + pickup→delivery) haversine distance ÷ 30 km/h; PENDING orders without agent
use pickup→delivery + fixed wait penalty. `routers/admin.py`: GET /admin/metrics,
GET /admin/orders (all, filters), GET /admin/orders/{id}, GET /admin/agents,
GET /admin/businesses, POST /admin/orders/{id}/reassign ({agent_id}: validate exists/
available/under capacity/not terminal; move through valid statuses; history + assignment_logs
"manual reassignment by admin"), POST /admin/orders/{id}/priority ({priority}).

## Files
`services/metrics.py`, `routers/admin.py`, additions to constants if needed.

## Acceptance criteria (running app)
- [ ] GET /admin/metrics returns all 8 numbers and they match the seeded data
- [ ] Delayed count includes the 2 seeded delayed orders and excludes delivered/cancelled
- [ ] Workload table lists every agent with active/max_active
- [ ] Reassign moves an order to a valid agent: history row + assignment_logs row with "manual reassignment by admin"
- [ ] Reassign to an unavailable/full-capacity agent → 400; reassign a DELIVERED order → 400
- [ ] Priority change persists and shows in order details

## Tests
- [ ] metrics numbers vs constructed fixture state
- [ ] delayed estimation for PENDING (no agent) vs agented order
- [ ] invalid reassign cases (unavailable, at capacity, terminal)

## Edge cases
- Manual reassign is allowed even into PENDING-eligible agents regardless of score.
- Reassign during ASSIGNED → goes directly to the new agent (ASSIGNED stays ASSIGNED; no
  illegal intermediate states in history).
