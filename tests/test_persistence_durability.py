from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.platform.equipment import EquipmentProvenance, PVModuleCatalogRecord
from app.platform.integrations import (
    IncomingRequest,
    IncomingRequestPayload,
    IntegrationCustomer,
    IntegrationSite,
)
from app.services import (
    bill_storage,
    equipment_catalog,
    integration_storage,
    load_catalog,
    market_storage,
)
from tests.bill_fixtures import make_analysis
from tests.test_tsetmc_market import sample_snapshots


def test_equipment_survives_schema_reinitialization(tmp_path):
    db = tmp_path / "equipment.sqlite3"
    record = PVModuleCatalogRecord(
        catalog_id="module.restart.demo",
        revision=1,
        manufacturer="Restart Solar",
        model="R-500",
        pmax_w=500,
        sources=[
            EquipmentProvenance(
                source_id="restart-fixture",
                source_type="USER_SUPPLIED",
                source_reference="persistence durability test",
            )
        ],
    )
    equipment_catalog.insert_revision(db, record)
    equipment_catalog.initialize_catalog(db)
    equipment_catalog.initialize_catalog(db)
    restored = equipment_catalog.get_equipment(db, record.catalog_id, 1)
    assert restored is not None
    assert restored["catalog_id"] == record.catalog_id
    assert restored["pmax_w"] == 500


def test_bill_survives_schema_reinitialization(tmp_path):
    db = tmp_path / "bills.sqlite3"
    analysis = make_analysis()
    bill_storage.persist_analysis(db, analysis)
    bill_storage.initialize_store(db)
    bill_storage.initialize_store(db)
    restored = bill_storage.get_bill(db, analysis.bill.bill_id)
    assert restored is not None
    assert restored.bill_id == analysis.bill.bill_id
    assert restored.consumption_kwh == analysis.bill.consumption_kwh


def test_integration_request_survives_schema_reinitialization(tmp_path):
    db = tmp_path / "integrations.sqlite3"
    payload = IncomingRequestPayload(
        source_request_id="restart-request-1",
        customer=IntegrationCustomer(customer_id="customer.restart"),
        site=IntegrationSite(address="Tehran"),
        requirements={},
    )
    canonical = json.dumps(
        payload.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    request = IncomingRequest(
        request_id="request.restart.1",
        source="SOLARSANJ",
        **payload.model_dump(),
        status="VALIDATED",
        engineering_readiness="NEEDS_INFORMATION",
        blockers=["LOADS_OR_BILL_REQUIRED", "REQUIREMENTS_MISSING"],
        received_at=datetime.now(timezone.utc),
        raw_payload_hash=digest,
        payload_hash=digest,
    )
    integration_storage.insert_request(db, request, canonical)
    integration_storage.initialize_store(db)
    integration_storage.initialize_store(db)
    restored = integration_storage.get_by_source_request(
        db, "SOLARSANJ", payload.source_request_id
    )
    assert restored is not None
    assert restored.request_id == request.request_id
    assert restored.payload_hash == digest


def test_market_history_survives_schema_reinitialization(tmp_path):
    db = tmp_path / "market.sqlite3"
    snapshot = sample_snapshots()[0]
    assert market_storage.insert_snapshot(db, snapshot) == "INSERTED"
    market_storage.initialize_store(db)
    market_storage.initialize_store(db)
    restored = market_storage.history(
        db,
        provider=snapshot.provider,
        instrument=snapshot.instrument,
        requested_date=snapshot.trading_date,
    )
    assert restored.items
    assert restored.items[0].close == snapshot.close


def test_store_initializers_are_idempotent(tmp_path):
    equipment_db = tmp_path / "equipment.sqlite3"
    load_db = tmp_path / "loads.sqlite3"
    bill_db = tmp_path / "bills.sqlite3"
    integration_db = tmp_path / "integrations.sqlite3"
    market_db = tmp_path / "market.sqlite3"

    for _ in range(2):
        equipment_catalog.initialize_catalog(equipment_db)
        load_catalog.initialize_catalog(load_db)
        bill_storage.initialize_store(bill_db)
        integration_storage.initialize_store(integration_db)
        market_storage.initialize_store(market_db)

    assert equipment_catalog.catalog_status(equipment_db)["record_count"] == 0
    assert load_catalog.catalog_status(load_db)["record_count"] == 0
    assert bill_storage.store_status(bill_db)["bill_count"] == 0
    assert integration_storage.list_requests(integration_db).total == 0
    assert market_storage.store_status(market_db)["snapshot_count"] == 0
