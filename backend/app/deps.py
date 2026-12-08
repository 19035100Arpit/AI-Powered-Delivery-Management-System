"""FastAPI dependencies for authentication and role checks.

get_current_user: reads the session cookie, decodes the JWT, loads the user.
require_role:     dependency factory — 403 if the user's role isn't allowed.

Usage in a router:
    @router.get("/orders")
    def list_orders(user: User = Depends(require_role("business"))):
        ...
"""
from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .security import SESSION_COOKIE, decode_access_token


def get_current_user(
    db: Session = Depends(get_db),
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
) -> User:
    """Resolve the logged-in user from the httpOnly cookie, or 401."""
    if session_token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    payload = decode_access_token(session_token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    user = db.get(User, int(payload["sub"]))
    if user is None:
        # Token valid but the user was deleted — treat as logged out.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    return user


def require_role(*roles: str):
    """Dependency factory: allow only the given roles, 403 otherwise.

    Example: require_role("business") or require_role("admin", "agent")
    """
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not allowed for your role",
            )
        return user

    return checker
