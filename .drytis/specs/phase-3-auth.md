# Phase 3 — Auth & roles

## Goal
Email+password auth with bcrypt hashes, JWT in an httpOnly cookie. `POST /auth/login`,
`POST /auth/logout`, `GET /auth/me`. `deps.py`: get_current_user (reads cookie, decodes JWT,
loads user), require_role("admin"|"business"|"agent"). Frontend: login page (redirect by
role), `middleware.ts` route protection, three role layouts (empty shells). Temporary
hardcoded seed user for testing (documented; real seed comes in Phase 5).

## Files
`security.py`, `deps.py`, `routers/auth.py`, frontend `login/page.tsx`, `middleware.ts`,
role `layout.tsx` x3, `lib/api.ts` (fetch wrapper, credentials: include), `lib/auth.ts`,
`lib/types.ts`.

## Acceptance criteria (running app)
- [ ] Login with valid email/password sets an httpOnly JWT cookie and returns the user (id, email, name, role)
- [ ] GET /auth/me with the cookie returns the user; without it returns 401
- [ ] Login with a wrong password returns 401 and sets no cookie
- [ ] A business user hitting /admin is redirected to /business (and vice versa) by middleware
- [ ] Logout clears the cookie and /auth/me then returns 401

## Tests
- [ ] test: login→me→logout roundtrip via TestClient
- [ ] test: role guard rejects wrong role with 403

## Edge cases
- JWT expired → 401 (not 500). Cookie flags from env (COOKIE_SECURE/SAMESITE).
- Unknown email → same 401 as wrong password (no user enumeration).
