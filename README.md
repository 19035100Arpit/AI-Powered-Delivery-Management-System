# DeliveryOS

**AI-Powered Delivery Management System** is a role-aware application for
managing delivery orders, agent assignments, operational metrics, and
conversational analytics. The project combines a Next.js web application with
a FastAPI backend and a SQLAlchemy data layer. Production database support
targets Supabase PostgreSQL; the current local development and test setup
uses MariaDB/MySQL.

> **Repository scope:** This README describes the implementation in this
> repository. Render and Vercel are deployment targets configured through
> their dashboards; there are no checked-in deployment manifests.

## 1. Project overview and problem statement

Delivery teams need a shared view of orders, assignment capacity, delivery
progress, and operational exceptions. DeliveryOS provides separate workflows
for administrators, businesses, and delivery agents, while keeping order
state changes and tenant access under backend control.

The AI assistant adds natural-language access to operational records. It uses
the authenticated user's role, existing operational tools, and a guarded
read-only Text-to-SQL path to retrieve current data. It does not execute
arbitrary SQL writes or bypass the application's business-action workflows.

## 2. Key features and capabilities

- Role-specific dashboards and order workflows for admins, businesses, and
  delivery agents.
- Order creation with idempotency keys, filtering, search, pagination, status
  history, and cancellation rules.
- Automatic agent assignment using availability, active workload, distance,
  priority, capacity limits, and assignment audit logs.
- Admin metrics for order totals, status groups, delayed orders, and agent
  workload. KPI cards link to the corresponding filtered order or agent page.
- Agent availability, accept/reject, and delivery status workflows.
- Admin order reassignment and priority updates, with validation in the
  service layer.
- AI chat with contextual follow-ups, natural-language responses, operational
  tools, dynamic read-only SQL analytics, and administrator-confirmed
  proposals for supported actions.
- Responsive interface built from reusable dashboard, order, chat, and status
  components.

Order statuses are `PENDING`, `ASSIGNED`, `ACCEPTED`, `PICKED_UP`,
`DELIVERED`, `CANCELLED`, and `DELIVERY_FAILED`. Valid transitions are
centralized in the backend status service.

## 3. User roles

| Role | Main capabilities |
|---|---|
| **Admin** | View system-wide metrics, orders, agents, and businesses; manage assignments and priorities; use operational AI tools; confirm AI-proposed supported actions. |
| **Business** | Create and track its own orders, review order history, and cancel eligible orders before pickup; query its own records through the assistant. |
| **Delivery Agent** | View assigned orders, accept or reject assignments, update delivery progress, manage availability, and query authorized delivery records. |

Authorization is enforced by backend dependencies and service/query scoping.
Frontend route checks improve navigation but are not the authorization
boundary.

## 4. Technology stack

| Area | Technologies used |
|---|---|
| Frontend | Next.js App Router, React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI, Pydantic |
| Persistence | SQLAlchemy 2.x |
| Production database | Supabase PostgreSQL |
| Local development database | MariaDB/MySQL |
| AI integration | OpenAI-compatible Python client; Groq can be configured through its compatible API endpoint |
| SQL parsing and validation | SQLGlot |
| Deployment targets | Vercel (frontend), Render (backend) |

The AI client is configured by base URL, key, and model; the code does not
hard-code a particular LLM vendor.

## 5. System architecture

The browser uses the Next.js application. Next.js rewrites `/api/*` requests
to the FastAPI service, keeping browser API requests on the frontend origin.
FastAPI authenticates requests, checks roles, and delegates to routers and
services. Services use the configured SQLAlchemy database connection.

The assistant shares the same authenticated backend and database. It can
choose an existing operational tool or the dynamic analytics workflow.
Administrative action proposals follow a separate confirmation path through
the existing validated business services.

## 6. System architecture diagram

