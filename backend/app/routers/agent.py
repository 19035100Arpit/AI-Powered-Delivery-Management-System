"""Agent endpoints — thin wrappers; logic in services/agents.py.

LookupError (foreign/unassigned order) -> 404; AgentActionError (invalid
state move) -> 400; everything else delegated to the service layer.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_role
from ..models import User
from ..schemas import AvailabilityRequest, OrderOut, StatusUpdateRequest
from ..services import agents as agents_service

router = APIRouter(prefix="/agent", tags=["agent"])


@router.get("/orders", response_model=list[OrderOut])
def my_orders(
    db: Session = Depends(get_db),
    agent: User = Depends(require_role("agent")),
):
    """Orders assigned to ME — active first, then finished ones."""
    try:
        return agents_service.list_agent_orders(db, agent.id)
    except agents_service.AgentActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/orders/{order_id}/accept", response_model=OrderOut)
def accept(
    order_id: int,
    db: Session = Depends(get_db),
    agent: User = Depends(require_role("agent")),
):
    try:
        order = agents_service.accept_order(db, order_id, agent.id)
        db.commit()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception:
        raise
    return order


@router.post("/orders/{order_id}/reject", response_model=OrderOut)
def reject(
    order_id: int,
    db: Session = Depends(get_db),
    agent: User = Depends(require_role("agent")),
):
    try:
        order = agents_service.reject_order(db, order_id, agent.id)
        db.commit()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception:
        raise
    return order


@router.post("/orders/{order_id}/status", response_model=OrderOut)
def update_status(
    order_id: int,
    body: StatusUpdateRequest,
    db: Session = Depends(get_db),
    agent: User = Depends(require_role("agent")),
):
    try:
        order = agents_service.update_delivery_status(db, order_id, agent.id, body.status)
        db.commit()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except agents_service.AgentActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        raise
    return order


@router.get("/me", response_model=dict)
def agent_profile(
    db: Session = Depends(get_db),
    agent: User = Depends(require_role("agent")),
):
    """The calling agent's profile incl. availability (for the dashboard toggle)."""
    try:
        profile = agents_service.get_agent_profile(db, agent.id)
    except agents_service.AgentActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "user_id": agent.id,
        "name": agent.name,
        "email": agent.email,
        "is_available": profile.is_available,
        "max_active": profile.max_active,
    }


@router.post("/availability", response_model=dict)
def set_availability(
    body: AvailabilityRequest,
    db: Session = Depends(get_db),
    agent: User = Depends(require_role("agent")),
):
    try:
        agent_profile = agents_service.set_availability(db, agent.id, body.is_available)
        db.commit()
    except agents_service.AgentActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        raise
    return {
        "user_id": agent.id,
        "is_available": agent_profile.is_available,
        # The caller may want to refresh their queue after a re-shuffle.
        "message": "You are now online" if agent_profile.is_available else "You are now offline",
    }
