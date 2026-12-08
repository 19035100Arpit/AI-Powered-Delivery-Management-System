# Phase 1 — Scaffold

## Goal
Create the exact folder structure from spec §3, config files, a runnable FastAPI app
(config.py, db.py, CORS, GET /health) and a runnable Next.js app (Tailwind + shadcn,
`next.config.ts` rewrite of `/api/:path*` to `${BACKEND_URL}/:path*`). Empty placeholder
files for everything listed in §3 so later steps only fill them.

## Files
All paths from spec §3 (empty files are fine at this stage), plus:
- `backend/requirements.txt`: fastapi, uvicorn[standard], sqlalchemy>=2, pymysql, cryptography,
  pydantic>=2, pydantic-settings, python-jose[cryptography] or pyjwt, passlib/bcrypt, openai,
  pytest, httpx (for TestClient). Pinned, minimal.
- `backend/.env.example` exactly per spec §4 (DB URL placeholder + all LLM vars).
- `frontend/.env.example`: BACKEND_URL=http://localhost:8000
- Root `.gitignore` (venv, __pycache__, .env*, node_modules, .next).
- `backend/app/config.py`: pydantic-settings Settings, all §4 fields.
- `backend/app/db.py`: engine (from DATABASE_URL), SessionLocal, get_db dependency.
- `backend/app/main.py`: create_app, CORSMiddleware (FRONTEND_ORIGIN, allow credentials),
  include routers (empty for now), GET /health → {"status":"ok"}.
- `frontend/next.config.ts`: rewrites /api/:path*.

## Acceptance criteria (running app)
- [ ] `uvicorn app.main:app --reload` in backend/ serves GET /health returning {"status":"ok"}
- [ ] `npm run dev` in frontend/ serves the default page on :3000
- [ ] A request to `localhost:3000/api/health` returns the backend health response (rewrite works)
- [ ] Neither .env file is tracked by git

## Tests / verification
Manual: run both, hit /health via the rewrite. No unit tests yet.

## Edge cases
- DATABASE_URL missing → clear startup error message.
- CORS must allow credentials (cookies) with FRONTEND_ORIGIN only (no wildcard).
