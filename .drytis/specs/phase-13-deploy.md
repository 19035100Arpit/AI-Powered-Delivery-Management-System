# Phase 13 — Deploy configuration

## Goal
Deployment documentation (no actual deploy needed in this environment): Render settings for
the backend (build command `pip install -r requirements.txt`, start
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, all env vars from §4 incl. COOKIE_SECURE=true,
COOKIE_SAMESITE set per topology, DATABASE_URL = Supabase session-pooler string, LLM vars),
Vercel settings for the frontend (BACKEND_URL env, framework auto-detected), and production
cookie guidance (secure=true; samesite=none only if truly cross-site — the /api rewrite keeps
it same-origin so lax is fine).

## Files
`README.md` deploy section (final README polish is Phase 14).

## Acceptance criteria (running app)
- [ ] A reader can deploy backend to Render and frontend to Vercel following only the documented steps, with every env var listed and explained

## Tests / verification
Doc review only.

## Edge cases
- Note Supabase pooler vs direct connection strings, and that schema.sql must run first.
