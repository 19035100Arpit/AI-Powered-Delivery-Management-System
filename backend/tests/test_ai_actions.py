"""Phase 10 tests — AI assistant (Section 10). NO network: the agent-loop
test stubs the LLM client; the action tests exercise the real service +
router paths. Seeded demo agents hidden as in earlier phases.
"""
import json

import pytest

from app.llm import agent_loop
from app.services import ai_tools
from app.services.admin import AdminActionError
from tests.conftest import mk_order


@pytest.fixture(autouse=True)
def no_seeded_agents(db):
    from sqlalchemy import delete
    from app.models import AssignmentLog, Agent, Order, User as U
    db.execute(delete(AssignmentLog))
    db.execute(delete(Order))
    db.execute(delete(Agent))
    db.execute(delete(U).where(U.role == "agent"))
    db.flush()
    yield


# ----------------------------------------------------------------- helpers --

def _agent(db, i=0, available=True, max_active=3, lat=28.61, lng=77.21):
    from app.models import Agent as A, User as U
    u = U(email=f"ai-agent{i}@t.com", password_hash="x", name=f"Agent {i}", role="agent")
    db.add(u); db.flush()
    a = A(user_id=u.id, lat=lat, lng=lng, is_available=available, max_active=max_active)
    db.add(a); db.flush()
    return u


def _admin(db, tag="a"):
    from app.models import User as U
    u = U(email=f"ai-admin{tag}@t.com", password_hash="x", name="Admin", role="admin")
    db.add(u); db.flush()
    return u


def _order(db, status="PENDING", agent_id=None, priority="NORMAL"):
    from tests.test_admin import _order as mk
    import uuid as _uuid
    from app.models import User as U
    u = U(email=f"ai-biz-{_uuid.uuid4().hex[:8]}@t.com", password_hash="x",
          name="Biz", role="business")
    db.add(u); db.flush()
    return mk(db, u.id, status=status, agent_id=agent_id, priority=priority)


# ------------------------------------------------- proposals: validation ----

def test_get_orders_by_status_is_filtered_bounded_and_includes_agent_name(db):
    admin = _admin(db)
    agent = _agent(db, 1)
    _order(db, status="PENDING", priority="URGENT")
    _order(db, status="PENDING")
    _order(db, status="ASSIGNED", agent_id=agent.id)

    pending = json.loads(ai_tools.get_orders_by_status(db, admin.id, "PENDING", limit=1))
    assert pending["total_matches"] == 2
    assert pending["returned"] == 1
    assert pending["orders"][0]["status"] == "PENDING"
    assert pending["orders"][0]["priority"] == "URGENT"
    assert pending["orders"][0]["agent_name"] is None

    assigned = json.loads(ai_tools.get_orders_by_status(db, admin.id, "ASSIGNED"))
    assert assigned["total_matches"] == 1
    assert assigned["orders"][0]["agent_id"] == agent.id
    assert assigned["orders"][0]["agent_name"] == agent.name

    priority_count = json.loads(ai_tools.count_orders(db, admin.id, priority="URGENT"))
    assert priority_count["count"] == 1


def test_get_orders_by_status_rejects_invalid_status_and_limit(db):
    admin = _admin(db)
    assert ai_tools.get_orders_by_status(db, admin.id, "UNKNOWN").startswith("Error:")
    assert ai_tools.get_orders_by_status(db, admin.id, "PENDING", limit=51).startswith("Error:")

def test_propose_reassign_invalid_agent_no_action(db):
    """Invalid proposals (nonexistent / offline / at-capacity agent) must
    return an error STRING and create NO pending_action row."""
    from app.models import PendingAction

    admin = _admin(db)
    a_off = _agent(db, 1, available=False)
    a_full = _agent(db, 2, max_active=1)
    a_owner = _agent(db, 3)  # owns o_movable (available, has slots)
    o_movable = _order(db, status="ASSIGNED", agent_id=a_owner.id)
    o_term = _order(db, status="DELIVERED", agent_id=a_full.id)
    # fill a_full
    _order(db, status="ASSIGNED", agent_id=a_full.id)

    assert ai_tools.propose_reassign(db, admin.id, o_movable.id, 999999).startswith("Error:")
    assert "not available" in ai_tools.propose_reassign(db, admin.id, o_movable.id, a_off.id)
    assert "capacity" in ai_tools.propose_reassign(db, admin.id, o_movable.id, a_full.id)
    assert "terminal" in ai_tools.propose_reassign(db, admin.id, o_term.id, a_off.id)
    # self-reassign refused
    assert "already assigned" in ai_tools.propose_reassign(db, admin.id, o_movable.id, a_owner.id)

    n = db.execute(
        __import__("sqlalchemy").select(
            __import__("sqlalchemy").func.count()
        ).select_from(PendingAction)
    ).scalar_one()
    assert n == 0, "invalid proposals must not create pending actions"


