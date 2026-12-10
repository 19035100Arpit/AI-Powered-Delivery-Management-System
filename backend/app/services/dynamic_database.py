"""Schema discovery and guarded, read-only analytics queries."""
import json
import logging
import re
import time
from typing import Any

import sqlglot
from sqlglot import exp
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ..llm.client import chat_completion

logger = logging.getLogger(__name__)

SCHEMA_CACHE_SECONDS = 300
MAX_RESULT_ROWS = 200
QUERY_TIMEOUT_SECONDS = 5
MAX_QUERY_LENGTH = 20_000
QUERY_RETRY_LIMIT = 2
_SCHEMA_CACHE: dict[tuple[int, str | None], tuple[float, dict[str, Any]]] = {}
_SENSITIVE_COLUMNS = {"password_hash", "email", "customer_phone"}
_EXCLUDED_TABLES = {"pending_actions"}
_SCOPED_TABLES = {
    "orders", "users", "agents", "order_status_history", "assignment_logs",
}
_SAFE_FUNCTIONS = {
    "ABS", "AVG", "CAST", "CEIL", "CEILING", "COALESCE", "COUNT", "DATE",
    "CURRENT_DATE", "CURRENT_TIMESTAMP", "DATE_TRUNC", "EXTRACT", "FLOOR",
    "GREATEST", "LEAST", "LOWER", "MAX", "MIN", "NOW", "NULLIF", "ROUND",
    "SUM", "UPPER",
}


class QueryRejected(ValueError):
    """A query violates the analytics SQL policy."""


def refresh_schema_cache(bind=None) -> None:
    """Clear cached schema metadata, or only the entry for one database bind."""
    if bind is None:
        _SCHEMA_CACHE.clear()
        return
    engine = getattr(bind, "engine", bind)
    key_prefix = id(engine)
    for key in list(_SCHEMA_CACHE):
        if key[0] == key_prefix:
            del _SCHEMA_CACHE[key]


def discover_schema(db: Session) -> dict[str, Any]:
    """Inspect current tables, columns, keys, constraints, and enum values."""
    bind = db.get_bind()
    engine = getattr(bind, "engine", bind)
    schema = getattr(bind, "schema", None)
    cache_key = (id(engine), schema)
    now = time.monotonic()
    cached = _SCHEMA_CACHE.get(cache_key)
    if cached and now - cached[0] < SCHEMA_CACHE_SECONDS:
        return cached[1]

    inspector = inspect(bind)
    tables: dict[str, Any] = {}
    for table_name in sorted(inspector.get_table_names(schema=schema)):
        if table_name in _EXCLUDED_TABLES:
            continue
        columns = []
        enum_values: dict[str, list[str]] = {}
        for column in inspector.get_columns(table_name, schema=schema):
            column_type = column["type"]
            values = list(getattr(column_type, "enums", []) or [])
            if values:
                enum_values[column["name"]] = values
            columns.append({
                "name": column["name"],
                "type": str(column_type),
                "nullable": bool(column.get("nullable", True)),
                "default": str(column["default"]) if column.get("default") is not None else None,
                "enum_values": values,
            })
        tables[table_name] = {
            "columns": columns,
            "primary_key": inspector.get_pk_constraint(table_name, schema=schema).get("constrained_columns", []),
            "foreign_keys": [
                {
                    "columns": fk.get("constrained_columns", []),
                    "referred_table": fk.get("referred_table"),
                    "referred_columns": fk.get("referred_columns", []),
                }
                for fk in inspector.get_foreign_keys(table_name, schema=schema)
            ],
            "constraints": inspector.get_check_constraints(table_name, schema=schema),
            "enum_values": enum_values,
        }
    _SCHEMA_CACHE[cache_key] = (now, tables)
    return tables


def _column_names(metadata: dict[str, Any]) -> set[str]:
    return {column["name"] for column in metadata["columns"]}


def _llm_table_metadata(table: dict[str, Any]) -> dict[str, Any]:
    """Keep credentials and direct contact details out of model context."""
    excluded = {"password_hash", "email", "customer_phone"}
    return {
        **table,
        "columns": [column for column in table["columns"] if column["name"] not in excluded],
        "enum_values": {
            name: values for name, values in table["enum_values"].items()
            if name not in excluded
        },
    }


