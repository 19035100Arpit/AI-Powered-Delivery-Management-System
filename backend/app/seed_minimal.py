"""Temporary minimal seed: one user per role so Phase 3 auth can be tested
by hand. Replaced by the full seed in app/seed.py (Phase 5).

Run: .venv/bin/python -m app.seed_minimal
"""
from sqlalchemy import select

from .db import SessionLocal
from .models import User
from .security import hash_password

# Demo credentials (temporary, until the full seed data lands in Phase 5)
USERS = [
    ("admin@test.com", "Admin@123", "Test Admin", "admin"),
    ("business@test.com", "Business@123", "Test Business", "business"),
    ("agent@test.com", "Agent@123", "Test Agent", "agent"),
]


def run() -> None:
    db = SessionLocal()
    try:
        for email, password, name, role in USERS:
            existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if existing is None:
                db.add(User(email=email, password_hash=hash_password(password),
                            name=name, role=role))
                print(f"created {email}")
            else:
                print(f"exists  {email}")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    run()