```mermaid
flowchart LR
    U["Admin, Business, Delivery Agent"]
    B["Browser"]
    V["Vercel"]
    FE["Next.js App Router<br/>Dashboards, orders, chat"]
    RW["Same-origin /api/* rewrite<br/>BACKEND_URL"]
    R["Render"]
    API["FastAPI API"]
    AUTH["JWT cookie authentication<br/>Role authorization"]
    ROUTES["Routers and business services<br/>Orders, agents, admin, metrics"]
    AI["AI agent orchestration<br/>Conversation context and tool loop"]
    OPS["Operational tools<br/>Read tools and validated admin actions"]
    SCHEMA["SQLAlchemy schema discovery<br/>Relevant tables and relationships"]
    GEN["Groq or configured OpenAI-compatible LLM<br/>SQL and response generation"]
    GUARD["SQLGlot validation<br/>SELECT-only, scoped, parameterized"]
    EXEC["Generic read-only SQL execution<br/>Timeout and row limit"]
    DB["Supabase PostgreSQL"]
    PENDING["Pending admin action"]
    CONFIRM["Admin confirmation endpoint<br/>Revalidate and call business service"]

    U --> B
    B --> V
    V --> FE
    FE --> RW
    RW --> R
    R --> API
    API --> AUTH
    AUTH --> ROUTES
    API --> AI
    AI --> OPS
    OPS --> ROUTES
    ROUTES --> DB
    AI --> SCHEMA
    SCHEMA --> DB
    SCHEMA --> GEN
    GEN --> GUARD
    GUARD --> EXEC
    EXEC --> DB
    DB --> EXEC
    EXEC --> AI
    OPS --> PENDING
    PENDING -->|stored proposal| DB
    PENDING --> CONFIRM
    CONFIRM --> ROUTES
    AI --> API
    API --> FE
    FE --> B
```

