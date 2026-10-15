from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .config import settings


MIGRATION_DIR = Path(__file__).resolve().parent / "sql" / "postgres"


def _require_postgres_configuration() -> str:
    if settings.persistence_backend != "postgres":
        raise RuntimeError(
            "POSTGRES_BACKEND_NOT_SELECTED:"
            "set VIDA_PERSISTENCE_BACKEND=postgres only after migration/parity validation"
        )
    if not settings.database_url:
        raise RuntimeError("POSTGRES_DATABASE_URL_MISSING")
    return settings.database_url


def connect_postgres(*, autocommit: bool = False):
    """Open one server-side PostgreSQL connection without leaking the DSN."""
    dsn = _require_postgres_configuration()
    return psycopg.connect(
        dsn,
        autocommit=autocommit,
        row_factory=dict_row,
        connect_timeout=10,
        application_name="vida-pvsolar",
        prepare_threshold=None,
    )


def migration_files() -> tuple[Path, ...]:
    return tuple(sorted(MIGRATION_DIR.glob("*.sql")))


def migration_plan() -> list[dict[str, str]]:
    plan: list[dict[str, str]] = []
    for path in migration_files():
        raw = path.read_bytes()
        plan.append(
            {
                "name": path.name,
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    return plan


def validate_migration_checksum(name: str, stored: str, expected: str) -> None:
    if stored != expected:
        raise RuntimeError(f"POSTGRES_MIGRATION_CHECKSUM_DRIFT:{name}")


def _bootstrap_migration_table(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute("CREATE SCHEMA IF NOT EXISTS vida_core")
        cursor.execute("REVOKE ALL ON SCHEMA vida_core FROM PUBLIC")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS vida_core.vida_schema_migration (
                migration_name text PRIMARY KEY,
                sha256 text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )


def apply_migrations() -> dict[str, Any]:
    """Apply pending immutable migrations transactionally.

    A migration filename is immutable once recorded. If the on-disk SHA changes,
    execution stops instead of silently rewriting migration history.
    """
    plan = migration_plan()
    applied: list[str] = []
    skipped: list[str] = []

    with connect_postgres() as connection:
        _bootstrap_migration_table(connection)
        with connection.cursor() as cursor:
            for item in plan:
                row = cursor.execute(
                    """
                    SELECT sha256
                    FROM vida_core.vida_schema_migration
                    WHERE migration_name = %s
                    """,
                    (item["name"],),
                ).fetchone()
                if row is not None:
                    validate_migration_checksum(
                        item["name"], row["sha256"], item["sha256"]
                    )
                    skipped.append(item["name"])
                    continue

                sql_text = (MIGRATION_DIR / item["name"]).read_text(encoding="utf-8")
                cursor.execute(sql_text, prepare=False)
                cursor.execute(
                    """
                    INSERT INTO vida_core.vida_schema_migration
                        (migration_name, sha256)
                    VALUES (%s, %s)
                    """,
                    (item["name"], item["sha256"]),
                )
                applied.append(item["name"])
        connection.commit()

    return {
        "status": "PASS",
        "backend": "postgres",
        "applied": applied,
        "already_applied": skipped,
        "migration_count": len(plan),
    }


def postgres_health() -> dict[str, Any]:
    if settings.persistence_backend != "postgres":
        return {
            "state": "NOT_SELECTED",
            "configured": False,
            "database_url_configured": bool(settings.database_url),
        }
    if not settings.database_url:
        return {
            "state": "MISCONFIGURED",
            "configured": True,
            "database_url_configured": False,
        }
    try:
        with connect_postgres() as connection:
            with connection.cursor() as cursor:
                row = cursor.execute(
                    """
                    SELECT current_database() AS database_name,
                           current_setting('server_version_num') AS server_version_num
                    """
                ).fetchone()
                migration_count = cursor.execute(
                    """
                    SELECT COUNT(*) AS count
                    FROM information_schema.tables
                    WHERE table_schema = 'vida_core'
                      AND table_name = 'vida_schema_migration'
                    """
                ).fetchone()["count"]
        return {
            "state": "READY",
            "configured": True,
            "database_url_configured": True,
            "database_name": row["database_name"],
            "server_version_num": row["server_version_num"],
            "migration_table_present": bool(migration_count),
        }
    except Exception as exc:
        return {
            "state": "UNAVAILABLE",
            "configured": True,
            "database_url_configured": True,
            "error_type": type(exc).__name__,
        }