def _related_tables(tables: dict[str, Any], names: set[str]) -> set[str]:
    related = set(names)
    frontier = set(names)
    for _ in range(2):
        neighbors = set()
        for table_name in frontier:
            table = tables.get(table_name)
            if not table:
                continue
            for foreign_key in table["foreign_keys"]:
                target = foreign_key.get("referred_table")
                if target in tables:
                    neighbors.add(target)
            for other_name, other in tables.items():
                if any(fk.get("referred_table") == table_name for fk in other["foreign_keys"]):
                    neighbors.add(other_name)
        frontier = neighbors - related
        related.update(frontier)
    return related


def _fallback_relevance(question: str, tables: dict[str, Any]) -> set[str]:
    def normalized_words(value: str) -> set[str]:
        forms = set()
        for word in re.findall(r"[a-z0-9]+", value.lower()):
            if word.endswith("ies") and len(word) > 4:
                forms.add(word[:-3] + "y")
            elif word.endswith("es") and len(word) > 4:
                forms.add(word[:-2])
            elif word.endswith("s") and len(word) > 3 and not word.endswith("ss"):
                forms.add(word[:-1])
            forms.add(word)
        return forms

    words = normalized_words(question)
    scores: list[tuple[int, str]] = []
    for name, metadata in tables.items():
        terms = normalized_words(name)
        for column in metadata["columns"]:
            terms.update(normalized_words(column["name"]))
        score = sum(1 for word in words if len(word) > 2 and word in terms)
        if score:
            scores.append((score, name))
    if not scores:
        return set()
    highest = max(score for score, _ in scores)
    return {name for score, name in scores if score == highest or score >= 2}


def get_relevant_schema(db: Session, question: str) -> str:
    """Select likely tables, using the LLM only when fallback candidates are ambiguous."""
    tables = discover_schema(db)
    if not tables:
        return json.dumps({"error": "No queryable application tables were discovered."})

    candidates = _fallback_relevance(question, tables)
    if not candidates:
        return json.dumps({
            "error": "I could not identify relevant database tables. Please clarify what records or measure you mean."
        })
    selected = candidates if len(candidates) == 1 else set()
    if len(candidates) > 1:
        catalog = {
            name: [column["name"] for column in _llm_table_metadata(table)["columns"]]
            for name, table in tables.items() if name in candidates
        }
        prompt = [
            {
                "role": "system",
                "content": (
                    "Select the database tables needed to answer the user's analytics request. "
                    "Return only JSON in the form {\"tables\":[\"actual_table_name\"]}. "
                    "Use only names from the supplied catalog. Do not generate SQL."
                ),
            },
            {"role": "user", "content": json.dumps({"question": question, "catalog": catalog})},
        ]
        try:
            response = chat_completion(prompt)
            content = response.choices[0].message.content or ""
            selection = json.loads(content)
            selected = {
                name for name in selection.get("tables", [])
                if isinstance(name, str) and name in candidates
            }
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            selected = set()

    if not selected:
        selected = candidates
    if not selected:
        return json.dumps({
            "error": "I could not identify relevant database tables. Please clarify what records or measure you mean."
        })

    relevant = _related_tables(tables, selected)
    logger.info(
        "analytics schema selected question_length=%d tables=%s",
        len(question), sorted(relevant),
    )
    return json.dumps({
        name: _llm_table_metadata(tables[name]) for name in sorted(relevant)
    })


def _relation_policy(table_name: str, role: str, actor_id: int) -> exp.Expression | None:
    alias = table_name
    actor = exp.Placeholder(this="actor_id")
    if role == "admin":
        return None

    if table_name == "orders":
        ownership_column = "business_id" if role == "business" else "agent_id"
        return exp.column(ownership_column, table=alias).eq(actor.copy())

    if table_name == "users":
        own_user = exp.column("id", table=alias).eq(actor.copy())
        linked_column = "agent_id" if role == "business" else "business_id"
        scoped_column = "business_id" if role == "business" else "agent_id"
        linked_orders = (
            exp.select(exp.column(linked_column))
            .from_("orders")
            .where(exp.column(scoped_column).eq(actor.copy()))
        )
        return exp.or_(own_user, exp.column("id", table=alias).isin(linked_orders))

    if table_name == "agents":
        if role == "agent":
            return exp.column("user_id", table=alias).eq(actor.copy())
        linked_orders = (
            exp.select(exp.column("agent_id"))
            .from_("orders")
            .where(exp.column("business_id").eq(actor.copy()))
            .where(exp.column("agent_id").is_not(None))
        )
        return exp.column("user_id", table=alias).isin(linked_orders)

    if table_name in {"order_status_history", "assignment_logs"}:
        owner_column = "business_id" if role == "business" else "agent_id"
        scoped_orders = (
            exp.select(exp.column("id"))
            .from_("orders")
            .where(exp.column(owner_column).eq(actor.copy()))
        )
        return exp.column("order_id", table=alias).isin(scoped_orders)

    return None


