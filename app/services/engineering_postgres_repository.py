"""Typed table gateways for VIDA's private PostgreSQL engineering schema.

These gateways are deliberately opt-in. They do not switch existing SQLite
services or the production Render persistence backend.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from psycopg import sql

from .. import postgres


@dataclass(frozen=True)
class TableSpec:
    name: str
    primary_key: tuple[str, ...]


TABLES = {
    "equipment": TableSpec("equipment_record", ("catalog_id", "revision")),
    "loads": TableSpec("load_catalog", ("load_id", "revision")),
    "bills": TableSpec("bill_record", ("bill_id",)),
    "integrations": TableSpec("integration_request", ("request_id",)),
    "projects": TableSpec("integration_project_draft", ("project_id",)),
    "market": TableSpec("market_daily_snapshot", ("provider", "instrument", "trading_date")),
}


class EngineeringRepository:
    """Transactional insert/read/list for an explicitly allowed VIDA table."""

    def __init__(self, domain: str):
        if domain not in TABLES:
            raise ValueError("UNKNOWN_ENGINEERING_DOMAIN")
        self.spec = TABLES[domain]

    def _table(self):
        return sql.Identifier("vida_core", self.spec.name)

    def _columns(self, cursor) -> set[str]:
        cursor.execute(
            """SELECT column_name FROM information_schema.columns
               WHERE table_schema = %s AND table_name = %s""",
            ("vida_core", self.spec.name),
        )
        return {row["column_name"] for row in cursor.fetchall()}

    def insert(self, values: Mapping[str, Any]) -> dict[str, Any]:
        """Insert one complete record; let PostgreSQL enforce all constraints."""
        if not values or any(k not in values for k in self.spec.primary_key):
            raise ValueError("MISSING_REQUIRED_PRIMARY_KEY")
        with postgres.connect_postgres() as connection:
            with connection.cursor() as cursor:
                columns = self._columns(cursor)
                if set(values) - columns:
                    raise ValueError("UNKNOWN_ENGINEERING_COLUMN")
                keys = tuple(values)
                query = sql.SQL(
                    "INSERT INTO {} ({}) VALUES ({}) RETURNING *"
                ).format(
                    self._table(),
                    sql.SQL(", ").join(map(sql.Identifier, keys)),
                    sql.SQL(", ").join(sql.Placeholder() for _ in keys),
                )
                cursor.execute(query, tuple(values[k] for k in keys))
                return dict(cursor.fetchone())

    def get(self, **key: Any) -> dict[str, Any] | None:
        if set(key) != set(self.spec.primary_key):
            raise ValueError("INVALID_ENGINEERING_PRIMARY_KEY")
        with postgres.connect_postgres() as connection:
            with connection.cursor() as cursor:
                where = sql.SQL(" AND ").join(
                    sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder())
                    for k in self.spec.primary_key
                )
                cursor.execute(
                    sql.SQL("SELECT * FROM {} WHERE {}").format(self._table(), where),
                    tuple(key[k] for k in self.spec.primary_key),
                )
                row = cursor.fetchone()
                return dict(row) if row is not None else None

    def list(self, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        if not (1 <= limit <= 500) or offset < 0:
            raise ValueError("INVALID_ENGINEERING_PAGINATION")
        with postgres.connect_postgres() as connection:
            with connection.cursor() as cursor:
                order = sql.SQL(", ").join(
                    sql.Identifier(k) for k in self.spec.primary_key
                )
                cursor.execute(
                    sql.SQL("SELECT * FROM {} ORDER BY {} LIMIT %s OFFSET %s").format(
                        self._table(), order
                    ),
                    (limit, offset),
                )
                return [dict(row) for row in cursor.fetchall()]

    def update(self, key: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any] | None:
        """Update non-key fields with schema-validated parameterized SQL."""
        if set(key) != set(self.spec.primary_key):
            raise ValueError("INVALID_ENGINEERING_PRIMARY_KEY")
        if not changes or set(changes) & set(self.spec.primary_key):
            raise ValueError("INVALID_ENGINEERING_UPDATE")
        with postgres.connect_postgres() as connection:
            with connection.cursor() as cursor:
                columns = self._columns(cursor)
                if set(changes) - columns:
                    raise ValueError("UNKNOWN_ENGINEERING_COLUMN")
                assignments = sql.SQL(", ").join(
                    sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder())
                    for k in changes
                )
                predicates = sql.SQL(" AND ").join(
                    sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder())
                    for k in self.spec.primary_key
                )
                cursor.execute(
                    sql.SQL("UPDATE {} SET {} WHERE {} RETURNING *").format(
                        self._table(), assignments, predicates
                    ),
                    tuple(changes.values()) + tuple(key[k] for k in self.spec.primary_key),
                )
                row = cursor.fetchone()
                return dict(row) if row is not None else None
