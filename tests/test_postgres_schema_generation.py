from __future__ import annotations

import hashlib
import re
from pathlib import Path

from scripts import generate_postgres_schema as pg


ROOT = Path(__file__).resolve().parents[1]


def _source_tables() -> set[str]:
    names: set[str] = set()
    for name in pg.SOURCE_FILES:
        text = (pg.SQLITE_DIR / name).read_text(encoding="utf-8")
        names.update(match.group(1) for match in pg.CREATE_TABLE_RE.finditer(text))
    return names


def _source_indexes() -> set[str]:
    names: set[str] = set()
    pattern = re.compile(
        r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)",
        re.IGNORECASE,
    )
    for name in pg.SOURCE_FILES:
        text = (pg.SQLITE_DIR / name).read_text(encoding="utf-8")
        names.update(pattern.findall(text))
    return names


def _generated_tables(sql: str) -> set[str]:
    return set(
        re.findall(
            r"CREATE TABLE IF NOT EXISTS vida_core\.(\w+)",
            sql,
            flags=re.IGNORECASE,
        )
    )


def _generated_indexes(sql: str) -> set[str]:
    return set(
        re.findall(
            r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)",
            sql,
            flags=re.IGNORECASE,
        )
    )


def test_postgres_generator_is_deterministic_and_checked_in_output_matches():
    first = pg.generate()
    second = pg.generate()
    assert first == second
    assert pg.OUTPUT.read_text(encoding="utf-8") == first


def test_all_sqlite_tables_and_indexes_are_preserved():
    sql = pg.generate()
    source_tables = _source_tables()
    generated = _generated_tables(sql)
    assert len(source_tables) == 33
    assert generated == source_tables | {"vida_schema_migration"}

    source_indexes = _source_indexes()
    assert len(source_indexes) == 25
    assert _generated_indexes(sql) == source_indexes


def test_all_generated_foreign_keys_target_private_core_schema():
    sql = pg.generate()
    unqualified = re.findall(
        r"REFERENCES\s+(?!vida_core\.)(\w+)",
        sql,
        flags=re.IGNORECASE,
    )
    assert unqualified == []


def test_api_schema_is_reserved_but_has_no_exposed_tables():
    sql = pg.generate()
    assert "CREATE SCHEMA IF NOT EXISTS vida_api;" in sql
    assert "CREATE TABLE IF NOT EXISTS vida_api." not in sql
    assert "REVOKE ALL ON SCHEMA vida_api FROM PUBLIC;" in sql


def test_private_schema_and_future_objects_are_default_deny():
    sql = pg.generate()
    required = (
        "REVOKE ALL ON SCHEMA vida_core FROM PUBLIC;",
        "REVOKE ALL ON SCHEMA vida_api FROM PUBLIC;",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA vida_core REVOKE ALL ON TABLES FROM PUBLIC;",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA vida_core REVOKE ALL ON SEQUENCES FROM PUBLIC;",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA vida_core REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA vida_api REVOKE ALL ON TABLES FROM PUBLIC;",
        "REVOKE ALL ON ALL TABLES IN SCHEMA vida_core FROM PUBLIC;",
        "REVOKE ALL ON ALL TABLES IN SCHEMA vida_api FROM PUBLIC;",
    )
    for statement in required:
        assert statement in sql
    assert "GRANT " not in sql.upper()


def test_supabase_api_roles_are_revoked_when_present():
    sql = pg.generate()
    assert "rolname = 'anon'" in sql
    assert "rolname = 'authenticated'" in sql
    for role in ("anon", "authenticated"):
        assert f"REVOKE ALL ON SCHEMA vida_core FROM {role}" in sql
        assert f"REVOKE ALL ON SCHEMA vida_api FROM {role}" in sql
        assert f"REVOKE ALL ON ALL TABLES IN SCHEMA vida_core FROM {role}" in sql


def test_migration_records_exact_sqlite_source_bundle_provenance():
    blobs = [
        (pg.SQLITE_DIR / name).read_text(encoding="utf-8")
        for name in pg.SOURCE_FILES
    ]
    expected = hashlib.sha256("\n".join(blobs).encode("utf-8")).hexdigest()
    sql = pg.generate()
    assert f"SQLite source bundle SHA-256: {expected}" in sql
    assert pg.MIGRATION_NAME == pg.OUTPUT.name
    assert "Migration filename immutability is enforced by app/postgres.py" in sql


def test_high_value_type_mappings_are_explicit():
    sql = pg.generate()
    expected_fragments = (
        "trading_date date NOT NULL",
        "retrieved_at timestamptz",
        "snapshot_json jsonb NOT NULL",
        "canonical_payload_json jsonb NOT NULL",
        "bifacial boolean",
        "can_supported boolean",
        "needs_review boolean",
        "close numeric(38,12)",
        "value numeric(38,12)",
    )
    for fragment in expected_fragments:
        assert fragment in sql