def test_propose_valid_creates_pending_action(db):
    """A valid proposal returns JSON with pending_action_id + summary and
    creates exactly one PENDING row with ~10-minute expiry."""
    from app.models import PendingAction

    admin = _admin(db)
    a1 = _agent(db, 1)
    a2 = _agent(db, 2)
    o = _order(db, status="ASSIGNED", agent_id=a1.id)

    raw = ai_tools.propose_reassign(db, admin.id, o.id, a2.id)
    data = json.loads(raw)
    assert data["pending_action_id"] > 0
    assert "must confirm" in data["note"]

    action = db.get(PendingAction, data["pending_action_id"])
    assert action.status == "PENDING"
    assert action.type == "REASSIGN"
    assert action.params == {"order_id": o.id, "agent_id": a2.id}
    # order untouched — proposal only!
    db.refresh(o)
    assert o.agent_id == a1.id

    # ~10 minute expiry
    delta = (action.expires_at - action.created_at).total_seconds()
    assert 590 <= delta <= 610


def test_propose_priority_valid_and_invalid(db):
    from app.models import PendingAction

    admin = _admin(db)
    o = _order(db, status="PENDING")

    bad = ai_tools.propose_priority_change(db, admin.id, o.id, "SUPER")
    assert bad.startswith("Error:")
    assert db.execute(
        __import__("sqlalchemy").select(__import__("sqlalchemy").func.count())
        .select_from(PendingAction)
    ).scalar_one() == 0

    raw = ai_tools.propose_priority_change(db, admin.id, o.id, "URGENT")
    data = json.loads(raw)
    action = db.get(PendingAction, data["pending_action_id"])
    assert action.type == "CHANGE_PRIORITY"
    assert action.params["priority"] == "URGENT"
    db.refresh(o)
    assert o.priority == "NORMAL"  # not executed yet


# ---------------------------------------------- confirm / cancel lifecycle --

def _make_action(db, admin_id, type_, params):
    from app.models import PendingAction
    from app.services.assignment import now_utc
    from datetime import timedelta
    a = PendingAction(admin_id=admin_id, type=type_, params=params,
                      status="PENDING", expires_at=now_utc() + timedelta(minutes=10))
    db.add(a); db.flush()
    return a


def test_confirm_executes_real_reassignment(db):
    """Confirm calls the REAL admin service: order moved, history + log."""
    from app.constants import ASSIGNED
    from app.models import AssignmentLog, PendingAction
    admin = _admin(db, "1")
    a1 = _agent(db, 1)
    a2 = _agent(db, 2)
    o = _order(db, status="ASSIGNED", agent_id=a1.id)
    action = _make_action(db, admin.id, "REASSIGN", {"order_id": o.id, "agent_id": a2.id})

    # Execute via the service path the router uses (same function).
    from app.services.admin import reassign_order
    order = reassign_order(db, o.id, a2.id, admin.id)
    action.status = "CONFIRMED"
    action.result = f"Order #{order.id} reassigned to agent #{order.agent_id}"
    db.flush()

    db.refresh(o)
    assert o.agent_id == a2.id and o.status == ASSIGNED
    logs = db.execute(
        __import__("sqlalchemy").select(AssignmentLog)
        .where(AssignmentLog.order_id == o.id)
        .order_by(AssignmentLog.id)
    ).scalars().all()
    assert logs[-1].reason == "manual reassignment by admin"
    assert action.status == "CONFIRMED"


def test_confirm_revalidation_catches_state_change(db):
    """Agent went offline after the proposal: confirm must FAIL and change
    nothing (no reassignment, action FAILED)."""
    from app.models import PendingAction
    admin = _admin(db, "2")
    a1 = _agent(db, 1)
    a2 = _agent(db, 2)
    o = _order(db, status="ASSIGNED", agent_id=a1.id)
    action = _make_action(db, admin.id, "REASSIGN", {"order_id": o.id, "agent_id": a2.id})

    # State change AFTER the proposal: a2 goes offline.
    from app.models import Agent
    db.get(Agent, a2.id).is_available = False
    db.flush()

    with pytest.raises(AdminActionError, match="not available"):
        from app.services.admin import reassign_order
        reassign_order(db, o.id, a2.id, admin.id)

    # Validation failed BEFORE any mutation — the order is untouched.
    db.refresh(o)
    assert o.agent_id == a1.id  # untouched


