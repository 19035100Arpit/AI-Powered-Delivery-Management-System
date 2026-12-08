# User preferences (Delivery Management System)

- Monorepo `frontend/` (Next.js) + `backend/` (FastAPI); full spec is PROJECT_SPEC.md Sections 1–14.
- Build strictly in the 14-step order; STOP after each step so the user can test it.
- User must be able to explain and debug every part in an interview: keep code simple, typed,
  commented where non-obvious; NO clever abstractions, NO unnecessary libraries.
- Business logic only in `backend/app/services/`; routers thin; single `change_status()` with
  history in same transaction; all queries caller-scoped (404 on foreign resources); AI only
  proposes `pending_actions`; dummy seed data; LLM via OpenAI-compatible env-configured client;
  no secrets in code.
- Follows spec verbatim — flag any deviation before applying it.

# Environment deviations (agreed)
- No Postgres in this container; dev DB is the provisioned MariaDB via portable SQLAlchemy
  models (JSON columns, string statuses). `backend/schema.sql` ships as the pure Supabase
  Postgres DDL for production. Locking still uses FOR UPDATE with consistent ordering.
- See environment-setup.md (researcher) for container details.
