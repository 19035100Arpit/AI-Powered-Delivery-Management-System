"""Agent loop (Section 10): system prompt + tools + tool-calling loop.

The loop runs until the model answers in plain text or LLM_MAX_STEPS
model turns are used up (then a polite failure). EVERY tool call is
wrapped in try/except — an error becomes the tool RESULT string so the
model can explain it to the admin instead of crashing the request.

The AI never writes business data directly: the write-capable tools
(propose_*) only create pending_actions rows; execution happens through
/ai/actions/{id}/confirm which calls the SAME admin service functions as
the manual endpoints.
"""
import json
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from ..config import settings
from .client import chat_completion, llm_configured
from ..services import ai_tools

# ---------------------------------------------------------------------------
# System prompt (Section 10: in code, tells the model its role and limits).
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are the operations assistant of a delivery management \
system. You help ADMINS with: order counts, at-risk (delayed) orders, agent \
workloads, order details, assignment explanations, and proposing reassignments \
or priority changes.

Rules you must follow:
1. Answer ONLY from tool results. Never invent numbers, ids or names. If a \
tool returns an error, tell the admin what went wrong.
2. You CANNOT execute anything directly. To change an order's agent or \
priority, call propose_reassign / propose_priority_change. The admin must \
confirm the proposal in the UI before anything happens.
3. When you propose an action, clearly state what you proposed and that it \
needs confirmation.
4. Keep answers short and factual. Use plain language.
"""


# ---------------------------------------------------------------------------
# Pydantic arg models — validate tool arguments with clear error strings.
# ---------------------------------------------------------------------------
class CountOrdersArgs(BaseModel):
    status: str | None = None
    priority: str | None = None


class GetAtRiskArgs(BaseModel):
    limit: int = 10


class AgentWorkloadArgs(BaseModel):
    pass  # no arguments


class GetOrderArgs(BaseModel):
    order_id: int


class ExplainAssignmentArgs(BaseModel):
    order_id: int


class SuggestAgentArgs(BaseModel):
    order_id: int


class ProposeReassignArgs(BaseModel):
    order_id: int
    agent_id: int


class ProposePriorityArgs(BaseModel):
    order_id: int
    priority: str


TOOL_SPECS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "count_orders",
            "description": "Count orders, optionally filtered by status and/or priority.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": ["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERED", "CANCELLED", "DELIVERY_FAILED"]},
                    "priority": {"type": "string", "enum": ["NORMAL", "HIGH", "URGENT"]},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_at_risk_orders",
            "description": "List orders that are delayed or likely to miss their ETA (non-terminal only).",
            "parameters": {
                "type": "object",
                "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_agent_workloads",
            "description": "Every agent with active/max_active orders and availability.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Full detail of one order (status, customer, addresses, agent, priority).",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "explain_assignment",
            "description": "Why an order was assigned to its agent: the stored scoring breakdown and reason.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "suggest_agent",
            "description": "Read-only: which agent WOULD be the best pick for an order (no assignment happens).",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_reassign",
            "description": "PROPOSE moving an order to an agent. Creates a pending action the admin must confirm. Validated first; invalid proposals are refused.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "integer"},
                    "agent_id": {"type": "integer"},
                },
                "required": ["order_id", "agent_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_priority_change",
            "description": "PROPOSE changing an order's priority. Creates a pending action the admin must confirm.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "integer"},
                    "priority": {"type": "string", "enum": ["NORMAL", "HIGH", "URGENT"]},
                },
                "required": ["order_id", "priority"],
            },
        },
    },
]

# tool name -> (args model, service callable)
TOOL_REGISTRY = {
    "count_orders": (CountOrdersArgs, ai_tools.count_orders),
    "get_at_risk_orders": (GetAtRiskArgs, ai_tools.get_at_risk_orders),
    "get_agent_workloads": (AgentWorkloadArgs, ai_tools.get_agent_workloads),
    "get_order": (GetOrderArgs, ai_tools.get_order),
    "explain_assignment": (ExplainAssignmentArgs, ai_tools.explain_assignment),
    "suggest_agent": (SuggestAgentArgs, ai_tools.suggest_agent),
    "propose_reassign": (ProposeReassignArgs, ai_tools.propose_reassign),
    "propose_priority_change": (ProposePriorityArgs, ai_tools.propose_priority_change),
}


def _dispatch_tool(db: Session, admin_id: int, name: str, raw_args: str) -> str:
    """Validate args + run one tool. Returns a JSON/string result for the
    model; errors become strings (never exceptions)."""
    entry = TOOL_REGISTRY.get(name)
    if entry is None:
        return f"Error: unknown tool {name}"

    args_model, func = entry
    try:
        args = args_model.model_validate_json(raw_args or "{}")
    except ValidationError as exc:
        return f"Error: invalid arguments — {exc.errors()[0]['msg']}"

    try:
        return func(db, admin_id, **args.model_dump())
    except Exception as exc:  # noqa: BLE001 — error strings, not crashes
        return f"Error: {exc}"


def run_agent_loop(db: Session, admin_id: int, history: list[dict]) -> dict:
    """Full chat turn: model + tools until a plain-text reply.

    history = prior conversation as [{"role","content"}, ...] (the caller
    owns persistence of the transcript; the loop only appends internally).

    Returns {"reply": str, "pending_action_id": int | None}.
    """
    if not llm_configured():
        return {
            "reply": "The AI assistant is not configured. Set LLM_BASE_URL, "
            "LLM_API_KEY and LLM_MODEL to enable it.",
            "pending_action_id": None,
        }

    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
    pending_action_id = None

    for _ in range(settings.llm_max_steps):
        try:
            response = chat_completion(messages, tools=TOOL_SPECS)
        except Exception as exc:  # noqa: BLE001
            return {
                "reply": f"The AI service is unavailable right now ({exc}). "
                "Please try again in a moment.",
                "pending_action_id": None,
            }

        choice = response.choices[0]
        tool_calls = getattr(choice.message, "tool_calls", None)

        if not tool_calls:
            # Plain text answer — the conversation turn is done.
            return {"reply": choice.message.content or "", "pending_action_id": pending_action_id}

        # Append the assistant's tool-call message, then each tool result.
        # Copied to a plain dict so transport-shape stays uniform (and the
        # message stays JSON-serializable for the caller's transcript).
        messages.append({
            "role": "assistant",
            "content": choice.message.content,
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    },
                }
                for call in tool_calls
            ],
        })
        for call in tool_calls:
            result = _dispatch_tool(db, admin_id, call.function.name, call.function.arguments)
            # Track a successful proposal so the router can return it.
            try:
                parsed = json.loads(result)
                if isinstance(parsed, dict) and parsed.get("pending_action_id"):
                    pending_action_id = parsed["pending_action_id"]
            except (json.JSONDecodeError, TypeError):
                pass
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": result,
            })

    # Step budget exhausted without a final answer.
    return {
        "reply": "I couldn't complete that request within my step budget. "
        "Please rephrase or ask a narrower question.",
        "pending_action_id": pending_action_id,
    }
