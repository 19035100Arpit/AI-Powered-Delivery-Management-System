"""AI assistant endpoints: role-scoped chat and admin-only action confirmation.

POST /ai/chat           -> run the agent loop, return {reply, pending_action?}
POST /ai/actions/{id}/confirm -> re-validate, EXECUTE via the same admin
                                 service functions as the manual UI, record
                                 CONFIRMED/FAILED
POST /ai/actions/{id}/cancel  -> mark CANCELLED (the admin declined)

Confirm rules (§10): the action must belong to THIS admin, be PENDING and
not expired; state is RE-VALIDATED at confirm time (the agent may have gone
offline / the order may be terminal since the proposal) — a failed
re-validation marks the action FAILED and changes NOTHING.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_role
from ..llm.agent_loop import run_agent_loop
from ..models import Agent, PendingAction, User
from ..services import admin as admin_service
from ..services.admin import AdminActionError
from ..services.assignment import now_utc
from ..services.status import InvalidTransition

router = APIRouter(prefix="/ai", tags=["ai"])


class ChatRequest(BaseModel):
    message: str = Field(max_length=4000)
    # Optional prior transcript so the client can hold multi-turn context.
    # Capped to keep payloads sane; the loop prepends its system prompt.
    history: list[dict] = Field(default_factory=list)


def _action_or_404(db: Session, action_id: int, admin: User) -> PendingAction:
    """Fetch a pending action owned by THIS admin, else 404 (no existence
    leak for other admins' actions — global rule 3)."""
    action = db.get(PendingAction, action_id)
    if action is None or action.admin_id != admin.id:
        raise HTTPException(status_code=404, detail="Action not found")
    return action


def _assistant_actor_id(db: Session, user: User) -> int:
    """Resolve an agent's order identity through its trusted profile row."""
    if user.role != "agent":
        return user.id
    profile = db.get(Agent, user.id)
    if profile is None:
        raise HTTPException(status_code=403, detail="Delivery agent profile not found")
    return profile.user_id


@router.post("/chat")
def chat(
    body: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "business", "agent")),
):
    """Run a role-scoped assistant turn; only admins receive action tools."""
    history = [
        {"role": item["role"], "content": item["content"][:4000]}
        for item in body.history[-20:]
        if isinstance(item, dict)
        and item.get("role") in {"user", "assistant"}
        and isinstance(item.get("content"), str)
    ]
    actor_id = _assistant_actor_id(db, user)
    result = run_agent_loop(db, actor_id, [
        *history,
        {"role": "user", "content": body.message},
    ], role=user.role)
    db.commit()  # proposals (pending_actions) written by tools, if any

    payload: dict = {"reply": result["reply"]}
    if result.get("pending_action_id"):
        action = db.get(PendingAction, result["pending_action_id"])
        if action is not None and action.admin_id == user.id and user.role == "admin":
            payload["pending_action"] = {
                "id": action.id,
                "type": action.type,
                "params": action.params,
                "status": action.status,
                "expires_at": action.expires_at.isoformat(),
            }
    return payload


@router.post("/actions/{action_id}/confirm")
def confirm_action(
    action_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Execute a confirmed proposal — through the REAL service functions.

    Re-validation happens inside services/admin.py (terminal order,
    offline/full agent, etc.). On success: CONFIRMED + result summary.
    On state change since proposal: FAILED + reason, nothing else changed.
    """
    action = _action_or_404(db, action_id, admin)

    if action.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Action is {action.status}, not PENDING")
    if action.expires_at < now_utc():
        action.status = "EXPIRED"
        action.result = "Expired before confirmation"
        db.commit()
        raise HTTPException(status_code=400, detail="Action has expired")

    params = action.params or {}
    try:
        if action.type == "REASSIGN":
            order = admin_service.reassign_order(
                db, params["order_id"], params["agent_id"], admin.id
            )
            action.result = (
                f"Order #{order.id} reassigned to agent #{order.agent_id}"
            )
        elif action.type == "CHANGE_PRIORITY":
            order = admin_service.change_priority(
                db, params["order_id"], params["priority"], admin.id
            )
            action.result = f"Order #{order.id} priority set to {order.priority}"
        else:
            raise AdminActionError(f"Unknown action type {action.type}")

        action.status = "CONFIRMED"
        db.commit()
        return {"id": action.id, "status": "CONFIRMED", "result": action.result}

    except (AdminActionError, InvalidTransition, KeyError) as exc:
        # State changed since the proposal (or params malformed): the action
        # FAILED and NOTHING was executed (the service raised before writing).
        db.rollback()
        action = db.get(PendingAction, action_id)
        action.status = "FAILED"
        action.result = f"Validation failed at confirm time: {exc}"
        db.commit()
        raise HTTPException(status_code=400, detail=action.result)


@router.post("/actions/{action_id}/cancel")
def cancel_action(
    action_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """The admin declined the proposal — mark CANCELLED."""
    action = _action_or_404(db, action_id, admin)
    if action.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Action is {action.status}, not PENDING")
    action.status = "CANCELLED"
    action.result = "Cancelled by admin"
    db.commit()
    return {"id": action.id, "status": "CANCELLED"}
