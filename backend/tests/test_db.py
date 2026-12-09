"""Verify database table access and a rolled-back read/write roundtrip."""

from uuid import uuid4

from sqlalchemy import inspect, text

from app.db import engine


EXPECTED_TABLES = {
    "users",
    "agents",
    "orders",
    "order_status_history",
    "assignment_logs",
    "pending_actions",
}


def test_database_read_write():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            tables = set(inspect(connection).get_table_names())
            missing = EXPECTED_TABLES - tables
            assert not missing, f"Missing database tables: {sorted(missing)}"

            connection.execute(text("SELECT id FROM users LIMIT 1"))

            email = f"db-check-{uuid4().hex}@example.invalid"
            params = {
                "email": email,
                "password_hash": "connectivity-check",
                "name": "Database Connectivity Check",
                "role": "business",
            }

            if connection.dialect.name == "postgresql":
                user_id = connection.execute(
                    text(
                        """
                        INSERT INTO users (email, password_hash, name, role)
                        VALUES (:email, :password_hash, :name, CAST(:role AS user_role))
                        RETURNING id
                        """
                    ),
                    params,
                ).scalar_one()
            else:
                result = connection.execute(
                    text(
                        """
                        INSERT INTO users (email, password_hash, name, role)
                        VALUES (:email, :password_hash, :name, :role)
                        """
                    ),
                    params,
                )
                user_id = result.lastrowid

            saved_email = connection.execute(
                text("SELECT email FROM users WHERE id = :user_id"),
                {"user_id": user_id},
            ).scalar_one()
            assert saved_email == email
        finally:
            transaction.rollback()


if __name__ == "__main__":
    test_database_read_write()
    print("Database tables are readable; users table insert/read succeeded and was rolled back.")
