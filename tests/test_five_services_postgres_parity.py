"""RED-stage parity guard: all five engineering stores must support PostgreSQL.

Do not merge until each service has a real PostgreSQL implementation and
these checks pass against a disposable database in CI.
"""
import pytest

from app.services import (
    equipment_catalog,
    load_catalog,
    bill_storage,
    integration_storage,
    market_storage,
)

STORES = [
    equipment_catalog,
    load_catalog,
    bill_storage,
    integration_storage,
    market_storage,
]


@pytest.mark.parametrize("store", STORES, ids=lambda module: module.__name__.split(".")[-1])
def test_engineering_store_has_postgres_backend_dispatch(store):
    """A SQLite-only module must never be reported as production ready."""
    assert callable(getattr(store, "postgres_backend", None)), (
        f"{store.__name__} has no PostgreSQL backend implementation"
    )
