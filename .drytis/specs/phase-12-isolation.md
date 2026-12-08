# Phase 12 — Isolation tests & hardening

## Goal
`tests/test_auth_isolation.py`: business A cannot read, cancel, or list business B's orders
(404/403 as appropriate, and B's orders never appear in A's list); an agent cannot see
unassigned orders; an agent cannot act on orders not assigned to them; every role blocked
from every other role's endpoint groups (business→/admin/*, agent→/orders create, etc.);
unauthenticated access → 401 everywhere except /auth/login and /health. Then a full pass
over all routers/services checking every query is scoped to the caller (no id trusted from
the client for ownership).

## Files
`tests/test_auth_isolation.py`, scoping fixes anywhere found.

## Acceptance criteria (running app)
- [ ] Full isolation suite passes
- [ ] Business B's order ids are unusable in A's cancel/detail calls (404, no data leak in the error)
- [ ] Role crossing returns 403 on every endpoint group

## Tests
- [ ] parametrized matrix: role × endpoint group → expected 401/403/404
- [ ] list endpoints leak-tested (A's list never contains B's ids)

## Edge cases
- Admin is the only role with global reads. AI endpoints admin-only, ownership-checked on actions.
