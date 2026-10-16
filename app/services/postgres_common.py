"""Compatibility shim for the canonical PostgreSQL provider in app.postgres.

New code should import app.postgres directly. This module exists only to preserve
internal references created during the RC2 hardening work without maintaining a
second PostgreSQL implementation.
"""
from __future__ import annotations

from pathlib import Path

from .. import postgres


def database_url() -> str:
    return postgres._require_postgres_configuration()


def connect(*, autocommit: bool = False):
    return postgres.connect_postgres(autocommit=autocommit)


def schema_sql(path: str | Path | None = None) -> str:
    source = (
        Path(path)
        if path is not None
        else postgres.MIGRATION_DIR / "001_vida_core_generated.sql"
    )
    return source.read_text(encoding="utf-8")


def bootstrap_schema(*, path: str | Path | None = None) -> dict[str, object]:
    if path is not None:
        expected = postgres.MIGRATION_DIR / Path(path).name
        if Path(path).resolve() != expected.resolve():
            raise ValueError(
                "POSTGRES_MIGRATION_PATH_NOT_CANONICAL:"
                f"{Path(path).name}"
            )
    result = postgres.apply_migrations()
    return {
        "state": "READY",
        "migration_count": result["migration_count"],
        "applied": result["applied"],
        "already_applied": result["already_applied"],
    }


def healthcheck() -> dict[str, object]:
    return postgres.postgres_health()
