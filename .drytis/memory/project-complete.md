# DMS project — build complete

All 14 phases Done (tickets #23221–#23234). Final state:
- 136 backend tests green (twice), demo seed intact (50 orders / 14 users / 0 pending_actions).
- README.md complete: architecture, status machine, scoring formula (matches constants.py: W_DISTANCE 1.0 / 3.0 URGENT, W_LOAD 0.5, BOOST 0.2/0.5/1.0), FOR UPDATE concurrency, idempotency, demo creds, local run, Render+Vercel+Supabase deploy, known limitations (incl. dev-MariaDB vs prod-Postgres split rationale).
- Frontend: business/agent/admin dashboards + AI assistant page, all force-dynamic via role layouts; no shadcn (plain Tailwind per user rule).
- If asked to deploy: deploy_to_production needs user-owned domain + admin email (never suggest drytis subdomain); schema.sql must run in Supabase first (docs cover Render path).
- Live verification pattern that worked: curl login via preview /api/auth/login → cookie jar → endpoint checks; re-run `python -m app.seed` after any write-path test to restore pristine demo data.
