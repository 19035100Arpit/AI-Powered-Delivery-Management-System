# Phase 5 — Seed data

## Goal
`backend/app/seed.py`: idempotent dummy data per spec §9 — 1 admin, 3 businesses,
10 agents (Delhi-area coords, 8 available / 2 unavailable), 50 orders across businesses with
the exact status mix (8 PENDING, 6 ASSIGNED, 6 ACCEPTED, 5 PICKED_UP, 15 DELIVERED,
4 CANCELLED, 4 DELIVERY_FAILED; 2 delayed = active with expected_at in the past), Indian
names/phones/addresses, coords within ~15 km, expected_at from a few hours past to +2 days.
Consistency rules enforced: ≤3 active orders per agent, every order's history rows follow
ALLOWED_TRANSITIONS with increasing timestamps, agented orders have assignment_logs rows
(real scoring function where possible), PENDING orders have no agent. Print demo credentials
and per-status/per-agent counts at the end. Running twice must not duplicate (wipe & recreate OK).

## Files
`backend/app/seed.py` (run as `python -m app.seed`).

## Acceptance criteria (running app)
- [ ] Script runs twice without duplicating; second run reports the same counts
- [ ] Login works for admin@demo.com/Admin@123, business1..3@demo.com/Business@123, agent1..10@demo.com/Agent@123
- [ ] Printed counts match spec §9 exactly (per status) and no agent exceeds 3 active orders
- [ ] Every agented order has an assignment_logs row; every order has a consistent history chain

## Tests / verification
Script's own printed verification summary (status counts, per-agent active counts, a
consistency check pass/fail line) — user inspects output.

## Edge cases
- Agents 9/10 unavailable; delayed orders are active (ASSIGNED/ACCEPTED/PICKED_UP) with past expected_at.
- Seed uses change_status / the same validation — no raw status writes.
