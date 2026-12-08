# Scope

In scope: everything in PROJECT_SPEC.md Sections 1–14 (14 build steps). Out of scope:
real GPS/maps, notifications, real-time updates (websocket/SSE), real data sources,
Supabase Auth/RLS, provider-specific LLM code, payments.

Dev-environment deviations (recorded): MariaDB for dev via portable SQLAlchemy models;
Postgres DDL in `backend/schema.sql` for Supabase. Everything else follows the spec
verbatim. User tests after each step; coding agent stops between steps.