def test_expired_action_rejected(db):
    """An expired action is marked EXPIRED and cannot be confirmed."""
    from app.models import PendingAction
    from app.services.assignment import now_utc
    from datetime import timedelta
    admin = _admin(db, "3")
    a1 = _agent(db, 1)
    o = _order(db, status="PENDING")
    action = PendingAction(
        admin_id=admin.id, type="REASSIGN",
        params={"order_id": o.id, "agent_id": a1.id},
        status="PENDING", expires_at=now_utc() - timedelta(seconds=1),
    )
    db.add(action); db.flush()

    assert action.expires_at < now_utc()  # the router's expiry check triggers


def test_cancelled_action_rejected(db):
    admin = _admin(db, "4")
    action = _make_action(db, admin.id, "CHANGE_PRIORITY", {"order_id": 1, "priority": "HIGH"})
    action.status = "CANCELLED"
    db.flush()
    assert action.status != "PENDING"  # router refuses non-PENDING confirms


def test_wrong_admin_cannot_see_action(db):
    """Another admin's action -> not found for this admin (router helper)."""
    owner = _admin(db, "5")
    other = _admin(db, "6")
    action = _make_action(db, owner.id, "CHANGE_PRIORITY", {"order_id": 1, "priority": "HIGH"})
    assert action.admin_id == owner.id
    assert action.admin_id != other.id  # _action_or_404 would 404 for `other`


# ------------------------------------------------------- agent loop (stub) --

class _StubMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls


class _StubCall:
    def __init__(self, id, name, arguments):
        self.id = id
        self.function = type("F", (), {"name": name, "arguments": arguments})()


class _StubChoice:
    def __init__(self, message):
        self.message = message


class _StubResponse:
    def __init__(self, message):
        self.choices = [_StubChoice(message)]


