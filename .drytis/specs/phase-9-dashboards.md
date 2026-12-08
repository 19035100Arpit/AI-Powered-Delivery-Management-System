# Phase 9 — Frontend dashboards

## Goal
Business, agent and admin pages per spec §11, assistant page excluded (Phase 11).
Shared: `lib/api.ts` wrapper, `types.ts`, shadcn/ui components, loading/error states,
toasts. Business: `page.tsx` (orders table: search, status/priority filters, pagination,
StatusBadge, detail drawer with StatusTimeline, cancel button only when allowed) and
`new/page.tsx` (full form with validation, UUID per mount sent as Idempotency-Key, submit
disabled while submitting). Agent: `page.tsx` (availability toggle, order cards with
accept/reject, status buttons showing only valid next steps). Admin: `page.tsx`
(MetricCard row + AgentWorkloadTable with active/3 progress), `orders/page.tsx` (filters +
ReassignDialog), `agents/page.tsx`, `businesses` list on admin agents page or separate.

## Files
Per spec §3: pages + OrderTable, OrderForm, StatusBadge, StatusTimeline, MetricCard,
AgentWorkloadTable, ReassignDialog + shadcn ui components.

## Acceptance criteria (running app)
- [ ] Business creates an order via the form; it appears in the table as ASSIGNED after auto-assignment; duplicate submit (same key) creates no second order
- [ ] Search/filters/pagination work against real seeded data; drawer shows the status timeline; cancel visible only for cancellable orders and works
- [ ] Agent sees own orders with accept/reject and only valid next-step buttons; availability toggle reflects and reassigns affected orders
- [ ] Admin dashboard shows the 8 metrics and workload progress bars matching the backend numbers
- [ ] Reassign dialog offers eligible agents and completes a reassignment; role pages are mutually inaccessible

## Tests / verification
Manual walkthrough of the three journeys with seeded accounts (user tests this step).

## Edge cases
- Form validation errors inline; API errors surface as toasts; empty states for zero orders.
