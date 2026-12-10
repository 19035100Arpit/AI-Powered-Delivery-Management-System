# Delivery Management System

Multi-user delivery management: **businesses** place orders, **agents**
accept and deliver them, and all roles receive scoped AI analytics. Admins
can also propose (but never directly execute) operational changes.

- `backend/` — FastAPI (Python 3.11+), SQLAlchemy 2.0, Pydantic v2
- `frontend/` — Next.js App Router (TypeScript, Tailwind CSS)
- `backend/schema.sql` — Supabase Postgres DDL (production)
- Portable SQLAlchemy models run the same schema on MariaDB for local dev

---

## Architecture overview

```
browser ── same-origin /api/* ── Next.js rewrite ── FastAPI ── Postgres (Supabase)
                                     (Vercel)       (Render)     or MariaDB (dev)
```

- **Thin routers, fat services.** HTTP layer (`app/routers/`) only parses,
  authorizes and delegates. All business logic lives in `app/services/`:
  `status.py` (status machine), `orders.py` (creation/idempotency),
  `assignment.py` (scoring engine), `agents.py` (agent flows),
  `metrics.py` (admin KPIs), `admin.py` (manual overrides), `ai_tools.py`
  (assistant tools), and `dynamic_database.py` (schema discovery and
  guarded read-only analytics).
- **One door for every status change.** `services/status.change_status()`
  validates the transition against `ALLOWED_TRANSITIONS` and writes the
  `order_status_history` row in the **same transaction**. No other code path
  mutates `order.status`.
- **Everything is scoped to the caller.** Every query filters by the user id
  from the JWT; a foreign resource id is indistinguishable from a
  nonexistent one (404, no existence leak). Admin is the only global reader.
- **The AI never writes data.** It can only insert `pending_actions` rows
  (10-minute expiry) that execute through the *same* admin service functions
  as the manual UI — after the admin presses Confirm, and only after
  re-validation at confirm time.
- **Dynamic analytics is read-only.** The assistant discovers relevant
  tables and relationships from SQLAlchemy inspection, generates SQL at
  runtime, and validates it with SQLGlot before execution. Admin analytics
  are global; business queries are restricted to that business's orders;
  delivery-agent queries are restricted to orders assigned to that agent.
  Credentials, email addresses, and customer phone numbers are excluded from
  model context and SQL results. Writes remain on the existing action flows.

## Status machine

`ALLOWED_TRANSITIONS` (from `backend/app/constants.py` — the single
definition of the lifecycle):

```
PENDING   -> ASSIGNED, CANCELLED
ASSIGNED  -> ACCEPTED, PENDING, CANCELLED     # -> PENDING = agent rejected
ACCEPTED  -> PICKED_UP, PENDING, CANCELLED    # -> PENDING = agent went offline
PICKED_UP -> DELIVERED, DELIVERY_FAILED
DELIVERED / CANCELLED / DELIVERY_FAILED       # terminal
```

A business may cancel only **before pickup** (`PENDING`, `ASSIGNED`,
`ACCEPTED`). Returning an order to `PENDING` (rejection / offline) always
clears `agent_id` — the order re-enters the assignment pool.

## Assignment logic

When an order is created (and every time it falls back to `PENDING`), the
engine (`services/assignment.py`) picks the best agent:

1. Lock the order `SELECT ... FOR UPDATE`; skip if it is no longer `PENDING`.
2. Candidate agents: `is_available`, `active_orders < max_active` (default
   cap 3), not in the order's `rejected_agent_ids` — locked in consistent
   `user_id` order to avoid deadlocks.
3. Score each candidate (haversine distance to the pickup point):

   ```
   score = W_DISTANCE · distance_km + W_LOAD · active_orders
           − PRIORITY_BOOST · (1 / (1 + distance_km))

   W_DISTANCE = 1.0   (3.0 for URGENT — nearest agent wins, not least busy)
   W_LOAD     = 0.5
   PRIORITY_BOOST = 0.2 NORMAL · 0.5 HIGH · 1.0 URGENT
   ```

   Lower score wins; every candidate's full `breakdown` (distance, load,
   weights) is stored in `assignment_logs` for auditability — the
   assistant's `explain_assignment` tool reads it back.
4. No eligible agent → the order stays `PENDING`; `reassign_pending` sweeps
   it later by priority, then `created_at`.

## Concurrency approach

- Postgres row locks (`FOR UPDATE`) on the order and on candidate agents
  make races impossible: two simultaneous orders for an agent's last free
  slot resolve to exactly one assignment; the loser stays `PENDING` and is
  swept later. Capacity checks use locking reads too.
- Agents are locked in consistent primary-key order → no lock-order
  deadlocks.
- Idempotent order creation: the client sends an `Idempotency-Key` UUID
  header; uniqueness is enforced by `UNIQUE (business_id, idempotency_key)`.
  A replay returns the **original** order (HTTP 200) instead of creating a
  duplicate — even if two identical requests race, the unique constraint
  decides and one row wins.

