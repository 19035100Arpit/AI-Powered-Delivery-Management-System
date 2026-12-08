"""Auth endpoints: login (sets httpOnly JWT cookie), logout, me.

Thin router — all password/JWT mechanics live in app/security.py.
"""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import LoginRequest, UserOut
from ..security import SESSION_COOKIE, create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    """Cookie flags come from env so dev (HTTP) and prod (HTTPS) differ."""
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=settings.jwt_expire_minutes * 60,
        httponly=True,                       # invisible to JS — XSS mitigation
        secure=settings.cookie_secure,       # true in production
        samesite=settings.cookie_samesite,   # "lax" same-origin; "none" cross-site
        path="/",
    )


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> User:
    """Verify credentials and set the session cookie.

    Unknown email and wrong password return the SAME 401 detail so an
    attacker cannot enumerate which emails are registered.
    """
    user = db.execute(
        select(User).where(User.email == body.email.lower())
    ).scalar_one_or_none()

    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    _set_session_cookie(response, create_access_token(user.id, user.role))
    return user


@router.post("/logout")
def logout(response: Response) -> dict[str, str]:
    """Clear the session cookie. Idempotent — safe to call when not logged in."""
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    """Who am I? Used by the frontend middleware and layouts."""
    return user
