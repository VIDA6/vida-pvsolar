"""Shared SQLite helpers for local Vida persistence stores."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Mapping

from ..persistence import require_sqlite_backend


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open a local SQLite database with Vida's common safety defaults."""
    require_sqlite_backend()
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    """Return existing column names for a trusted internal table identifier."""
    return {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table})")
    }


def apply_column_migrations(
    connection: sqlite3.Connection,
    migrations: Mapping[str, Mapping[str, str]],
) -> None:
    """Apply additive, idempotent column migrations declared by a store."""
    for table, columns in migrations.items():
        existing = table_columns(connection, table)
        for column, declaration in columns.items():
            if column not in existing:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} {declaration}"
                )


def iso_value(value):
    """Serialize date/datetime-like values while preserving None."""
    return value.isoformat() if value is not None else None


def escape_like(value: str) -> str:
    """Escape SQLite LIKE wildcard characters for literal user search."""
    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )
