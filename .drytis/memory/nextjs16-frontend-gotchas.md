# Next.js 16 frontend gotchas (this project)

1. **Server-side fetch needs ABSOLUTE URLs.** `api()` (credentials:"include", relative `/api`) works in browser
   components only. In server components (layouts, `getSessionUser`) a relative fetch fails silently →
   `getSessionUser` returned null → every role layout redirected to /login even for valid sessions.
   Fix: `getSessionUser` reads the `dms_session` cookie via `next/headers` `cookies()` (await — Next 15+ async)
   and calls `${BACKEND_URL}/auth/me` directly with `cache: "no-store"`.

2. **Statically prerendered role pages cache the /login redirect.** Next prerenders client-component pages (○)
   and serves a cached 307 (from the first no-cookie request) to everyone. `export const dynamic = "force-dynamic"`
   inside a "use client" page is IGNORED by Next 16 — it must go in the **layout** (server component) of the segment.
   Layouts with force-dynamic flip routes to ƒ (dynamic) and middleware/layout run on every request.
   Also: "use client" must be the FIRST statement — force-dynamic goes after it, and route-segment config
   placed before it breaks the Turbopack build ("The use client directive must be placed before other expressions").

3. **Role isolation is enforced twice**: middleware.ts (edge, decodes JWT payload w/o signature check — UX routing)
   and each layout (server, full getSessionUser + role check). Test both paths.

4. **Deliberate deviation from spec**: no shadcn/ui — plain Tailwind + tiny hand-rolled components (toast, badges,
   drawer) per user's "simple, explainable, no unnecessary libraries" rule. Component files under src/components/.