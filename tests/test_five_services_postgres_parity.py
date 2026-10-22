"""Check five services expose actual PostgreSQL repositories.

This is a gateway test, not SQLite/PostgreSQL API parity certification.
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


@pytest.mark.parametrize("store,domain", [
    (equipment_catalog, "equipment"),
    (load_catalog, "loads"),
    (bill_storage, "bills"),
    (integration_storage, "integrations"),
    (market_storage, "market"),
])
def test_postgres_gateway_is_real_repository(store, domain):
    from app.services.engineering_postgres_repository import EngineeringRepository

    gateway = store.postgres_backend()
    assert isinstance(gateway, EngineeringRepository)
    assert gateway.spec == EngineeringRepository(domain).spec