## Demo credentials

| Role | Email | Password |
|---|---|---|
| Admin | `admin@demo.com` | `Admin@123` |
| Business 1–3 | `business1@demo.com` … `business3@demo.com` | `Business@123` |
| Agent 1–10 | `agent1@demo.com` … `agent10@demo.com` | `Agent@123` |

Seeded data (idempotent seeder): 50 orders — 8 PENDING, 6 ASSIGNED, 6
ACCEPTED, 5 PICKED_UP, 17 DELIVERED, 4 CANCELLED, 4 DELIVERY_FAILED, exactly
2 delayed — no agent over 3 active orders.

## Running locally

Prereqs: Python 3.11+, Node 20+, a MySQL-compatible DB (or point
`DATABASE_URL` at any Supabase/Postgres instance).

```bash
# --- backend ---
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in DATABASE_URL, JWT_SECRET, LLM vars
uvicorn app.main:app --port 8000        # http://localhost:8000/health

# --- demo data (replaces everything in the target DB!) ---
python -m app.seed

# --- frontend ---
cd ../frontend
npm install
npm run dev                   # http://localhost:3000  (BACKEND_URL=http://localhost:8000)

# --- tests: status machine, idempotency, assignment, concurrency, admin,
#     AI actions, dynamic SQL validation, and auth isolation ---
cd ../backend
pytest -q
```

The frontend proxies `/api/*` to the backend, so the browser stays
same-origin and the session cookie needs no cross-site configuration in dev
(`COOKIE_SECURE=false`, `COOKIE_SAMESITE=lax`).

