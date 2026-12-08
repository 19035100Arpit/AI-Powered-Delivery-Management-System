# Phase 10 — AI assistant backend

## Goal
`llm/client.py`: OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY), model from LLM_MODEL —
nothing provider-specific. `llm/agent_loop.py`: system prompt (in code, per spec §10) +
history + tool schemas; loop until plain text or LLM_MAX_STEPS (then polite failure);
each tool call try/except with the error string returned as the tool result; args
Pydantic-validated with clear error strings; HTTP 429 → one retry after a short delay →
friendly message. `services/ai_tools.py`: 8 tools per spec §10 (count_orders, get_at_risk_orders,
get_agent_workloads, get_order, explain_assignment, suggest_agent — read-only;
propose_reassign, propose_priority_change — validate first, no pending_action on invalid,
else insert pending_actions PENDING with 10-min expiry and return id + summary).
`routers/ai.py`: POST /ai/chat → {reply, pending_action?}; POST /ai/actions/{id}/confirm
(must belong to this admin, be PENDING, not expired; RE-VALIDATE against current state;
execute via the same admin service functions; record result; set CONFIRMED/FAILED);
POST /ai/actions/{id}/cancel → CANCELLED.

## Files
`llm/client.py`, `llm/agent_loop.py`, `services/ai_tools.py`, `routers/ai.py`,
`tests/test_ai_actions.py`.

## Acceptance criteria (running app)
- [ ] Chat answers the five required question types (counts, at-risk, workloads, order detail, assignment explanation) from live data without inventing numbers
- [ ] propose_reassign with an invalid agent (unavailable / at capacity / nonexistent) returns an error string and creates NO pending action
- [ ] Valid proposal returns a pending_action id; confirm executes the reassignment through the real service (history + logs written)
- [ ] Confirm of an expired / already-cancelled / other-admin action → rejected
- [ ] Re-validation on confirm catches state changes since the proposal (e.g. agent became unavailable → FAILED, nothing changed)
- [ ] The AI path has no direct DB writes — only pending_actions → service functions

## Tests
- [ ] test_ai_actions: invalid propose cases (each validation branch), confirm success, confirm after state change, expired, cancelled, wrong admin
- [ ] agent_loop unit test with a stubbed LLM client (no network): tool dispatch, step limit, error-as-tool-result

## Edge cases
- LLM_BASE_URL/KEY unset → /ai/chat returns a clear "not configured" message (no crash).
- Tool args with wrong types → Pydantic error string back to the model.
