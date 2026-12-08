# MariaDB 11.8 snapshot isolation — error 1020 & locking reads

**Environment:** dev DB is MariaDB 11.8.6 (container default since MariaDB 11.6.2):
`innodb_snapshot_isolation` is ON by default under REPEATABLE READ.

**Symptom:** `(pymysql.err.OperationalError) (1020, "Record has changed since last read ...")`
whole transaction rolled back, or silently wrong capacity counts under concurrency.

**Root cause:** a transaction that plain-SELECTs a row, then UPDATEs / SELECT ... FOR UPDATEs
a row another connection committed after its snapshot, fails with 1020 instead of silently
proceeding (old MariaDB ≤11.4 behavior was the silent lost-update).

**Fix applied (Phase 7):**
1. `app/db.py`: engine created with `isolation_level="READ COMMITTED"` — each statement sees
   latest committed rows; also matches Supabase Postgres default in production.
2. `app/services/assignment.py` `active_order_count()`: `.with_for_update()` on the
   active-order count (plain snapshot read let two racing creations both take the last slot).
3. `app/services/agents.py` `_get_own_order()`: `.with_for_update()` (concurrent double-reject
   protection — second caller cleanly gets 404/LookupError after the first commits).

**Test pattern:** real FOR UPDATE semantics need committed data + separate SessionLocal()
connections; the shared-transaction conftest fixture serializes everything. See
tests/test_concurrency.py `clean_db` fixture (wipe demo data → yield → reseed via app.seed.main()).

Production Supabase Postgres: no 1020 equivalent (error is serialization-failure 40001 under
SERIALIZABLE only); READ COMMITTED default keeps behavior identical.