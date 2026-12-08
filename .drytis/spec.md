# Delivery Management System — Master Plan

Source of truth: user's PROJECT_SPEC.md (Sections 1–14). Build steps are followed in order,
one step per ticket; the user tests after each step.

## Forced environment adaptation (approved deviation)
- `backend/schema.sql` = pure Supabase Postgres DDL per Section 5 (production path).
- Local dev runs on the provisioned MariaDB via SQLAlchemy portable models:
  `rejected_agent_ids` / `breakdown` / `params` as JSON columns, statuses as validated
  strings. Locking via `SELECT ... FOR UPDATE` with consistent ordering (Section 7).

## Non-negotiable rules
1. Business logic only in `backend/app/services/`; routers thin.
2. One `change_status()` for every status change; history row written in same transaction.
3. Every query scoped to caller; foreign resource → 404.
4. AI never writes directly — only `pending_actions`; confirm re-validates and calls the
   same service function the manual UI uses.
5. Order data = dummy seed only.
6. LLM via OpenAI-compatible client; base URL + model from env; no provider hardcoding.
7. No secrets in code or git; config from env only.

## Phases (= board tickets, in build order)
1. Scaffold monorepo
2. Database schema & models
3. Auth & roles
4. Status machine & order services
5. Seed data
6. Assignment engine & agent endpoints
7. Concurrency & idempotency tests
8. Admin backend (metrics, reassign, priority)
9. Frontend dashboards
10. AI assistant backend
11. Assistant frontend
12. Isolation tests & hardening
13. Deploy configuration docs
14. README & known limitations

The coding agent stops after each ticket so the user can test that step.
