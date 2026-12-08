"""Phase 3 auth tests: login/logout/me roundtrip and role guard.

Uses the `client` fixture (TestClient with get_db overridden onto the
test transaction) so rows created in a test are visible to the API.
"""
from app.models import User
from app.security import hash_password


def _create_user(db, email, password, role):
    u = User(email=email, password_hash=hash_password(password),
             name={"admin": "A", "business": "B", "agent": "G"}[role], role=role)
    db.add(u)
    db.flush()
    return u


def test_login_me_logout_roundtrip(db, client):
    _create_user(db, "rt@test.com", "Secret@1", "business")

    # login sets the httpOnly cookie and returns the user
    r = client.post("/auth/login", json={"email": "rt@test.com", "password": "Secret@1"})
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "business"
    assert "password_hash" not in body
    assert "dms_session" in r.cookies

    # me works with the cookie
    r = client.get("/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == "rt@test.com"

    # logout clears it
    r = client.post("/auth/logout")
    assert r.status_code == 200
    client.cookies.clear()
    r = client.get("/auth/me")
    assert r.status_code == 401


def test_wrong_password_401_and_no_cookie(db, client):
    _create_user(db, "wp@test.com", "Right@1", "admin")
    r = client.post("/auth/login", json={"email": "wp@test.com", "password": "Wrong@1"})
    assert r.status_code == 401
    assert "dms_session" not in r.cookies


def test_unknown_email_same_401(client):
    # Same detail as wrong password — no user enumeration.
    r_ok = client.post("/auth/login", json={"email": "wp@test.com", "password": "Wrong@1"})
    r_unknown = client.post("/auth/login", json={"email": "ghost@test.com", "password": "Whatever@1"})
    assert r_unknown.status_code == 401
    assert r_unknown.json()["detail"] == r_ok.json()["detail"]


def test_me_without_cookie_401(client):
    client.cookies.clear()
    r = client.get("/auth/me")
    assert r.status_code == 401


def test_expired_token_401(db, client):
    from datetime import datetime, timedelta, timezone

    import jwt as pyjwt

    from app.config import settings

    u = _create_user(db, "exp@test.com", "P@ss", "agent")
    expired = pyjwt.encode(
        {"sub": str(u.id), "role": "agent",
         "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.jwt_secret, algorithm="HS256",
    )
    client.cookies.set("dms_session", expired)
    r = client.get("/auth/me")
    assert r.status_code == 401


def test_role_guard_403(db, client):
    """A business user hitting an admin-only dependency gets 403, not 401."""
    from fastapi import Depends

    from app.deps import require_role
    from app.main import app

    u = _create_user(db, "bizrole@test.com", "P@ss", "business")
    client.post("/auth/login", json={"email": "bizrole@test.com", "password": "P@ss"})

    # Register a temporary admin-only route to exercise require_role.
    @app.get("/tests/admin-only")
    def admin_only(user: User = Depends(require_role("admin"))):
        return {"ok": user.email}

    try:
        r = client.get("/tests/admin-only")
        assert r.status_code == 403
    finally:
        app.router.routes = [rt for rt in app.router.routes if getattr(rt, "path", "") != "/tests/admin-only"]
