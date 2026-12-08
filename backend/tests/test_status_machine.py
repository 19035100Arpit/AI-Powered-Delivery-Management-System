"""Status machine tests: every allowed transition succeeds and writes exactly
one history row; every disallowed one raises InvalidTransition; going back to
PENDING clears agent_id. Run: pytest tests/test_status_machine.py -q"""
import pytest

from app.constants import ALLOWED_TRANSITIONS
from app.services.status import InvalidTransition, change_status
from tests.conftest import mk_order


def test_every_allowed_transition_succeeds_and_writes_one_history_row(db, business_user):
    """Walk the full matrix: for each current status, try every listed target."""
    for current, targets in ALLOWED_TRANSITIONS.items():
        for target in targets:
            # DELIVERED/CANCELLED/DELIVERY_FAILED are terminal -> skip as sources
            order = mk_order(db, business_user.id, status=current, agent_id=None)
            from app.models import Agent, User

            if target in ("ASSIGNED", "ACCEPTED", "PICKED_UP"):
                # These targets imply an agent holds the order; attach one.
                agent_user = User(email=f"ag-{current}-{target}@t.com", password_hash="x",
                                  name="A", role="agent")
                db.add(agent_user)
                db.flush()
                db.add(Agent(user_id=agent_user.id, lat=28.6, lng=77.2))
                db.flush()
                order.agent_id = agent_user.id
                db.flush()

            before = len(order.history)
            change_status(db, order, target, actor_id=business_user.id)
            db.flush()

            assert order.status == target
            assert len(order.history) == before + 1, (
                f"{current}->{target} must write exactly one history row"
            )
            row = order.history[-1]
            assert row.from_status == current and row.to_status == target
            assert row.changed_by == business_user.id


def test_every_disallowed_transition_raises(db, business_user):
    """For each status, every status NOT in its allowed set must raise."""
    all_statuses = set(ALLOWED_TRANSITIONS.keys())
    for current, targets in ALLOWED_TRANSITIONS.items():
        for target in all_statuses - targets - {current}:
            order = mk_order(db, business_user.id, status=current)
            with pytest.raises(InvalidTransition):
                change_status(db, order, target, actor_id=business_user.id)
            # Nothing changed: status intact, no history row added
            assert order.status == current
            assert len(order.history) == 0


def test_terminal_status_has_no_exits(db, business_user):
    for terminal in ("DELIVERED", "CANCELLED", "DELIVERY_FAILED"):
        assert ALLOWED_TRANSITIONS[terminal] == set()


def test_back_to_pending_clears_agent_id(db, business_user):
    """ASSIGNED -> PENDING (rejection) must empty the order's agent."""
    from app.models import Agent, User
    agent_user = User(email="rejectme@t.com", password_hash="x", name="A", role="agent")
    db.add(agent_user); db.flush()
    db.add(Agent(user_id=agent_user.id, lat=28.6, lng=77.2)); db.flush()

    order = mk_order(db, business_user.id, status="PENDING")
    change_status(db, order, "ASSIGNED", actor_id=business_user.id, note="assigned")
    order.agent_id = agent_user.id
    db.flush()

    change_status(db, order, "PENDING", actor_id=agent_user.id, note="agent rejected")
    assert order.agent_id is None
    assert order.status == "PENDING"


def test_noop_transition_writes_nothing(db, business_user):
    order = mk_order(db, business_user.id, status="PENDING")
    change_status(db, order, "PENDING", actor_id=business_user.id)
    assert len(order.history) == 0


def test_invalid_transition_message_mentions_allowed(db, business_user):
    order = mk_order(db, business_user.id, status="PENDING")
    with pytest.raises(InvalidTransition) as exc:
        change_status(db, order, "DELIVERED", actor_id=business_user.id)
    assert "PENDING" in str(exc.value) and "DELIVERED" in str(exc.value)
