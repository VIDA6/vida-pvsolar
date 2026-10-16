from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app import persistence
from app.services import sqlite_common


client = TestClient(app)


def test_default_persistence_backend_is_sqlite(monkeypatch):
    monkeypatch.delenv("VIDA_PERSISTENCE_BACKEND", raising=False)
    monkeypatch.delenv("VIDA_DATABASE_URL", raising=False)
    configured = Settings()
    assert configured.persistence_backend == "sqlite"
    assert configured.database_url == ""


def test_postgres_configuration_requires_database_url(monkeypatch):
    monkeypatch.setenv("VIDA_PERSISTENCE_BACKEND", "postgres")
    monkeypatch.delenv("VIDA_DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="VIDA_DATABASE_URL"):
        Settings()


def test_database_url_rejects_non_postgresql_scheme(monkeypatch):
    monkeypatch.setenv("VIDA_PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("VIDA_DATABASE_URL", "sqlite:///wrong")
    with pytest.raises(ValueError, match="PostgreSQL URL"):
        Settings()


def test_sqlite_common_is_fail_closed_when_postgres_selected(monkeypatch, tmp_path):
    monkeypatch.setattr(
        persistence,
        "settings",
        SimpleNamespace(persistence_backend="postgres", database_url="postgresql://example/db"),
    )
    with pytest.raises(RuntimeError, match="PERSISTENCE_BACKEND_NOT_READY"):
        sqlite_common.connect(tmp_path / "must-not-exist.sqlite3")
    assert not (tmp_path / "must-not-exist.sqlite3").exists()


def test_persistence_status_is_explicit_about_local_sqlite_not_production_ready(monkeypatch):
    monkeypatch.setattr(
        persistence,
        "settings",
        SimpleNamespace(persistence_backend="sqlite", database_url=""),
    )
    status = persistence.persistence_status()
    assert status.configured_backend == "sqlite"
    assert status.runtime_state == "LOCAL_SQLITE_ACTIVE"
    assert status.durable_production_ready is False
    assert set(status.sqlite_domains) == {
        "equipment", "loads", "bills", "integrations", "market"
    }


def test_health_exposes_persistence_boundary():
    payload = client.get("/health").json()
    assert payload["persistence"]["configured_backend"] == "sqlite"
    assert payload["persistence"]["durable_production_ready"] is False


def test_all_runtime_sqlite_stores_use_shared_connector():
    root = Path(__file__).resolve().parents[1]
    for rel in (
        "app/services/equipment_ingestion.py",
        "app/services/integration_storage.py",
        "app/services/market_storage.py",
        "app/services/bill_storage.py",
        "app/services/equipment_catalog.py",
        "app/services/load_catalog.py",
    ):
        text = (root / rel).read_text(encoding="utf-8")
        assert "sqlite_common" in text, rel
    direct = []
    for rel in (
        "app/services/equipment_ingestion.py",
        "app/services/integration_storage.py",
        "app/services/market_storage.py",
    ):
        text = (root / rel).read_text(encoding="utf-8")
        if "def _connect(" in text:
            direct.append(rel)
    assert direct == []


def test_readiness_allows_local_sqlite_when_durability_not_required(monkeypatch):
    from types import SimpleNamespace
    from app import persistence

    monkeypatch.setattr(
        persistence,
        "settings",
        SimpleNamespace(
            persistence_backend="sqlite",
            database_url="",
            require_durable_persistence=False,
        ),
    )
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["persistence"]["runtime_ready"] is True


def test_readiness_fails_closed_when_durable_persistence_is_required(monkeypatch):
    from types import SimpleNamespace
    from app import persistence

    monkeypatch.setattr(
        persistence,
        "settings",
        SimpleNamespace(
            persistence_backend="sqlite",
            database_url="",
            require_durable_persistence=True,
        ),
    )
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["ok"] is False
    assert response.json()["persistence"]["durability_required"] is True
    assert response.json()["persistence"]["durable_production_ready"] is False


def test_mcp_backend_status_exposes_persistence_boundary():
    from app.mcp_server import get_backend_status

    payload = get_backend_status()
    assert payload["persistence"]["configured_backend"] == "sqlite"
    assert payload["persistence"]["durable_production_ready"] is False
