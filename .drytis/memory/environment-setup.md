# Container environment (project: delivery-management-system-4237)

- **No PostgreSQL** — `psql/postgres/pg_ctl/initdb` all missing; no `/usr/lib/postgresql`. Only MariaDB available.
- **MariaDB 11.8.6** provisioned and RUNNING (via procmgr). Env vars: `DB_NAME=u536p4237_delivery_management_system`, `DB_USER=u536p4237_user`, `DB_PASSWORD` in env (do not store here).
- **Python 3.13.5 / pip 25.1.1** — pip index reachable: psycopg 3.3.9, bcrypt 5.1.0, pydantic-settings 2.16.4 all installable.
- **Node v24.22.1 / npm 11.19.1**.
- Other running services: caddy, code-server, drytis-service, php-fpm-8.4, playwright-mcp.
- **/workspace is an empty git repo** — branch `main`, single commit "Initial commit" (33e42c3), zero tracked files, clean tree. Remote: git.drytis.dev arpit-tripathi-536/delivery-management-system-4237.
- Implication: any project here must target MariaDB/MySQL (not Postgres) unless postgres is installed via apt.
