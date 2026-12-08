# Architecture

## Monorepo
- `frontend/` Next.js (App Router, TS, Tailwind, shadcn/ui). `next.config.ts` rewrites
  `/api/:path*` → `${BACKEND_URL}/:path*` so the browser is same-origin with the API
  (no cross-site cookie issues). `middleware.ts` guards role routes.
- `backend/` FastAPI. Layers: `routers/` (thin) → `services/` (all business logic) →
  `models.py` (SQLAlchemy) → DB. `llm/` holds provider-agnostic LLM client + tool loop.

## Request flow
Browser → Next.js rewrite → FastAPI router (auth cookie via `deps.get_current_user`,
`require_role(...)`) → service function → single DB transaction → response.

## Status machine
`constants.ALLOWED_TRANSITIONS` (exact map from spec §6). `services/status.change_status()`
validates transition, writes `order_status_history` in the same transaction, clears
`agent_id` when returning to PENDING. Role-specific rules enforced in services.

## Assignment
`services/assignment.assign_order()` in one transaction: lock order `FOR UPDATE`;
lock candidate agents in `user_id` order `FOR UPDATE`; filter (available, under
`max_active`, not in `rejected_agent_ids`); score with
`score = W_DISTANCE*d + W_LOAD*active − PRIORITY_BOOST[p]*(1/(1+d))`
(URGENT raises the distance weight); pick lowest; `change_status(PENDING→ASSIGNED)`;
insert `assignment_logs` with full breakdown + human reason. No candidate → stays PENDING.
`reassign_pending()` loops PENDING orders (URGENT>HIGH>NORMAL, then created_at).
Triggers: order created, agent reject, agent goes unavailable (their ASSIGNED/ACCEPTED
orders → PENDING), agent becomes available, order DELIVERED/DELIVERY_FAILED.

## Idempotency
`Idempotency-Key` header + `UNIQUE(business_id, idempotency_key)`; on integrity error the
existing order is returned with 200.

## AI assistant
`POST /ai/chat` → `llm/agent_loop` (system prompt + history + tool schemas; max
`LLM_MAX_STEPS`; 429 → one retry; tool args Pydantic-validated; tool errors returned to
model as tool results). Read tools query live data; write tools (`propose_*`) only create
`pending_actions` (10 min expiry). Confirm endpoint: ownership + PENDING + not expired +
full re-validation, then executes via the same admin service functions; result recorded.