def _secure_tables(
    tree: exp.Expression, metadata: dict[str, Any], role: str, actor_id: int,
) -> None:
    tables = list(tree.find_all(exp.Table))
    source_names = {node.name for node in tables}
    aliases: dict[str, str] = {}
    for table in tables:
        name = table.name
        if name not in metadata or name in _EXCLUDED_TABLES:
            raise QueryRejected(f"Table '{name}' is not available to the analytics agent.")
        if table.db or table.catalog:
            raise QueryRejected("Qualified database or system-catalog access is not allowed.")
        if role != "admin" and name not in _SCOPED_TABLES:
            raise QueryRejected(f"Table '{name}' is not available for your role.")
        alias = table.alias_or_name
        aliases[alias.lower()] = name
        if role == "admin":
            continue
        condition = _relation_policy(name, role, actor_id)
        if condition is None:
            raise QueryRejected(f"Table '{name}' has no tenant-access policy.")
        allowed_columns = sorted(_column_names(metadata[name]) - _SENSITIVE_COLUMNS)
        filtered = exp.select(
            *(exp.column(column_name) for column_name in allowed_columns)
        ).from_(exp.to_table(name)).where(condition)
        table.replace(exp.Subquery(this=filtered).as_(alias))
    tree.meta["analytics_source_tables"] = source_names
    tree.meta["analytics_aliases"] = aliases


def _validate_columns(tree: exp.Expression, metadata: dict[str, Any], role: str) -> None:
    aliases = tree.meta.get("analytics_aliases", {})
    source_names = tree.meta.get("analytics_source_tables", set())
    available = {}
    for table_name in source_names:
        available[table_name] = _column_names(metadata[table_name]) - _SENSITIVE_COLUMNS
    for star in tree.find_all(exp.Star):
        if isinstance(star.parent, (exp.Select, exp.Column)):
            raise QueryRejected("Select explicit columns instead of using '*'.")
    for column in tree.find_all(exp.Column):
        name = column.name
        qualifier = (column.table or "").lower()
        if qualifier and qualifier in aliases:
            table_names = {aliases[qualifier]}
        elif qualifier:
            raise QueryRejected(f"Column qualifier '{column.table}' is not available.")
        else:
            table_names = set(source_names)
        allowed = set().union(*(available.get(table, set()) for table in table_names))
        if name == "*":
            if any(_column_names(metadata[table]) != available[table] for table in table_names):
                raise QueryRejected("Select explicit columns instead of using '*'.")
        elif name not in allowed:
            raise QueryRejected(f"Column '{name}' is not available to the analytics agent.")


def _validate_functions(tree: exp.Expression) -> None:
    for function in tree.find_all(exp.Func):
        name = function.sql_name().upper()
        if name not in _SAFE_FUNCTIONS:
            raise QueryRejected(f"Function '{name.lower()}' is not allowed.")
    for node in tree.walk():
        if isinstance(node, (exp.Command, exp.DDL, exp.DML, exp.Transaction, exp.Lock, exp.Into)):
            raise QueryRejected("Only read-only SELECT queries are allowed.")


def _parameterize_literals(tree: exp.Expression, supplied: dict[str, Any]) -> dict[str, Any]:
    parameters = dict(supplied)
    for placeholder in tree.find_all(exp.Placeholder):
        name = placeholder.name
        if not name or name not in parameters:
            raise QueryRejected(f"Missing value for SQL parameter '{name or '?'}'.")
    next_index = 0
    for literal in list(tree.find_all(exp.Literal)):
        name = f"analytics_value_{next_index}"
        next_index += 1
        if literal.is_number:
            raw_value = literal.this
            parameters[name] = int(raw_value) if re.fullmatch(r"[+-]?\d+", raw_value) else float(raw_value)
        else:
            parameters[name] = literal.this
        literal.replace(exp.Placeholder(this=name))
    return parameters


