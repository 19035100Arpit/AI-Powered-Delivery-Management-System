-- ============================================================================
-- Delivery Management System — full database schema (PostgreSQL / Supabase)
-- Run this ONCE in the Supabase SQL editor before starting the backend.
-- It is idempotent-ish: CREATE TYPE / CREATE TABLE use IF NOT EXISTS guards
-- where Postgres supports them; safe to re-run.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Enum-like values are stored as VARCHAR columns.
-- CHECK constraints enforce valid values at the column level.
-- validated strings so the app code stays portable across databases).
-- ----------------------------------------------------------------------------
DO $$ BEGIN
  CREATE TYPE user_role       AS ENUM ('admin', 'business', 'agent');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE order_priority  AS ENUM ('NORMAL', 'HIGH', 'URGENT');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE order_status    AS ENUM (
    'PENDING', 'ASSIGNED', 'ACCEPTED', 'PICKED_UP',
    'DELIVERED', 'CANCELLED', 'DELIVERY_FAILED'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE pending_action_type AS ENUM ('REASSIGN', 'CHANGE_PRIORITY');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE pending_action_status AS ENUM (
    'PENDING', 'CONFIRMED', 'CANCELLED', 'FAILED', 'EXPIRED'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ----------------------------------------------------------------------------
-- users
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
  id            BIGSERIAL PRIMARY KEY,
  email         TEXT        NOT NULL UNIQUE,
  password_hash TEXT        NOT NULL,
  name          TEXT        NOT NULL,
  role          user_role   NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ----------------------------------------------------------------------------
-- agents (one-to-one extension of users where role = 'agent')
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS agents (
  user_id      BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  lat          DOUBLE PRECISION NOT NULL,
  lng          DOUBLE PRECISION NOT NULL,
  is_available BOOLEAN NOT NULL DEFAULT TRUE,
  max_active   INTEGER NOT NULL DEFAULT 3
);

-- ----------------------------------------------------------------------------
-- orders
--   rejected_agent_ids : int[] — agents who rejected this order and must not
--                        be chosen again by the auto-assigner.
--   idempotency_key    : client-generated UUID; UNIQUE per business so a
--                        retried POST /orders never creates a second order.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS orders (
  id               BIGSERIAL PRIMARY KEY,
  business_id      BIGINT NOT NULL REFERENCES users(id),
  agent_id         BIGINT REFERENCES users(id),
  customer_name    TEXT   NOT NULL,
  customer_phone   TEXT   NOT NULL,
  pickup_address   TEXT   NOT NULL,
  pickup_lat       DOUBLE PRECISION NOT NULL,
  pickup_lng       DOUBLE PRECISION NOT NULL,
  delivery_address TEXT   NOT NULL,
  delivery_lat     DOUBLE PRECISION NOT NULL,
  delivery_lng     DOUBLE PRECISION NOT NULL,
  expected_at      TIMESTAMPTZ NOT NULL,
  priority         order_priority NOT NULL DEFAULT 'NORMAL',
  status           order_status   NOT NULL DEFAULT 'PENDING',
  rejected_agent_ids INT[]        NOT NULL DEFAULT '{}',
  idempotency_key  TEXT,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  -- Idempotent order creation (Section 8): same business + same key = same order
  CONSTRAINT uq_orders_business_idempotency UNIQUE (business_id, idempotency_key)
);

-- ----------------------------------------------------------------------------
-- order_status_history — one row per status change, written by
-- change_status() in the same transaction as the order update.
-- from_status is NULL for the initial PENDING row.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS order_status_history (
  id          BIGSERIAL PRIMARY KEY,
  order_id    BIGINT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  from_status order_status,
  to_status   order_status NOT NULL,
  changed_by  BIGINT NOT NULL REFERENCES users(id),
  note        TEXT,
  changed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ----------------------------------------------------------------------------
-- assignment_logs — audit trail of every assignment decision (auto + manual),
-- with the full scoring breakdown so any decision is explainable.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS assignment_logs (
  id         BIGSERIAL PRIMARY KEY,
  order_id   BIGINT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  agent_id   BIGINT REFERENCES users(id),
  score      NUMERIC(10, 4),
  breakdown  JSONB,               -- distance_km, active_orders, priority, weights, score, candidates
  reason     TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ----------------------------------------------------------------------------
-- pending_actions — AI-proposed write operations awaiting admin confirmation.
-- The AI never writes order data directly; it only inserts rows here.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pending_actions (
  id         BIGSERIAL PRIMARY KEY,
  admin_id   BIGINT NOT NULL REFERENCES users(id),
  type       pending_action_type NOT NULL,
  params     JSONB NOT NULL,      -- {"order_id": ..., "agent_id": ...} or {"order_id": ..., "priority": ...}
  status     pending_action_status NOT NULL DEFAULT 'PENDING',
  result     TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at TIMESTAMPTZ NOT NULL DEFAULT (now() + INTERVAL '10 minutes')
);

-- ----------------------------------------------------------------------------
-- Indexes (Section 5)
-- ----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_orders_business        ON orders (business_id);
CREATE INDEX IF NOT EXISTS ix_orders_agent_status    ON orders (agent_id, status);
CREATE INDEX IF NOT EXISTS ix_orders_status          ON orders (status);
CREATE INDEX IF NOT EXISTS ix_history_order          ON order_status_history (order_id);
CREATE INDEX IF NOT EXISTS ix_assignment_logs_order  ON assignment_logs (order_id);

-- Keep updated_at current without app-code changes (Postgres trigger).
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_orders_updated_at ON orders;
CREATE TRIGGER trg_orders_updated_at
  BEFORE UPDATE ON orders
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