The diagram shows application-level role and tenant controls. The included
PostgreSQL schema does not define Supabase Row Level Security policies; see
[Security considerations](#21-security-considerations).

## 7. Application workflow

1. A user signs in through the frontend. The backend verifies the password
   and issues an HTTP-only session cookie.
2. The frontend routes the user to the appropriate role dashboard.
3. The browser sends API calls through the Next.js `/api/*` rewrite.
4. FastAPI verifies the session and role, then calls the relevant service.
5. Services enforce ownership and state-transition rules before reading or
   changing data.
6. The frontend displays the response and provides filters, status history,
   or action controls as appropriate.

Order assignment is performed by backend services. The assignment engine
checks the order state, available agents, capacity, rejected-agent history,
distance, and priority, then records an audit breakdown. A status change and
its history row are written through the centralized status service.

### AI assistant insight workflow

```mermaid
flowchart TD
    USER["Authenticated user"]
    CHAT["Next.js chat UI"]
    REQUEST["POST /api/ai/chat<br/>message and recent conversation history"]
    AUTH["FastAPI verifies session and role"]
    AGENT["Role-aware AI agent loop"]
    CHOICE{"Use dynamic SQL analytics?"}
    OP_TOOL["Role-appropriate existing read tool"]
    DISCOVERY["Discover relevant schema from database"]
    SQLGEN["Configured LLM generates a schema-grounded SELECT"]
    VALIDATE["Validate SQL and apply role-based row scope"]
    EXEC["Read-only SQL executor<br/>timeout where supported and 200-row cap"]
    DB["Configured relational database"]
    RESULTS["Structured tool or query results"]
    ANSWER["LLM generates a concise natural-language response"]
    RENDER["Frontend renders the answer"]

    USER --> CHAT
    CHAT --> REQUEST
    REQUEST --> AUTH
    AUTH --> AGENT
    AGENT --> CHOICE
    CHOICE -->|No| OP_TOOL
    OP_TOOL --> RESULTS
    CHOICE -->|Yes| DISCOVERY
    DISCOVERY --> DB
    DB -->|Schema metadata| DISCOVERY
    DISCOVERY --> SQLGEN
    SQLGEN --> VALIDATE
    VALIDATE --> EXEC
    EXEC --> DB
    DB -->|Rows| EXEC
    EXEC --> RESULTS
    RESULTS --> ANSWER
    ANSWER --> RENDER
    RENDER --> USER
```

## 8. AI agent architecture and capabilities

The AI assistant is implemented in `backend/app/llm/agent_loop.py` and uses
the configured OpenAI-compatible client from
`backend/app/llm/client.py`. The loop preserves the provided conversation
history, offers role-appropriate tools, and returns a natural-language
response grounded in tool results. The number of model/tool turns is bounded
by `LLM_MAX_STEPS`.

Administrator tools include order counts and lists, at-risk orders, agent
workloads, order details, assignment explanations, agent suggestions, and
proposal tools for reassignment and priority changes. Business and delivery
agent roles receive the analytics tools but not administrator business-action
tools.

The AI may create a pending action for supported administrator operations.
The action does not change an order by itself: an administrator must confirm
it, and the backend revalidates the action through the existing service
before applying it. Direct admin UI/API operations continue to use their
dedicated validated endpoints.

## 9. Dynamic Text-to-SQL workflow

For analytics not covered by a single-purpose tool, the assistant:

1. Inspects the configured database schema through SQLAlchemy, including
   columns, types, keys, constraints, and available enum values. Schema
   metadata is cached for five minutes and can be refreshed in-process.
2. Selects relevant tables and includes related tables when needed. A
   schema-selection model call is used when the fallback candidates are
   ambiguous.
3. Uses the LLM to generate SQL from the discovered schema and question.
4. Parses and validates SQL with SQLGlot before execution.
5. Applies authenticated tenant filters for business and agent roles,
   parameterizes values, sets supported database statement timeouts, and
   caps results at 200 rows.
6. Returns structured rows to the agent, which summarizes them in natural
   language. SQL attempts are bounded; the assistant does not retry
   indefinitely.

The analytics executor accepts a single read-only `SELECT` query. It rejects
write/DDL statements, multiple statements, unauthorized tables or columns,
disallowed functions, and unsafe access patterns. The user-facing response
does not need to expose generated SQL. `password_hash`, `email`, and
`customer_phone` are excluded from analytics schema context and selectable
columns.

## 10. Database architecture

The production schema is defined in [`backend/schema.sql`](backend/schema.sql).
It contains six core tables:

| Table | Purpose |
|---|---|
| `users` | Admin, business, and agent identities and password hashes. |
| `agents` | Agent availability, simulated coordinates, and active-order capacity. |
| `orders` | Business-owned deliveries, optional assigned agent, status, priority, addresses, ETA, and idempotency key. |
| `order_status_history` | Auditable order status transitions. |
| `assignment_logs` | Assignment outcomes and scoring breakdowns. |
| `pending_actions` | Administrator action proposals awaiting confirmation. |

The schema defines role, status, priority, and action enums; foreign keys;
indexes for common order/history lookups; and an `updated_at` trigger. The
SQLAlchemy models use portable types for local MariaDB/MySQL development
(for example, JSON for PostgreSQL array/JSON fields).

```mermaid
erDiagram
    USERS ||--o| AGENTS : "agent profile"
    USERS ||--o{ ORDERS : "business owns"
    USERS o|--o{ ORDERS : "agent assigned"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : "has history"
    USERS ||--o{ ORDER_STATUS_HISTORY : "changes status"
    ORDERS ||--o{ ASSIGNMENT_LOGS : "has assignment records"
    USERS o|--o{ ASSIGNMENT_LOGS : "assigned agent"
    USERS ||--o{ PENDING_ACTIONS : "admin proposes"
```

The local development default is MariaDB/MySQL. Production uses PostgreSQL;
apply the SQL schema to the target Supabase database before starting the
backend. Do not treat the demo seeder as a schema migration.

## 11. Authentication and authorization

- Passwords are hashed with bcrypt.
- The backend signs a JWT containing the user ID and role and stores it in
  the `dms_session` HTTP-only cookie.
- Backend dependencies verify the token and enforce allowed roles on each
  protected route.
- Business order queries are filtered by the authenticated business ID;
  delivery-agent order access is filtered by the authenticated agent ID.
- Admin endpoints are restricted to administrators.
- The frontend middleware decodes the cookie only to guide routing; the
  backend remains responsible for signature verification and data access.
- The dynamic analytics tool applies backend-enforced row scoping and ignores
  model-supplied actor identity.

## 12. API overview

The FastAPI application exposes the following route groups. The backend
itself does not add an `/api` prefix; the Next.js rewrite maps browser
`/api/...` requests to these paths.

| Route | Representative operations |
|---|---|
| `/health` | Liveness check. |
| `/auth` | `POST /login`, `POST /logout`, `GET /me`. |
| `/orders` | Business order creation, search/filter/pagination, detail, and eligible cancellation. Creation requires an `Idempotency-Key` header. |
| `/agent` | Assigned orders, accept/reject, delivery status, profile, and availability. |
| `/admin` | Metrics, filtered orders, order detail, agents, businesses, reassignment, and priority changes. |
| `/ai` | `POST /chat`, plus administrator action confirm/cancel endpoints. |

FastAPI's generated OpenAPI documentation is available at `/docs` when the
backend is running.

## 13. Project directory structure

```text
.
├── backend/
│   ├── app/
│   │   ├── llm/                 # LLM client and agent orchestration
│   │   ├── routers/             # FastAPI route handlers
│   │   ├── services/            # Orders, assignment, metrics, AI tools, SQL analytics
│   │   ├── config.py            # Environment-backed settings
│   │   ├── db.py                # SQLAlchemy engine and sessions
│   │   ├── models.py            # ORM models
│   │   ├── schemas.py           # Pydantic request/response models
│   │   ├── security.py          # Password hashing and JWT helpers
│   │   └── seed.py              # Destructive demo-data seeder
│   ├── schema.sql               # Supabase PostgreSQL schema
│   ├── tests/                   # Backend tests
│   └── requirements.txt
└── frontend/
    ├── src/app/                 # Next.js routes and role dashboards
    ├── src/components/          # Shared UI components
    ├── src/hooks/               # Client-side state hooks
    ├── src/lib/                 # API, auth, formatting, and types
    ├── .env.example             # Frontend environment example
    ├── next.config.ts           # Backend rewrite
    └── package.json
```

## 14. Local installation and setup

### Prerequisites

- Python 3.11 or newer.
- Node.js and npm compatible with the versions in `frontend/package.json`.
- A local MariaDB/MySQL database for development and backend tests, or a
  PostgreSQL database configured through `DATABASE_URL`.
- An OpenAI-compatible LLM endpoint and credentials to use the AI assistant.

Clone the repository and check out the project branch:

```bash
git clone --branch feature/delivery_manegement_system https://github.com/19035100Arpit/AI-Powered-Delivery-Management-System.git
cd AI-Powered-Delivery-Management-System
```

Create a database for local development and configure the backend using the
environment variables in the next section. Before starting FastAPI, initialize
the local MariaDB schema as described in
[Database configuration](#18-database-configuration). Then run the backend
and frontend as described below.

After the local schema is initialized, an optional demo seed is available
with `python -m app.seed`. **It wipes and recreates application data in the
configured database. Use it only with an empty, disposable development
database; never run it against production or data you need to keep.** The
seed script prints its demo credentials at runtime; do not copy those
credentials into public documentation or use them in production.

## 15. Environment variable configuration

Backend settings are read by Pydantic from process environment variables and
from `backend/.env` when the backend starts with `backend/` as its working
directory. There is currently no committed backend `.env.example`; create
the local file yourself or configure variables in the hosting provider.
Never commit `.env` files.

Use placeholders like these in a local `backend/.env`:

```dotenv
DATABASE_URL=mysql+pymysql://<db-user>:<db-password>@127.0.0.1:3306/<db-name>
JWT_SECRET=<long-random-secret>
JWT_EXPIRE_MINUTES=480
FRONTEND_ORIGIN=http://localhost:3000
COOKIE_SECURE=false
COOKIE_SAMESITE=lax
LLM_BASE_URL=<openai-compatible-provider-base-url>
LLM_API_KEY=<provider-api-key>
LLM_MODEL=<tool-calling-model>
LLM_MAX_STEPS=5
```

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy connection string. Use the `pymysql` driver for MariaDB/MySQL or the installed `psycopg2` driver for PostgreSQL. |
| `JWT_SECRET` | Secret used to sign sessions. Replace the development default with a strong random value. |
| `JWT_EXPIRE_MINUTES` | Session lifetime in minutes. |
| `FRONTEND_ORIGIN` | Allowed frontend origin for credentialed CORS requests. |
| `COOKIE_SECURE` | Set `false` for local HTTP; set `true` behind HTTPS in production. |
| `COOKIE_SAMESITE` | Cookie policy; `lax` is appropriate when using the same-origin rewrite. |
| `LLM_BASE_URL` | Base URL for the OpenAI-compatible LLM endpoint. |
| `LLM_API_KEY` | Backend-only provider credential. |
| `LLM_MODEL` | Model name; use a model that supports tool calling. |
| `LLM_MAX_STEPS` | Maximum model/tool loop steps per chat request. |

The AI assistant requires a configured LLM endpoint, key, and model. Keep
database credentials and LLM credentials on the backend; do not expose them
through `NEXT_PUBLIC_*` variables or frontend code.

The frontend reads `BACKEND_URL` for the `/api/*` rewrite. A local example is
provided in [`frontend/.env.example`](frontend/.env.example). Copy it to
`frontend/.env.local` for local development and set it to the backend origin.

## 16. Backend execution

From `backend/`, create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On macOS/Linux, activate with `source .venv/bin/activate` instead.
Configure `backend/.env` and make sure the database exists. For local
MariaDB/MySQL, initialize the tables as described in
[Database configuration](#18-database-configuration); for Supabase, apply
`backend/schema.sql` first. Then start FastAPI:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The health endpoint is `http://localhost:8000/health`; interactive API docs
are at `http://localhost:8000/docs`.

## 17. Frontend execution

From `frontend/`, install the lockfile dependencies and start Next.js:

```bash
npm ci
npm run dev
```

Open `http://localhost:3000`. Set `BACKEND_URL=http://localhost:8000` in
`frontend/.env.local`; the browser then uses the same-origin `/api/*` rewrite.

## 18. Database configuration

### Local MariaDB/MySQL

Install/start MariaDB or MySQL, create a dedicated local database, and set
`DATABASE_URL` to a `mysql+pymysql://...` SQLAlchemy URL. From `backend/`,
create the tables from the ORM models once:

```bash
python -c "from app.db import engine; from app.models import Base; Base.metadata.create_all(engine)"
```

This creates missing tables; it is not a schema migration mechanism. The
PostgreSQL-only `backend/schema.sql` is for Supabase, not MariaDB. After
initializing the local schema, you may run the demo seeder against a
disposable database. `python -m app.seed` deletes and rebuilds application
data each time it runs.

### Supabase PostgreSQL

1. Create a Supabase project and run [`backend/schema.sql`](backend/schema.sql)
   in its SQL editor.
2. Configure `DATABASE_URL` on the backend with the project's PostgreSQL
   connection information. The installed PostgreSQL driver is `psycopg2`;
   an explicit SQLAlchemy URL therefore uses the `postgresql+psycopg2://`
   scheme. Use a Supabase connection mode compatible with this long-running
   SQLAlchemy application; test connection and locking behavior for the
   selected pooler.
3. URL-encode special characters in connection credentials.

No Supabase credentials belong in the frontend. Do not run the demo seeder
against a production database.

## 19. Deployment architecture and instructions

The intended topology is a Next.js frontend on Vercel, FastAPI backend on
Render, and PostgreSQL on Supabase. Configure these services through their
provider dashboards; no Render or Vercel deployment manifest is checked in.

### Render backend

- Root directory: `backend`
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`
- Set the backend environment variables from
  [Environment variable configuration](#15-environment-variable-configuration).
- Set `FRONTEND_ORIGIN` to the deployed frontend origin and set
  `COOKIE_SECURE=true` for HTTPS.

### Vercel frontend

- Root directory: `frontend`
- Use the standard Next.js build and deployment settings.
- Set `BACKEND_URL` to the Render service origin without an `/api` suffix.
- Do not add the database URL or LLM key to Vercel.

Apply the Supabase schema before deploying the backend. After deployment,
check `/health`, sign in with a non-production test account, and verify
role-specific routes and assistant behavior. Do not use the demo seeder on a
database containing real records.

## 20. Testing

Backend tests are under `backend/tests/` and cover authentication and tenant
isolation, order APIs, status transitions, idempotency, assignment and
concurrency, admin metrics/actions, AI actions, and dynamic SQL validation.
The test fixtures are written for a MariaDB database because they exercise
row-locking behavior; configure a dedicated disposable test database before
running them.

```bash
cd backend
pytest -q
```

Do not point the test suite at production. Frontend checks:

```bash
cd frontend
npm run lint
npm run build
```

## 21. Security considerations

- Treat all backend environment values as secrets where applicable; keep
  them out of source control, logs, LLM prompts, and frontend bundles.
- The backend validates JWT sessions and roles. Frontend middleware is only
  a navigation aid and is not a substitute for backend checks.
- Business and agent ownership filters are applied by the backend. The
  included Supabase schema does **not** create RLS policies; do not assume
  Supabase RLS protects queries made by the backend database connection.
- Dynamic analytics uses parsed read-only SQL, table/column/function
  restrictions, parameter binding, role-scoped row filters, a statement
  timeout on supported databases, and a 200-row result cap.
- SQL writes remain on explicit business-action routes. AI proposals require
  administrator confirmation and are revalidated before execution.
- Treat database content as untrusted input to the LLM. Do not grant the
  LLM or frontend direct access to database credentials.
- Use a strong `JWT_SECRET`, HTTPS, secure cookies in production, and a
  restricted database account appropriate to the deployment.

## 22. Known limitations and future enhancements

Current implementation limitations include simulated/static agent
coordinates rather than live GPS, straight-line distance estimates rather
than road routing, no push notification or live subscription layer, and
dependence on the configured LLM provider's latency and availability.

Potential future work includes live location and route-time integration,
real-time order updates and notifications, operational monitoring and
production query-plan analysis, expanded deployment automation, and
additional role-aware analytics and accessibility improvements.

## 23. License

DeliveryOS is distributed under the MIT License. See the complete
[LICENSE](LICENSE) file.

## 24. Author

**Arpit Tripathi AI/ML Engineer at indigo**

## 25. Repository

[19035100Arpit/AI-Powered-Delivery-Management-System](https://github.com/19035100Arpit/AI-Powered-Delivery-Management-System)
