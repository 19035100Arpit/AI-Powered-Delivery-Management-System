# Phase 11 — Assistant frontend

## Goal
`admin/assistant/page.tsx` with `ChatPanel` (message history, send box, loading state,
`hooks/useChat.ts` posting to /ai/chat) and `ActionConfirmCard` (shows proposed reassign /
priority change summary from `pending_action`, Confirm and Cancel buttons calling
/ai/actions/{id}/confirm|cancel, reflecting CONFIRMED/FAILED/CANCELLED outcome, with toasts).

## Files
`components/ChatPanel.tsx`, `components/ActionConfirmCard.tsx`, `hooks/useChat.ts`,
`admin/assistant/page.tsx`, types additions.

## Acceptance criteria (running app)
- [ ] Admin chats with the assistant and gets data-grounded replies (counts, workloads, order lookups)
- [ ] When the assistant proposes an action, a confirmation card appears with a clear summary and both buttons
- [ ] Confirm executes the action (order actually reassigned / priority changed) and the card shows the outcome
- [ ] Cancel (or expiry) marks the card cancelled; confirming afterwards fails cleanly
- [ ] Errors (LLM not configured, rate limit) show as friendly messages in the chat, not crashes

## Tests / verification
Manual walkthrough: ask for at-risk orders, ask to reassign an order, confirm it, verify in
the admin orders table (user tests this step).

## Edge cases
- Only one pending card per pending_action; confirmed actions cannot be re-confirmed.
