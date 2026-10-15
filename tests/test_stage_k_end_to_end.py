from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.platform.catalog_search import InverterSearchRequest, ModuleSearchRequest
from app.platform.compatibility import (
    CatalogSelector,
    DesignConditions,
    InverterSelector,
    ModuleInverterCompatibilityRequest,
    ModuleSelector,
)
from app.platform.datasheets import ImportBatchSpec
from app.platform.integrations import IncomingRequestPayload
from app.platform.loads import LoadProfileGenerateRequest, ProfilePeriod
from app.platform.market import MarketSnapshot
from app.platform.site_intelligence import SiteIntelligenceRequest
from app.services import (
    catalog_search,
    compatibility_service,
    equipment_catalog,
    equipment_ingestion,
    integration_service,
    integration_storage,
    load_catalog,
    load_profile,
    market_daily,
    market_storage,
    pvsyst_catalog,
    site_intelligence,
)
from app.services.catalog_population import generic_load_records, official_seed_records


def _canonical(payload: dict) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _seed_catalogs(root):
    equipment_db = root / "equipment.sqlite3"
    load_db = root / "loads.sqlite3"
    equipment = official_seed_records()
    equipment_catalog.insert_revisions_bulk(equipment_db, equipment)
    pump = next(
        item
        for item in generic_load_records()
        if item.device_name == "Centrifugal Pump 15 kW 3-Phase"
    )
    load_catalog.insert_revision(load_db, pump)
    module = next(x for x in equipment if x.equipment_type == "PV_MODULE")
    inverter = next(
        x
        for x in equipment
        if x.equipment_type == "INVERTER" and x.manufacturer == "Sungrow"
    )
    return equipment_db, load_db, pump, module, inverter


def _ready_payload(request_id, correlation_id, pump, inverter):
    return {
        "source_request_id": request_id,
        "correlation_id": correlation_id,
        "customer": {"full_name": "Stage K Customer"},
        "site": {
            "latitude_deg": 35.7,
            "longitude_deg": 51.4,
            "site_type": "ROOFTOP",
        },
        "loads": [{
            "load_catalog_id": pump.load_id,
            "load_catalog_revision": pump.revision,
            "count": 2,
        }],
        "bill": None,
        "requirements": {
            "project_type": "ROOFTOP",
            "intent": "TARGET_CAPACITY",
        },
        "equipment_preferences": [{
            "kind": "INVERTER",
            "catalog_id": inverter.catalog_id,
            "revision": inverter.revision,
        }],
        "attachments": [],
    }


def _compatibility(equipment_db, module_id, module_revision, inverter_id, inverter_revision):
    return compatibility_service.module_inverter_compatibility(
        equipment_db,
        ModuleInverterCompatibilityRequest(
            module=ModuleSelector(
                catalog=CatalogSelector(
                    catalog_id=module_id,
                    revision=module_revision,
                )
            ),
            inverter=InverterSelector(
                catalog=CatalogSelector(
                    catalog_id=inverter_id,
                    revision=inverter_revision,
                )
            ),
            design_conditions=DesignConditions(
                design_cell_temperature_min_c=25,
                design_cell_temperature_max_c=25,
                source_type="USER_INPUT",
                source_reference="Stage K deterministic 25 C condition",
                confidence="HIGH",
            ),
        ),
    )


