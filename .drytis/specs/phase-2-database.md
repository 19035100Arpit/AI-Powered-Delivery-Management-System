# Phase 2 — Database schema & models

## Goal
Write `backend/schema.sql` as production Supabase Postgres DDL (spec §5 verbatim: enums,
jsonb, int[], UNIQUE(business_id,idempotency_key), all 5 indexes). Write `backend/app/models.py`
as portable SQLAlchemy 2.0 models matching the same columns (dev DB is MariaDB: JSON columns
for rejected_agent_ids/breakdown/params, string + Python-validated statuses).

## Files
`backend/schema.sql`, `backend/app/models.py`.

## Acceptance criteria (running app)
- [ ] `Base.metadata.create_all()` on the dev DB creates all 6 tables
- [ ] A second run of create_all is a no-op (no duplicate/error)
- [ ] Inserting an order with a duplicate (business_id, idempotency_key) fails at the DB level
- [ ] schema.sql, run as-is, creates the same 6 tables in a Postgres database (documented; user runs in Supabase SQL editor)

## Tests / verification
A quick python snippet (or pytest smoke) that creates tables, inserts a user+order+history row,
and asserts the unique constraint raises IntegrityError.

## Edge cases
- nullable agent_id, nullable from_status, nullable result — all must be nullable.
- rejected_agent_ids default empty; max_active default 3.
