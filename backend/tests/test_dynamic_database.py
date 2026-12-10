import json

import pytest

from app.models import User
from app.services import dynamic_database
from tests.conftest import mk_order


def _prepared(db, query, role="admin", actor_id=1, parameters=None):
    schema = dynamic_database.discover_schema(db)
    return dynamic_database._validate_and_prepare(
        query, parameters or {}, schema, role, actor_id, db.get_bind().dialect.name,
    )


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM orders",
        "UPDATE orders SET status = 'DELIVERED'",
        "DROP TABLE orders",
        "INSERT INTO orders (status) VALUES ('PENDING')",
        "SELECT id FROM orders; DELETE FROM orders",
        "SELECT id FROM pending_actions",
        "SELECT password_hash FROM users",
        "SELECT * FROM users",
        "SELECT pg_sleep(10)",
        "SELECT id FROM orders FOR UPDATE",
        "SELECT id INTO copied_orders FROM orders",
    ],
)
def test_readonly_sql_rejects_writes_private_columns_and_unsafe_access(db, query):
    with pytest.raises(dynamic_database.QueryRejected):
        _prepared(db, query)


def test_sql_literals_are_bound_and_limit_is_capped(db):
    statement, parameters = _prepared(
        db,
        "SELECT id FROM orders WHERE status = 'PENDING' LIMIT 9999",
    )

    assert "PENDING" not in statement
    assert "PENDING" in parameters.values()
    assert dynamic_database.MAX_RESULT_ROWS in parameters.values()
    assert "LIMIT :analytics_value_" in statement


@pytest.mark.parametrize(
    ("role", "predicate", "actor_id"),
    [
        ("business", "business_id", 17),
        ("agent", "agent_id", 23),
    ],
)
def test_non_admin_queries_are_tenant_scoped_and_ignore_supplied_actor_id(
    db, role, predicate, actor_id,
):
    statement, parameters = _prepared(
        db,
        "SELECT id, business_id, agent_id FROM orders WHERE business_id = :actor_id",
        role=role,
        actor_id=actor_id,
        parameters={"actor_id": 999999},
    )

    assert f"orders.{predicate} = :actor_id" in statement
    assert parameters["actor_id"] == actor_id


def test_non_admin_related_tables_are_scoped_through_orders(db):
    statement, parameters = _prepared(
        db, "SELECT order_id, to_status FROM order_status_history",
        role="business", actor_id=8,
    )
    assert "FROM orders WHERE business_id = :actor_id" in statement
    assert parameters["actor_id"] == 8


def test_schema_metadata_is_discovered_but_credentials_are_not_llm_context(db):
    metadata = dynamic_database.discover_schema(db)
    assert "orders" in metadata
    assert {"business_id", "agent_id", "status"} <= {
        column["name"] for column in metadata["orders"]["columns"]
    }

    users_schema = dynamic_database._llm_table_metadata(metadata["users"])
    visible_columns = {column["name"] for column in users_schema["columns"]}
    assert "password_hash" not in visible_columns
    assert "email" not in visible_columns


def test_schema_selector_sends_only_relevant_catalog_and_returns_safe_context(db, monkeypatch):
    observed = {}

    def fake_completion(messages):
        observed["catalog"] = json.loads(messages[-1]["content"])["catalog"]
        return type("Response", (), {
            "choices": [type("Choice", (), {
                "message": type("Message", (), {
                    "content": '{"tables":["orders"]}'
                })()
            })()]
        })()

    monkeypatch.setattr(dynamic_database, "chat_completion", fake_completion)
    schema = json.loads(dynamic_database.get_relevant_schema(db, "Show pending orders"))

    assert "orders" in observed["catalog"]
    assert "users" not in observed["catalog"]
    assert all(
        column not in {"password_hash", "email", "customer_phone"}
        for columns in observed["catalog"].values()
        for column in columns
    )
    assert "password_hash" not in json.dumps(schema)


def test_query_timeout_is_set_and_restored_for_current_dialect(db):
    from sqlalchemy import text

    dialect = db.get_bind().dialect.name
    previous = dynamic_database._set_query_timeout(db)
    try:
        if dialect == "postgresql":
            value = db.execute(text("SHOW statement_timeout")).scalar_one()
            assert value == "5s"
        else:
            value = db.execute(text("SELECT @@max_statement_time")).scalar_one()
            assert float(value) == dynamic_database.QUERY_TIMEOUT_SECONDS
    finally:
        dynamic_database._restore_query_timeout(db, previous)


def test_execution_enforces_maximum_result_rows(db):
    query = " UNION ALL ".join("SELECT 1 AS value" for _ in range(201))
    result = json.loads(dynamic_database.execute_readonly_sql(
        db, query, {}, "admin", 1,
    ))

    assert result["row_count"] == dynamic_database.MAX_RESULT_ROWS
    assert len(result["rows"]) == dynamic_database.MAX_RESULT_ROWS


def test_business_query_returns_only_authenticated_business_orders(db, business_user):
    other_business = User(
        email="other-dynamic-business@test.com",
        password_hash="x",
        name="Other business",
        role="business",
    )
    db.add(other_business)
    db.flush()
    mine = mk_order(db, business_user.id)
    theirs = mk_order(db, other_business.id)

    result = json.loads(dynamic_database.execute_readonly_sql(
        db,
        "SELECT id, business_id FROM orders ORDER BY id",
        {},
        "business",
        business_user.id,
    ))

    returned_ids = {row["id"] for row in result["rows"]}
    assert mine.id in returned_ids
    assert theirs.id not in returned_ids


def test_admin_agent_loop_does_not_expose_action_tools_to_other_roles(db, monkeypatch):
    from app.llm import agent_loop

    business = User(
        email="dynamic-role@test.com",
        password_hash="x",
        name="Business",
        role="business",
    )
    db.add(business)
    db.flush()
    monkeypatch.setattr(agent_loop, "llm_configured", lambda: True)
    captured = {}

    def fake_completion(messages, tools=None):
        captured["tools"] = tools
        return type("Response", (), {
            "choices": [type("Choice", (), {
                "message": type("Message", (), {"content": "Ready", "tool_calls": None})()
            })()]
        })()

    monkeypatch.setattr(agent_loop, "chat_completion", fake_completion)
    result = agent_loop.run_agent_loop(db, business.id, [], role="business")

    names = {tool["function"]["name"] for tool in captured["tools"]}
    assert names == {"get_relevant_schema", "execute_readonly_sql"}
    assert result["reply"] == "Ready"
