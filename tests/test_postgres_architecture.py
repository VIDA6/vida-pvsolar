from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import postgres
from scripts.generate_postgres_schema import SOURCE_FILES, generate


ROOT = Path(__file__).resolve().parents[1]
PG_MIGRATION = ROOT / "app" / "sql" / "postgres" / "001_vida_core_generated.sql"


def _sqlite_table_names() -> set[str]:
    names: set[str] = set()
    for source in SOURCE_FILES:
        text = (ROOT / "app" / "sql" / source).read_text(encoding="utf-8")
        names.update(
            re.findall(
                r"CREATE TABLE IF NOT EXISTS\s+(\w+)",
                text,
                flags=re.IGNORECASE,
            )
        )
    return names


def _postgres_table_names(sql_text: str) -> set[str]:
    names = set(
        re.findall(
            r"CREATE TABLE IF NOT EXISTS\s+vida_core\.(\w+)",
            sql_text,
            flags=re.IGNORECASE,
        )
    )
    names.discard("vida_schema_migration")
    return names


def test_generated_postgres_migration_is_deterministic():
    assert PG_MIGRATION.read_text(encoding="utf-8") == generate()


def test_postgres_migration_covers_every_sqlite_table():
    sql_text = PG_MIGRATION.read_text(encoding="utf-8")
    assert _postgres_table_names(sql_text) == _sqlite_table_names()


def test_postgres_migration_preserves_private_schema_boundary():
    sql_text = PG_MIGRATION.read_text(encoding="utf-8")
    assert "CREATE SCHEMA IF NOT EXISTS vida_core;" in sql_text
    assert "CREATE SCHEMA IF NOT EXISTS vida_api;" in sql_text
    assert "REVOKE ALL ON SCHEMA vida_core FROM PUBLIC;" in sql_text
    assert "REVOKE ALL ON SCHEMA vida_api FROM PUBLIC;" in sql_text
    assert "rolname = 'anon'" in sql_text
    assert "rolname = 'authenticated'" in sql_text
    assert "FROM anon'" in sql_text
    assert "FROM authenticated'" in sql_text
    assert "CREATE TABLE IF NOT EXISTS public." not in sql_text


def test_postgres_migration_removes_sqlite_only_syntax():
    sql_text = PG_MIGRATION.read_text(encoding="utf-8")
    for token in ("PRAGMA", "AUTOINCREMENT", "sqlite_master"):
        assert token not in sql_text


def test_postgres_type_mapping_has_expected_safety_types():
    sql_text = PG_MIGRATION.read_text(encoding="utf-8")
    assert "certifications_json jsonb" in sql_text
    assert "canonical_payload_json jsonb" in sql_text
    assert "received_at timestamptz" in sql_text
    assert "trading_date date" in sql_text
    assert "bifacial boolean" in sql_text
    assert "motor_load boolean" in sql_text
    assert "open numeric(38,12)" in sql_text
    assert "value numeric(38,12)" in sql_text
    assert "boolean CHECK" not in sql_text


def test_migration_plan_is_sha256_grounded():
    plan = postgres.migration_plan()
    assert len(plan) >= 1
    assert plan[0]["name"] == "001_vida_core_generated.sql"
    assert re.fullmatch(r"[0-9a-f]{64}", plan[0]["sha256"])


def test_checksum_drift_is_rejected():
    postgres.validate_migration_checksum("001.sql", "same", "same")
    with pytest.raises(RuntimeError, match="POSTGRES_MIGRATION_CHECKSUM_DRIFT"):
        postgres.validate_migration_checksum("001.sql", "old", "new")


def test_postgres_connect_is_fail_closed_when_backend_not_selected(monkeypatch):
    monkeypatch.setattr(
        postgres,
        "settings",
        SimpleNamespace(persistence_backend="sqlite", database_url=""),
    )
    with pytest.raises(RuntimeError, match="POSTGRES_BACKEND_NOT_SELECTED"):
        postgres.connect_postgres()


def test_postgres_health_does_not_touch_network_when_not_selected(monkeypatch):
    monkeypatch.setattr(
        postgres,
        "settings",
        SimpleNamespace(persistence_backend="sqlite", database_url=""),
    )
    payload = postgres.postgres_health()
    assert payload["state"] == "NOT_SELECTED"
    assert payload["configured"] is False