**Deploying to production (Render + Vercel + Supabase):** see the
[deployment section](#deploying-to-production) below — including the
Supabase schema step, pooler guidance and the full environment-variable
tables.

## Deploying to production

Target topology: **backend on Render**, **frontend on Vercel**, **Postgres on
Supabase**. The frontend talks to the backend through a same-origin `/api/*`
rewrite (Next.js proxy), so the session cookie stays first-party.

### Step 0 — Supabase (database, do this FIRST)

1. Create a project at [supabase.com](https://supabase.com).
2. Open **SQL Editor** and run the whole of `backend/schema.sql`.
   It is idempotent (`IF NOT EXISTS` everywhere) and creates the enums, six
   tables, indexes and the `updated_at` trigger. **The app expects the schema
   to exist — run this before the first backend boot.**
3. Get the connection string: **Project Settings → Database → Connection
   string → URI**, and pick the right variant:
   - **Session pooler** (port `5432`, recommended for Render): goes through
     Supavisor, survives ephemeral dynos. Use this for `DATABASE_URL`.
   - **Direct** (port `5432` on `db.<ref>.supabase.co`): fine too, but a
     deploy restart drops all connections and IPv6-only direct hosts can be
     unreachable from some networks.
   - **Transaction pooler** (port `6543`): NOT suitable — the assignment
     engine relies on `SELECT ... FOR UPDATE` and session state that a
     transaction-pooled connection does not guarantee.
4. Convert it to SQLAlchemy form — scheme `postgresql://` becomes
   `postgresql+psycopg://`:
   ```
   postgresql+psycopg://postgres.<ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```
   URL-encode special characters in the password (`@` → `%40` etc.).
5. (Optional) Seed demo data later with `python -m app.seed` (see Step 3).

### Step 1 — Backend on Render

Create a **Web Service** from your Git repo, root directory `backend/`:

| Setting | Value |
|---|---|
| Runtime | Python 3.11+ |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/health` |

**Environment variables** (Settings → Environment):

| Variable | Value | Why |
|---|---|---|
| `DATABASE_URL` | Supabase session-pooler string (Step 0.4) | DB connection |
| `JWT_SECRET` | long random string (`openssl rand -hex 32`) | Signs session JWTs — rotating it logs everyone out |
| `JWT_EXPIRE_MINUTES` | `480` (8 h) or your policy | Session lifetime |
| `FRONTEND_ORIGIN` | `https://<your-app>.vercel.app` (no trailing slash) | CORS allow-list; the frontend calls `/api/*` same-origin but keep it correct anyway |
| `COOKIE_SECURE` | `true` | Cookie only sent over HTTPS — required in production |
| `COOKIE_SAMESITE` | `lax` | See "Cookie guidance" below |
| `LLM_BASE_URL` | your provider's **OpenAI-compatible** base URL (e.g. `https://llm.example.com/v1`) | AI assistant backend |
| `LLM_API_KEY` | key for that provider | Never hardcode; env only |
| `LLM_MODEL` | a model on that provider that supports **tool calling** | The assistant is tool-driven |
| `LLM_MAX_STEPS` | `5` | Max tool-calling turns per chat message |

Dynamic analytics has a 5-second database statement timeout and a 200-row
result cap. Schema metadata is cached for five minutes and can be refreshed
in-process with `refresh_schema_cache()`; it needs no Supabase schema
migration or additional environment variable. `sqlglot` is installed from
`backend/requirements.txt` by the normal Render build. Never put
`DATABASE_URL` or `LLM_API_KEY` in Vercel/frontend variables.

Notes:
- The API paths are `/auth/*`, `/orders/*`, `/agent/*`, `/admin/*`, `/ai/*` —
  there is no `/api` prefix on the backend itself; the Next.js rewrite adds it.
- Seed after first deploy (Shell access or a one-off job):
  `python -m app.seed`. It is idempotent (wipes and recreates the demo set,
  50 orders / 3 businesses / 10 agents / admin) — **do not run it on a
  database with real data**, it replaces everything.

### Step 2 — Frontend on Vercel

Import the same repo, root directory `frontend/`. Next.js is auto-detected;
build command (`next build`) and output need no overrides.

**Environment variables:**

| Variable | Value | Why |
|---|---|---|
| `BACKEND_URL` | `https://<your-service>.onrender.com` (no trailing slash, no `/api`) | Target of the `/api/:path*` rewrite in `next.config.ts` — all browser calls stay same-origin |

That is the only required variable. The session cookie flows to the browser
from your Vercel domain and is proxied to the backend with each `/api` call.

### Step 3 — Verify the deployment

1. Backend: `curl https://<backend>/health` → `{"status":"ok"}`.
2. Frontend: open the Vercel URL → redirected to `/login`.
3. Log in as `admin@demo.com` / `Admin@123` (after seeding) → Admin dashboard
   shows metrics.
4. Try the assistant (Admin → AI Assistant): "How many orders are pending?"
   should answer from live data; a proposal should produce a confirmation card.
5. Business and delivery-agent users can also ask novel analytics questions
   from their AI assistant page. The backend scopes business data to owned
   orders and agent data to assigned orders.
5. If login loops back to `/login`: re-check `COOKIE_SECURE` (must be `true`
   on HTTPS) and that `BACKEND_URL` has no trailing slash.

### Cookie guidance (why `lax` and not `none`)

- The browser only ever talks to your Vercel origin; `/api/*` is rewritten
  server-side to the backend. The cookie is set and read **same-origin** —
  `SameSite=Lax` + `Secure` is the correct, strict choice.
- `SameSite=None` is ONLY needed if you bypass the rewrite and point the
  browser at the backend domain directly (cross-site cookie). That also
  requires CORS with credentials and `COOKIE_SECURE=true`. Prefer the rewrite.
- `COOKIE_SECURE=false` is for local HTTP development only.

### Scaling / operations notes

- All state is in Postgres; backend and frontend are stateless and scale
  horizontally.
- Status transitions and history rows are written in one transaction via a
  single `change_status()`; assignment uses row locking, safe under
  concurrency.
- The AI assistant never writes data directly — it proposes `pending_actions`
  rows that expire in 10 minutes and execute only on explicit confirmation.

## Known limitations

- **Simulated coordinates.** Agents' lat/lng are static seed values, not live
  GPS. Distance is haversine "as the crow flies", not road distance.
- **Simple travel-time estimate.** The delayed-order heuristic assumes a
  flat 30 km/h plus a fixed 10-minute wait penalty for unassigned orders —
  no traffic, no per-route times.
- **Free-tier LLM limits.** The assistant runs on an OpenAI-compatible
  free-tier gateway: rate limits (one automatic retry on 429), occasional
  latency, and model quality varies; answers are grounded in tool results,
  but tool-calling models on free tiers are not perfect.
- **No notifications.** Nothing pushes events to businesses or agents — they
  poll their dashboards. An SSE/WebSocket layer or email/SMS hooks are
  future work.
- **Free-tier cold starts.** On Render/Vercel free tiers the backend spins
  down when idle; the first request after a cold start can take tens of
  seconds.
- **No real-time updates.** Dashboards refresh on navigation/manual reload,
  not via live subscriptions.
- **Dev/prod database split.** Local development runs on MariaDB through
  portable SQLAlchemy models (the container provides MySQL, not Postgres);
  production targets Supabase Postgres via `schema.sql` and the psycopg
  driver. The schema is written once for Postgres and mirrored in the
  models — types are kept deliberately portable (native enums in Postgres,
  the same statuses enforced in Python on MariaDB). Locking (`FOR UPDATE`)
  works on both. Production uses READ COMMITTED-equivalent defaults; the dev
  engine is pinned to READ COMMITTED because MariaDB 11.8's snapshot
  isolation broke capacity re-checks under REPEATABLE READ.

## Testing

`cd backend && pytest -q` runs 136 tests against the real database
(each test rolls back in a transaction):

- status machine (every legal/illegal transition, history atomicity)
- idempotency (replays, racing duplicates)
- assignment engine (scoring, capacity, rejections, `reassign_pending`)
- concurrency (racing creation, capacity races, concurrent rejects —
  separate connections, committed data)
- admin actions + metrics
- AI tools + pending-action lifecycle (stubbed LLM, no network)
- auth isolation (401/403/404 matrix, cross-tenant scoping, no id probing)
