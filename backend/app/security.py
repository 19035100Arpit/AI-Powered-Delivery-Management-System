"""Password hashing (bcrypt) and JWT creation/verification.

Kept deliberately small: two functions for passwords, two for tokens.
The JWT goes into an httpOnly cookie set by routers/auth.py — it contains
only the user id and role, nothing sensitive.
"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import settings

# Cookie name shared by routers/auth.py and the frontend middleware check.
SESSION_COOKIE = "dms_session"


def hash_password(plain: str) -> str:
    """bcrypt with an automatically generated salt."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time verification; returns False on any malformed hash."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> str:
    """Sign a JWT with the configured secret and expiry."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user_id), "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    """Return the payload dict, or None if invalid/expired.

    We deliberately return None instead of raising so callers can turn
    it straight into a 401.
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        return payload
    except jwt.ExpiredSignatureError:
        return None  # expired
    except jwt.InvalidTokenError:
        return None  # tampered / malformed
