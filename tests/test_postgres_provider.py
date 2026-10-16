from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import postgres
from app.services import postgres_common
from scripts.apply_postgres_schema import inspect_schema


def test_postgres_connect_is_fail_closed_when_backend_not_selected(monkeypatch):
    monkeypatch.setattr(
        postgres,
        "settings",
        SimpleNamespace(persistence_backend="sqlite", database_url=""),
    )
    with pytest.raises(RuntimeError, match="POSTGRES_BACKEND_NOT_SELECTED"):
        postgres.connect_postgres()


def test_postgres_connect_requires_database_url(monkeypatch):
    monkeypatch.setattr(
        postgres,
        "settings",
        SimpleNamespace(persistence_backend="postgres", database_url=""),
    )
    with pytest.raises(RuntimeError, match="POSTGRES_DATABASE_URL_MISSING"):
        postgres.connect_postgres()


def test_compatibility_shim_delegates_to_canonical_provider(monkeypatch):
    calls = []

    def fake_connect_postgres(*, autocommit=False):
        calls.append(autocommit)
        return object()

    monkeypatch.setattr(postgres, "connect_postgres", fake_connect_postgres)
    result = postgres_common.connect(autocommit=True)
    assert result is not None
    assert calls == [True]


class FakeCursor:
    def __init__(self, existing_sha: str | None = None):
        self.existing_sha = existing_sha
        self.executions: list[tuple[str, object, dict]] = []
        self.last_sql = ""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=None, **kwargs):
        self.last_sql = str(sql)
        self.executions.append((str(sql), params, kwargs))
        return self

    def fetchone(self):
        if "SELECT sha256" in self.last_sql:
            if self.existing_sha is None:
                return None
            return {"sha256": self.existing_sha}
        return None


class FakeConnection:
    def __init__(self, existing_sha: str | None = None):
        self.cursor_instance = FakeCursor(existing_sha)
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def cursor(self):
        return self.cursor_instance

    def commit(self):
        self.committed = True


def test_apply_migrations_records_first_immutable_file(monkeypatch):
    fake = FakeConnection(existing_sha=None)
    monkeypatch.setattr(postgres, "connect_postgres", lambda: fake)

    result = postgres.apply_migrations()
    plan = postgres.migration_plan()

    assert result["status"] == "PASS"
    assert result["applied"] == [plan[0]["name"]]
    assert result["already_applied"] == []
    assert fake.committed is True

    executed_sql = [entry[0] for entry in fake.cursor_instance.executions]
    assert any("CREATE SCHEMA IF NOT EXISTS vida_core" in sql for sql in executed_sql)
    assert any("INSERT INTO vida_core.vida_schema_migration" in sql for sql in executed_sql)


def test_apply_migrations_is_idempotent_for_same_file_hash(monkeypatch):
    plan = postgres.migration_plan()
    fake = FakeConnection(existing_sha=plan[0]["sha256"])
    monkeypatch.setattr(postgres, "connect_postgres", lambda: fake)

    result = postgres.apply_migrations()

    assert result["applied"] == []
    assert result["already_applied"] == [plan[0]["name"]]
    assert fake.committed is True
    executed_sql = [entry[0] for entry in fake.cursor_instance.executions]
    assert not any("-- GENERATED FILE." in sql for sql in executed_sql)


def test_schema_inspection_is_offline_and_security_aware():
    result = inspect_schema()
    assert result["core_table_count"] == 34
    assert result["api_table_count"] == 0
    assert result["index_count"] == 25
    assert result["migration_drift_guard"] is True
    assert result["private_core"] is True
    assert result["reserved_api_default_deny"] is True
    assert len(result["file_sha256"]) == 64
    assert len(result["sqlite_source_bundle_sha256"]) == 64
