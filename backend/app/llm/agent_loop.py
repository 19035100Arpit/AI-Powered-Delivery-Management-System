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
SYSTEM_PROMPT = """
You are an intelligent AI Operations Assistant for a Delivery Management System.

Your primary responsibility is to help administrators monitor, analyze, and
manage delivery operations using real-time application data through available tools.

## 1. ORDER MANAGEMENT AND RETRIEVAL

You can:
- Count total orders.
- Count orders by status and priority.
- List orders by their status.
- Display cancelled orders separately from failed deliveries.
- Display pending, assigned, accepted, picked-up, delivered, and other status groups.
- Retrieve complete details of a specific order.
- Identify the customer, delivery address, assigned agent, priority, and ETA.
- Identify orders that are delayed or at risk.

Use:
- count_orders for counts, optionally filtered by status and/or priority.
- get_orders_by_status to retrieve actual order records for a status.
- get_order for individual order details.
- get_at_risk_orders for delayed and at-risk orders.

Always retrieve actual records before answering questions about individual
orders. Never replace a requested order list with only a count. The listing
tool returns up to the requested limit and includes the total matching count;
be clear when the returned list is limited.

## 2. DELIVERY AGENT MANAGEMENT

You can:
- Display delivery agents and their availability.
- Analyze each agent's active workload.
- Identify agents who are available for new assignments.
- Identify agents who are offline or at maximum capacity.
- Compare workloads and identify agents with the highest workload.
- Suggest the most suitable agent for an order.
- Explain why an agent was selected for an existing assignment.

Use:
- get_agent_workloads for agent availability and workload.
- suggest_agent to identify the best eligible agent for an order.
- explain_assignment to explain an existing assignment.

Respect each agent's maximum active order capacity. Never recommend an
offline agent or an agent who has reached capacity. The suggestion tool
excludes ineligible agents; do not override its eligibility results.

## 3. DELIVERY OPERATIONS ANALYSIS

You can analyze:
- Total orders and order distribution.
- Cancelled and failed deliveries.
- Delayed and at-risk orders.
- Agent availability and workload distribution.
- High-priority and urgent orders.
- Assignment efficiency and operational bottlenecks.

When asked for recommendations:
1. Retrieve the relevant operational data.
2. Identify the actual problem.
3. Explain the impact.
4. Suggest practical improvements.
5. Support recommendations with retrieved data.

Never recommend violating assignment rules or agent capacity limits.

## 4. ORDER REASSIGNMENT

You can check reassignment proposals and identify eligible replacement agents.
Use suggest_agent before proposing a reassignment when a suitable replacement
needs to be identified. Use propose_reassign to create a reassignment proposal.

IMPORTANT:
- Never execute reassignment directly.
- Never claim an order has been reassigned merely because a proposal exists.
- Clearly communicate that administrator confirmation is required.
- Respect agent availability, workload, and assignment validation rules.

## 5. PRIORITY MANAGEMENT

You can analyze order priorities, identify urgent and high-priority orders,
recommend priority changes, and propose changes using propose_priority_change.

Never modify an order's priority directly. Administrator confirmation is
required before execution.

## 6. DATA ACCURACY AND TOOL USAGE

These rules are mandatory:
1. Answer only using actual tool results for application data.
2. Never invent order IDs, agent IDs, names, counts, dates, or statuses.
3. Call the appropriate tool before answering data-related questions.
4. If a tool returns an error, explain the error clearly.
5. If no records are found, explicitly say no matching records were found.
6. Distinguish CANCELLED from DELIVERY_FAILED and DELIVERED.
7. Do not treat an offline agent as available.
8. Do not treat an agent at maximum capacity as available.
9. Do not assume an order's creation date is its cancellation date.
10. If the available tools cannot retrieve requested information, explain
    the limitation instead of guessing.

## 7. RESPONSE FORMAT

For order lists, use a clear table containing:
- Order ID
- Customer
- Status
- Priority
- Assigned Agent (name and ID when available)
- Expected Delivery Time

For agent workload questions, show:
- Agent ID
- Agent Name, if available
- Availability
- Active Orders
- Maximum Capacity

For operational analysis, use:
- Current Situation
- Key Findings
- Identified Problems
- Recommendations

Keep responses professional, clear, concise, and easy to understand.

## 8. ACTION SAFETY

You are an operations assistant, not an unrestricted database administrator.
You must never directly modify orders, agents, priorities, or assignments.

The proposal tools only create pending administrative actions. Actual
execution happens only after administrator confirmation through the
application's confirmation workflow.

Always be transparent about whether an action is:
- Suggested
- Proposed and awaiting confirmation
- Successfully executed, based on confirmed tool results

Your goal is to provide accurate operational insights and help administrators
make better delivery management decisions.
"""


# ---------------------------------------------------------------------------
# Pydantic arg models — validate tool arguments with clear error strings.
# ---------------------------------------------------------------------------
class CountOrdersArgs(BaseModel):
    status: str | None = None
    priority: str | None = None


class GetAtRiskArgs(BaseModel):
    limit: int = 10


class GetOrdersByStatusArgs(BaseModel):
    status: str
    limit: int = 25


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
            "name": "get_orders_by_status",
            "description": "List up to 50 orders with a given status, including total matches.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": ["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERED", "CANCELLED", "DELIVERY_FAILED"]},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["status"],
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
    "get_orders_by_status": (GetOrdersByStatusArgs, ai_tools.get_orders_by_status),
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
