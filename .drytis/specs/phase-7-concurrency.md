# Phase 7 — Concurrency & idempotency tests

## Goal
Full `tests/test_concurrency.py` and `tests/test_idempotency.py`. Concurrency: two order
creations racing for one free agent slot → exactly one gets an agent; no agent ever exceeds
3 active orders; concurrent rejects of the same order don't corrupt state. Idempotency:
repeated POST /orders with the same key → one order row; repeated with same key while first
still in flight → still one. Fix whatever these tests find (the FOR UPDATE locking from
Phase 6 is the mechanism; tests prove it).

## Files
`tests/test_concurrency.py`, `tests/test_idempotency.py`, fixes in
`services/assignment.py` / `services/orders.py` as needed.

## Acceptance criteria (running app)
- [ ] Test suite passes: racing creations → at most one order assigned per free slot, never >3 active per agent
- [ ] Test suite passes: 5 identical POSTs with one key → exactly 1 order
- [ ] No flaky failures across repeated runs

## Tests
- [ ] threads/asyncio running concurrent creations against a one-slot agent pool
- [ ] assertion set covers: assignment count, per-agent active ≤ 3, no 500s

## Edge cases
- Tests use a transactional test DB so they don't pollute dev data.
- SQLite in-memory is NOT sufficient for FOR UPDATE semantics — tests run on the real MariaDB.
