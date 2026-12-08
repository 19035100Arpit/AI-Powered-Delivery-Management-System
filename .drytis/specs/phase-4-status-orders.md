# Phase 4 — Status machine & order services

## Goal
`constants.py` (status/priority enums, ALLOWED_TRANSITIONS exactly per spec §6, weights).
`services/status.py`: change_status(db, order, new_status, actor_id, note) — validates the
transition (400-style error on invalid), writes order_status_history in the same
transaction, clears agent_id when going back to PENDING. `services/orders.py`: idempotent
create (Idempotency-Key header required; unique-constraint conflict → return existing order
with 200), scoped list/filter/search (status, priority, q over customer name/phone/address/id,
page, page_size), get-by-id with history (404 if not caller's), cancel (only PENDING/ASSIGNED/
ACCEPTED, else 400). `routers/orders.py`: thin wrappers, role business.

## Files
`constants.py`, `services/status.py`, `services/orders.py`, `routers/orders.py`,
`tests/test_status_machine.py`, `tests/test_idempotency.py` (basic), `tests/conftest.py`.

## Acceptance criteria (running app)
- [ ] Business creates an order → it appears in GET /orders with status PENDING (assignment comes in Phase 6)
- [ ] Creating again with the same Idempotency-Key returns the SAME order with 200, no duplicate row
- [ ] Missing Idempotency-Key → 422
- [ ] Search by customer name/phone/id substring returns only that business's matching orders
- [ ] Business cancels a PENDING order → status CANCELLED, history row written
- [ ] Cancel of a PICKED_UP order → 400
- [ ] GET /orders/{id} of another business's order → 404 (basic isolation)

## Tests
- [ ] test_status_machine: every allowed transition succeeds and writes exactly one history row; every disallowed one raises
- [ ] test: change_status to PENDING clears agent_id
- [ ] test_idempotency: same key → one order; different key → second order

## Edge cases
- from_status null on first history row. q matches id (numeric) as well as text fields.
- Cancel by a business whose order it isn't → 404 before any status check.
