"""Tests for the opt-in engineering Postgres gateways.

Integration write/read tests must run against an isolated staging database.
"""
import pytest

from app.services.engineering_postgres_repository import EngineeringRepository, TABLES


@pytest.mark.parametrize("domain,table,pk", [
    ("equipment", "equipment_record", ("catalog_id", "revision")),
    ("loads", "load_catalog", ("load_id", "revision")),
    ("bills", "bill_record", ("bill_id",)),
    ("integrations", "integration_request", ("request_id",)),
    ("projects", "integration_project_draft", ("project_id",)),
    ("market", "market_daily_snapshot", ("provider", "instrument", "trading_date")),
])
def test_domain_maps_to_verified_schema(domain, table, pk):
    assert TABLES[domain].name == table
    assert EngineeringRepository(domain).spec.primary_key == pk


def test_unknown_domain_is_rejected():
    with pytest.raises(ValueError, match="UNKNOWN_ENGINEERING_DOMAIN"):
        EngineeringRepository("vida_billing")


def test_insert_requires_full_primary_key_without_database_connection():
    with pytest.raises(ValueError, match="MISSING_REQUIRED_PRIMARY_KEY"):
        EngineeringRepository("equipment").insert({"catalog_id": "x"})


@pytest.mark.parametrize("key", [{"project_id": "p", "extra": "bad"}, {}])
def test_get_rejects_wrong_key_before_database_connection(key):
    with pytest.raises(ValueError, match="INVALID_ENGINEERING_PRIMARY_KEY"):
        EngineeringRepository("projects").get(**key)


@pytest.mark.parametrize("limit,offset", [(0, 0), (501, 0), (1, -1)])
def test_list_rejects_invalid_pagination_before_database_connection(limit, offset):
    with pytest.raises(ValueError, match="INVALID_ENGINEERING_PAGINATION"):
        EngineeringRepository("projects").list(limit=limit, offset=offset)


@pytest.mark.parametrize("domain", ["equipment", "loads", "bills", "integrations", "projects", "market"])
def test_update_rejects_missing_key(domain):
    with pytest.raises(ValueError, match="INVALID_ENGINEERING_PRIMARY_KEY"):
        EngineeringRepository(domain).update({}, {"source": "x"})


def test_update_rejects_primary_key_changes():
    with pytest.raises(ValueError, match="INVALID_ENGINEERING_UPDATE"):
        EngineeringRepository("projects").update({"project_id": "p"}, {"project_id": "q"})


def test_update_rejects_empty_changes():
    with pytest.raises(ValueError, match="INVALID_ENGINEERING_UPDATE"):
        EngineeringRepository("projects").update({"project_id": "p"}, {})