def test_e2e_solarsanj_project_load_site_catalog_compatibility(tmp_path):
    equipment_db, load_db, pump, _, inverter = _seed_catalogs(tmp_path)
    integration_db = tmp_path / "integrations.sqlite3"
    payload_dict = _ready_payload(
        "stage-k-solar-1", "stage-k-e2e-solar", pump, inverter
    )
    payload = IncomingRequestPayload.model_validate(payload_dict)

    receipt = integration_service.receive_request(
        integration_db,
        source="SOLARSANJ",
        payload=payload,
        raw_body=_canonical(payload_dict),
    )
    draft = integration_service.convert_to_project_draft(
        integration_db,
        equipment_db,
        load_db,
        receipt.request.request_id,
    )
    assert draft.engineering_readiness == "READY_FOR_ENGINEERING"
    assert draft.project_id.startswith("project.")
    assert draft.loads[0].load_catalog_id == pump.load_id
    assert draft.equipment_preferences[0].catalog_id == inverter.catalog_id

    start = datetime(2026, 10, 3, tzinfo=timezone.utc)
    profile = load_profile.generate_profile(
        LoadProfileGenerateRequest(
            instances=draft.loads,
            resolution="HOURLY",
            timezone="Asia/Tehran",
            time_basis="PARTIAL",
            period=ProfilePeriod(
                start=start,
                end=start + timedelta(hours=24),
            ),
        )
    )
    assert len(profile.points) == 24
    assert profile.total_energy_kwh > 0
    assert profile.peak_kw > 0

    site = site_intelligence.build_site_intelligence(
        SiteIntelligenceRequest(
            site_id="site.stage-k-solarsanj",
            project_id=draft.project_id,
            latitude_deg=draft.site.latitude_deg,
            longitude_deg=draft.site.longitude_deg,
            site_type=draft.site.site_type or "ROOFTOP",
            source_type="USER_INPUT",
            source="Stage K SolarSanj draft",
            confidence=1.0,
        )
    )
    assert site.project_id == draft.project_id
    assert site.latitude_deg == 35.7
    assert "SITE_DATA_INCOMPLETE" in site.warnings

    modules = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(query="Jinko 620 W")
    )
    inverters = catalog_search.search_inverters(
        equipment_db, InverterSearchRequest(query="Sungrow 50 kW")
    )
    assert modules.total == 1
    assert inverters.total == 1

    module_pin = catalog_search.pin_selection(
        equipment_db,
        load_db,
        kind="PV_MODULE",
        catalog_id=modules.items[0].catalog_id,
        revision=modules.items[0].revision,
    )
    inverter_pin = catalog_search.pin_selection(
        equipment_db,
        load_db,
        kind="INVERTER",
        catalog_id=inverters.items[0].catalog_id,
        revision=inverters.items[0].revision,
    )
    result = _compatibility(
        equipment_db,
        module_pin.catalog_id,
        module_pin.revision,
        inverter_pin.catalog_id,
        inverter_pin.revision,
    )
    assert result.equipment_a.catalog_id == module_pin.catalog_id
    assert result.equipment_b.catalog_id == inverter_pin.catalog_id
    assert result.overall_status in {"PASS", "WARNING", "UNVERIFIED"}


def test_e2e_pars_lead_solarsanj_correlation_to_project(tmp_path):
    equipment_db, load_db, pump, _, inverter = _seed_catalogs(tmp_path)
    integration_db = tmp_path / "integrations.sqlite3"
    correlation = "stage-k-shared-correlation"

    pars_dict = {
        "source_request_id": "stage-k-pars-1",
        "correlation_id": correlation,
        "customer": {"company": "Stage K Company"},
        "site": {"address": "Tehran", "site_type": "UNKNOWN"},
        "loads": [],
        "bill": None,
        "requirements": {},
        "equipment_preferences": [],
        "attachments": [],
    }
    pars = integration_service.receive_request(
        integration_db,
        source="PARS_ENERGY",
        payload=IncomingRequestPayload.model_validate(pars_dict),
        raw_body=_canonical(pars_dict),
    )
    assert pars.request.engineering_readiness == "NEEDS_INFORMATION"

    solar_dict = _ready_payload(
        "stage-k-solar-correlated", correlation, pump, inverter
    )
    solar = integration_service.receive_request(
        integration_db,
        source="SOLARSANJ",
        payload=IncomingRequestPayload.model_validate(solar_dict),
        raw_body=_canonical(solar_dict),
    )
    draft = integration_service.convert_to_project_draft(
        integration_db,
        equipment_db,
        load_db,
        solar.request.request_id,
    )

    assert pars.request.correlation_id == solar.request.correlation_id == correlation
    assert draft.correlation_id == correlation
    assert draft.source == "SOLARSANJ"
    assert draft.engineering_readiness == "READY_FOR_ENGINEERING"

    inbox = integration_storage.list_requests(
        integration_db, limit=100, offset=0
    )
    correlated = [x for x in inbox.items if x.correlation_id == correlation]
    assert {x.source for x in correlated} == {"PARS_ENERGY", "SOLARSANJ"}


