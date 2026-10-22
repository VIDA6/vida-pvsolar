"""Guard the API cutover: PostgreSQL must not be advertised as ready early.

These checks are deliberately local and never connect to production.
"""
import pytest
from dataclasses import replace

from app import persistence
from app.services import integration_storage


def test_postgres_is_not_marked_runtime_ready(monkeypatch):
    monkeypatch.setattr(
        persistence,
        "settings",
        replace(
            persistence.settings,
            persistence_backend="postgres",
            database_url="postgresql://test:test@127.0.0.1:1/vida_test",
        ),
    )
    status = persistence.persistence_status()
    assert status.configured_backend == "postgres"
    assert status.runtime_ready is False
    assert status.durable_production_ready is False


def test_sqlite_integration_api_fails_closed_when_postgres_selected(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        persistence,
        "settings",
        replace(
            persistence.settings,
            persistence_backend="postgres",
            database_url="postgresql://test:test@127.0.0.1:1/vida_test",
        ),
    )
    with pytest.raises(RuntimeError, match="PERSISTENCE_BACKEND_NOT_READY"):
        integration_storage.initialize_store(tmp_path / "isolated.sqlite")


def test_postgres_gateway_does_not_claim_api_parity():
    gateway = integration_storage.postgres_backend()
    assert gateway.spec.name == "integration_request"
    assert not hasattr(gateway, "save_project_draft")
