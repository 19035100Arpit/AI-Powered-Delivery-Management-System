# Schema

Production DDL lives in `backend/schema.sql` (Postgres/Supabase). Dev tables come from
SQLAlchemy models (`models.py`) on the provisioned MariaDB — same columns, portable types.

## Tables
- `users(id pk, email unique, password_hash, name, role enum(admin,business,agent), created_at)`
- `agents(user_id pk fk users, lat, lng, is_available bool, max_active int default 3)`
- `orders(id pk, business_id fk users, agent_id nullable fk users, customer_name,
  customer_phone, pickup_address, pickup_lat, pickup_lng, delivery_address, delivery_lat,
  delivery_lng, expected_at timestamptz, priority enum(NORMAL,HIGH,URGENT),
  status enum(PENDING,ASSIGNED,ACCEPTED,PICKED_UP,DELIVERED,CANCELLED,DELIVERY_FAILED),
  rejected_agent_ids int[] default {}, idempotency_key text,
  created_at, updated_at, UNIQUE(business_id, idempotency_key))`
- `order_status_history(id, order_id, from_status nullable, to_status, changed_by user id,
  note, changed_at)`
- `assignment_logs(id, order_id, agent_id, score numeric, breakdown jsonb, reason, created_at)`
- `pending_actions(id, admin_id, type enum(REASSIGN,CHANGE_PRIORITY), params jsonb,
  status enum(PENDING,CONFIRMED,CANCELLED,FAILED,EXPIRED), result text nullable,
  created_at, expires_at)`

## Indexes
orders(business_id), orders(agent_id, status), orders(status),
order_status_history(order_id), assignment_logs(order_id).

## Dev (MariaDB) adaptations
- `rejected_agent_ids`, `breakdown`, `params` → `JSON` columns.
- Enums → String columns validated in Pydantic/services against `constants`.
- Timestamps → `DATETIME` (UTC) / `TIMESTAMP` equivalents; timezone handled in Python.
- `FOR UPDATE OF a` not supported → agents locked by a separate ordered
  `SELECT ... FOR UPDATE`.

"Active order" = status in (ASSIGNED, ACCEPTED, PICKED_UP).