def test_e2e_tsetmc_daily_snapshot_history_report(tmp_path):
    db = tmp_path / "market.sqlite3"
    retrieved = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)
    row = MarketSnapshot(
        provider="TSETMC",
        instrument="stage-k-instrument",
        symbol="STAGEK",
        name="Stage K Market Instrument",
        trading_date=date(2026, 10, 3),
        open=Decimal("70000.000000000001"),
        high=Decimal("71000.000000000001"),
        low=Decimal("69000.000000000001"),
        close=Decimal("70877.123456789012"),
        last=Decimal("70999.123456789012"),
        previous_close=Decimal("70025.000000000001"),
        volume=Decimal("1630.125"),
        value=Decimal("19408874184.50"),
        trade_count=5,
        best_bid=Decimal("67000.0"),
        market_status="Closed",
        retrieved_at=retrieved,
        source="Stage K deterministic TSETMC fixture",
        raw_reference="/api/ClosingPrice/GetTradeTop/EnergyPowerTrade/69/99",
    )
    assert market_storage.insert_snapshot(db, row) == "INSERTED"

    history = market_storage.history(
        db,
        provider="TSETMC",
        instrument=row.instrument,
        requested_date=row.trading_date,
    )
    assert history.state == "CURRENT"
    assert history.latest_trading_date == row.trading_date
    assert history.items[0].close == row.close

    report = market_daily.build_report(history.items)
    assert report.trading_date == row.trading_date
    assert report.total_tracked == 1
    assert report.items[0].symbol == "STAGEK"
    assert report.items[0].data_status == "CURRENT"


def _ingest_plan(db, plan, batch_id):
    equipment_ingestion.register_dataset_source(db, plan["dataset_source"])
    equipment_ingestion.start_import_batch(
        db,
        ImportBatchSpec(
            import_batch_id=batch_id,
            dataset_source_id=plan["dataset_source"].dataset_source_id,
        ),
    )
    equipment_ingestion.ingest_record(
        db,
        import_batch_id=batch_id,
        record=plan["record"],
        source_item_reference=plan["record"].sources[0].source_reference,
        warnings=plan["warnings"],
    )
    batch = equipment_ingestion.finalize_import_batch(db, batch_id)
    assert batch["status"] == "SUCCEEDED"


def test_e2e_pvsyst_pan_ond_catalog_selector_compatibility(tmp_path):
    equipment_db = tmp_path / "equipment.sqlite3"
    load_db = tmp_path / "loads.sqlite3"

    pan = "\n".join([
        "Manufacturer=Stage K Module",
        "Model=PAN-620",
        "PNom=620",
        "Voc=50",
        "Vmp=42",
        "Isc=15",
        "Imp=14",
        "Width=1.13",
        "Height=2.28",
        "Depth=0.035",
        "Weight=32",
        "VMaxIEC=1500",
    ])
    ond = "\n".join([
        "Manufacturer=Stage K Inverter",
        "Model=OND-50",
        "PNomConv=50",
        "PMaxOUT=55",
        "PNomDC=60",
        "PMaxDC=75",
        "VMppMin=200",
        "VMPPMax=1000",
        "VAbsMax=1100",
        "INomAC=72",
        "NbInputs=4",
        "NbMPPT=2",
        "MonoTri=Tri",
    ])
    pan_plan = pvsyst_catalog.prepare_pvsyst_catalog_import_text(
        "stage-k.PAN", pan
    )
    ond_plan = pvsyst_catalog.prepare_pvsyst_catalog_import_text(
        "stage-k.OND", ond
    )
    _ingest_plan(equipment_db, pan_plan, "batch.stage-k.pan")
    _ingest_plan(equipment_db, ond_plan, "batch.stage-k.ond")

    modules = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(query="Stage K Module PAN-620")
    )
    inverters = catalog_search.search_inverters(
        equipment_db, InverterSearchRequest(query="Stage K Inverter OND-50")
    )
    assert modules.total == 1
    assert inverters.total == 1

    module_pin = catalog_search.pin_selection(
        equipment_db,
        load_db,
        kind="PV_MODULE",
        catalog_id=modules.items[0].catalog_id,
        revision=modules.items[0].revision,
    )
    inverter_pin = catalog_search.pin_selection(
        equipment_db,
        load_db,
        kind="INVERTER",
        catalog_id=inverters.items[0].catalog_id,
        revision=inverters.items[0].revision,
    )
    result = _compatibility(
        equipment_db,
        module_pin.catalog_id,
        module_pin.revision,
        inverter_pin.catalog_id,
        inverter_pin.revision,
    )
    assert result.equipment_a.catalog_id == module_pin.catalog_id
    assert result.equipment_b.catalog_id == inverter_pin.catalog_id
    assert result.overall_status == "UNVERIFIED"
    assert "UNVERIFIED_DATASHEET" in result.warnings
