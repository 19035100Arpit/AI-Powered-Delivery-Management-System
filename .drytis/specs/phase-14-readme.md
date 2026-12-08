# Phase 14 — README & known limitations

## Goal
`README.md` with: architecture overview, assignment logic + exact scoring formula (weights
and URGENT behavior), concurrency approach (FOR UPDATE, consistent lock ordering),
idempotency approach, status machine (ALLOWED_TRANSITIONS map), demo credentials for all
three roles, how to run locally (backend, seed, frontend, tests), deploy pointers, and
Known limitations: simulated coordinates, simple travel-time estimate, free-tier LLM limits,
no notifications, free-tier cold starts, no real-time updates.

## Files
`README.md` (root).

## Acceptance criteria (running app)
- [ ] README covers all listed sections; the documented scoring formula matches constants.py exactly
- [ ] Following "run locally" from a clean clone works

## Tests / verification
Doc + fresh-clone walkthrough.

## Edge cases
- Document the dev-on-MariaDB vs prod-Supabase-Postgres split so it can be explained in an interview.