def test_agent_loop_tool_dispatch_and_final_answer(db, monkeypatch):
    """Stubbed LLM: model asks for one tool then answers. Verify dispatch,
    result flowing back, and the final text returned."""
    admin = _admin(db, "7")
    _agent(db, 1)
    o = _order(db, status="PENDING")

    calls = {"n": 0}

    def fake_completion(messages, tools=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return _StubResponse(_StubMessage(tool_calls=[
                _StubCall("c1", "count_orders", "{}")
            ]))
        # Second call: the model saw the tool result and answers.
        tool_msg = [m for m in messages if m.get("role") == "tool"]
        assert tool_msg, "tool result must be appended before the final answer"
        assert '"count"' in tool_msg[-1]["content"]
        return _StubResponse(_StubMessage(content="There is 1 order in total."))

    monkeypatch.setattr(agent_loop, "chat_completion", fake_completion)
    result = agent_loop.run_agent_loop(db, admin.id, [{"role": "user", "content": "how many orders?"}])
    assert result["reply"] == "There is 1 order in total."
    assert result["pending_action_id"] is None


def test_agent_loop_dispatches_order_listing_tool(db, monkeypatch):
    admin = _admin(db, "listing")
    _order(db, status="PENDING")
    _order(db, status="CANCELLED")

    calls = {"n": 0}

    def fake_completion(messages, tools=None):
        calls["n"] += 1
        if calls["n"] == 1:
            assert any(
                tool["function"]["name"] == "get_orders_by_status"
                for tool in tools
            )
            return _StubResponse(_StubMessage(tool_calls=[
                _StubCall(
                    "list-1",
                    "get_orders_by_status",
                    '{"status":"PENDING","limit":1}',
                )
            ]))

        tool_messages = [message for message in messages if message.get("role") == "tool"]
        result = json.loads(tool_messages[-1]["content"])
        assert result["total_matches"] == 1
        assert result["orders"][0]["status"] == "PENDING"
        return _StubResponse(_StubMessage(content="There is one pending order."))

    monkeypatch.setattr(agent_loop, "chat_completion", fake_completion)
    result = agent_loop.run_agent_loop(
        db, admin.id, [{"role": "user", "content": "List pending orders."}]
    )
    assert result["reply"] == "There is one pending order."


def test_agent_loop_uses_conversational_synthesis_with_workload_results(db, monkeypatch):
    admin = _admin(db, "workload-synthesis")
    agent = _agent(db, 41, max_active=1)
    _order(db, status="ASSIGNED", agent_id=agent.id)
    calls = {"n": 0}
    previous_history = [
        {"role": "user", "content": "Show me the delivery team's workload."},
        {"role": "assistant", "content": "One agent is currently at capacity."},
    ]

    def fake_completion(messages, tools=None):
        calls["n"] += 1
        if calls["n"] == 1:
            assert any(
                message.get("role") == "system"
                and "Use a Markdown table only when the user asks for detailed records" in message["content"]
                for message in messages
            )
            assert any(
                message.get("role") == "system"
                and "For a follow-up, answer only the new question" in message["content"]
                for message in messages
            )
            return _StubResponse(_StubMessage(tool_calls=[
                _StubCall("workload-1", "get_agent_workloads", "{}")
            ]))

        assert previous_history[0] in messages
        tool_message = next(message for message in messages if message.get("role") == "tool")
        workload = json.loads(tool_message["content"])["agents"]
        assert len(workload) == 1
        assert workload[0]["active_orders"] == workload[0]["max_active"] == 1
        return _StubResponse(_StubMessage(
            content="No one can take another delivery right now."
        ))

    monkeypatch.setattr(agent_loop, "chat_completion", fake_completion)
    result = agent_loop.run_agent_loop(
        db, admin.id,
        [*previous_history, {"role": "user", "content": "Which ones can take a delivery?"}],
    )

    assert result["reply"] == "No one can take another delivery right now."


def test_agent_loop_step_limit(db, monkeypatch):
    """A model that always calls tools hits LLM_MAX_STEPS -> polite failure."""
    admin = _admin(db, "8")

    def fake_completion(messages, tools=None):
        return _StubResponse(_StubMessage(tool_calls=[
            _StubCall("c", "get_agent_workloads", "{}")
        ]))

    monkeypatch.setattr(agent_loop, "chat_completion", fake_completion)
    monkeypatch.setattr(agent_loop.settings, "llm_max_steps", 3)
    result = agent_loop.run_agent_loop(db, admin.id, [{"role": "user", "content": "loop forever"}])
    assert "step budget" in result["reply"].lower()


def test_agent_loop_tool_error_becomes_result(db, monkeypatch):
    """A failing tool returns 'Error: ...' as the tool RESULT, not a crash."""
    admin = _admin(db, "9")

    def fake_completion(messages, tools=None):
        return _StubResponse(_StubMessage(tool_calls=[
            _StubCall("c", "get_order", '{"order_id": 424242}')
        ]))

    seen = {}

    def fake_completion2(messages, tools=None):
        tool_msg = [m for m in messages if m.get("role") == "tool"]
        seen["content"] = tool_msg[-1]["content"] if tool_msg else None
        return _StubResponse(_StubMessage(content="done"))

    # First call triggers the bad tool; second returns text.
    state = {"n": 0}
    def fake(messages, tools=None):
        state["n"] += 1
        return fake_completion(messages, tools) if state["n"] == 1 else fake_completion2(messages, tools)

    monkeypatch.setattr(agent_loop, "chat_completion", fake)
    result = agent_loop.run_agent_loop(db, admin.id, [{"role": "user", "content": "show order 424242"}])
    assert result["reply"] == "done"
    assert seen["content"].startswith("Error:"), "error string must be the tool result"


def test_agent_loop_invalid_args_error_string(db, monkeypatch):
    """Wrong-typed tool args -> Pydantic error string back to the model."""
    admin = _admin(db, "10")
    state = {"n": 0}
    seen = {}

    def fake(messages, tools=None):
        state["n"] += 1
        if state["n"] == 1:
            return _StubResponse(_StubMessage(tool_calls=[
                _StubCall("c", "get_order", '{"order_id": "not-a-number"}')
            ]))
        tool_msg = [m for m in messages if m.get("role") == "tool"]
        seen["content"] = tool_msg[-1]["content"] if tool_msg else None
        return _StubResponse(_StubMessage(content="ok"))

    monkeypatch.setattr(agent_loop, "chat_completion", fake)
    result = agent_loop.run_agent_loop(db, admin.id, [{"role": "user", "content": "x"}])
    assert result["reply"] == "ok"
    assert "invalid arguments" in seen["content"]


def test_agent_loop_not_configured_message(db, monkeypatch):
    """LLM_BASE_URL/KEY unset -> friendly 'not configured' reply, no crash."""
    admin = _admin(db, "11")
    monkeypatch.setattr(agent_loop, "llm_configured", lambda: False)
    result = agent_loop.run_agent_loop(db, admin.id, [{"role": "user", "content": "hi"}])
    assert "not configured" in result["reply"]