def _validate_and_prepare(
    query: str, supplied_parameters: dict[str, Any], metadata: dict[str, Any],
    role: str, actor_id: int, dialect: str,
) -> tuple[str, dict[str, Any]]:
    if not query.strip() or len(query) > MAX_QUERY_LENGTH:
        raise QueryRejected("Query is empty or exceeds the maximum length.")
    try:
        parsed = sqlglot.parse(query, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise QueryRejected("The SQL syntax could not be parsed. Check the discovered schema and try again.") from exc
    if len(parsed) != 1 or parsed[0] is None:
        raise QueryRejected("Multiple SQL statements are not allowed.")
    tree = parsed[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise QueryRejected("Only read-only SELECT queries are allowed.")
    if any(isinstance(node, (exp.Command, exp.DDL, exp.DML, exp.Transaction, exp.Lock, exp.Into)) for node in tree.walk()):
        raise QueryRejected("Only read-only SELECT queries are allowed.")
    _validate_functions(tree)
    original_tables = list(tree.find_all(exp.Table))
    tree.meta["analytics_source_tables"] = {table.name for table in original_tables}
    tree.meta["analytics_aliases"] = {
        table.alias_or_name.lower(): table.name for table in original_tables
    }
    for table in original_tables:
        if table.name not in metadata or table.name in _EXCLUDED_TABLES:
            raise QueryRejected(f"Table '{table.name}' is not available to the analytics agent.")
        if role != "admin" and table.name not in _SCOPED_TABLES:
            raise QueryRejected(f"Table '{table.name}' is not available for your role.")
    _validate_columns(tree, metadata, role)
    _secure_tables(tree, metadata, role, actor_id)
    if tree.args.get("limit") is None:
        tree = tree.limit(MAX_RESULT_ROWS)
    else:
        limit_node = tree.args["limit"].expression
        if isinstance(limit_node, exp.Literal) and limit_node.is_number:
            limit_node.replace(exp.Literal.number(min(int(limit_node.this), MAX_RESULT_ROWS)))
    bound_input = dict(supplied_parameters)
    if role != "admin":
        bound_input["actor_id"] = actor_id
    parameters = _parameterize_literals(tree, bound_input)
    sql_dialect = "postgres" if dialect == "postgresql" else dialect
    return tree.sql(dialect=sql_dialect), parameters


def _set_query_timeout(db: Session) -> tuple[str, Any] | None:
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        db.execute(text(f"SET LOCAL statement_timeout = '{QUERY_TIMEOUT_SECONDS}s'"))
        return None
    if dialect in {"mysql", "mariadb"}:
        previous = db.execute(text("SELECT @@max_statement_time")).scalar_one_or_none()
        db.execute(
            text("SET SESSION max_statement_time = :timeout"),
            {"timeout": QUERY_TIMEOUT_SECONDS},
        )
        return ("SET SESSION max_statement_time = :timeout", previous or 0)
    return None


def _restore_query_timeout(db: Session, previous: tuple[str, Any] | None) -> None:
    if previous is not None:
        db.execute(text(previous[0]), {"timeout": previous[1]})


def execute_readonly_sql(
    db: Session, query: str, parameters: dict[str, Any] | None,
    role: str, actor_id: int,
) -> str:
    """Validate, scope, parameterize, and execute one read-only analytics query."""
    start = time.monotonic()
    metadata = discover_schema(db)
    dialect = db.get_bind().dialect.name
    try:
        statement, bound = _validate_and_prepare(
            query, parameters or {}, metadata, role, actor_id, dialect,
        )
    except QueryRejected as exc:
        logger.info("analytics query rejected role=%s", role)
        return json.dumps({"error": str(exc), "retryable": True})

    logger.info(
        "analytics query validated role=%s tables=%s sql=%s",
        role, sorted(metadata_table_names(statement, metadata)), statement,
    )
    previous_timeout = None
    try:
        previous_timeout = _set_query_timeout(db)
        with db.begin_nested():
            rows = db.execute(text(statement), bound).mappings().fetchmany(MAX_RESULT_ROWS)
        result = [dict(row) for row in rows]
        elapsed_ms = round((time.monotonic() - start) * 1000)
        logger.info("analytics query complete role=%s duration_ms=%d rows=%d", role, elapsed_ms, len(result))
        return json.dumps({"rows": result, "row_count": len(result), "limit": MAX_RESULT_ROWS}, default=str)
    except Exception as exc:
        logger.warning(
            "analytics query failed role=%s error_type=%s",
            role, type(exc).__name__,
        )
        return json.dumps({
            "error": "The database could not run this query. Check the discovered schema and regenerate the SQL.",
            "retryable": True,
        })
    finally:
        if previous_timeout is not None:
            _restore_query_timeout(db, previous_timeout)


def metadata_table_names(statement: str, metadata: dict[str, Any]) -> set[str]:
    """Return referenced known table names for structured, non-sensitive logs."""
    try:
        return {
            table.name for table in sqlglot.parse_one(statement, read="postgres").find_all(exp.Table)
            if table.name in metadata
        }
    except sqlglot.errors.ParseError:
        return set()
