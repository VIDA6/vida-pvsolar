from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import catalog_api
from app.main import app
from app.platform.equipment import PVModuleCatalogRecord
from app.platform.catalog_search import (
    BatterySearchRequest,
    CustomProjectSelection,
    InverterSearchRequest,
    LoadSearchRequest,
    ModuleSearchRequest,
)
from app.services import catalog_search, equipment_catalog, load_catalog
from app.services.catalog_population import (
    generic_battery_chemistry_records,
    generic_load_records,
    official_seed_records,
)


@pytest.fixture(scope="module")
def catalog_dbs(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("catalog_search")
    equipment_db = tmp_path / "equipment.sqlite3"
    load_db = tmp_path / "loads.sqlite3"
    records = official_seed_records() + generic_battery_chemistry_records()
    equipment_catalog.insert_revisions_bulk(equipment_db, records)
    base_battery = next(
        record for record in records
        if record.equipment_type == "BATTERY" and record.manufacturer == "BYD"
    )
    equipment_catalog.insert_revision(
        equipment_db,
        base_battery.model_copy(update={
            "catalog_id": "battery.pytest.powered",
            "model": "HVM-POWERED-TEST",
            "continuous_power_kw": 5.0,
        }),
    )
    for record in generic_load_records():
        load_catalog.insert_revision(load_db, record)
    with equipment_catalog._connection(equipment_db) as con:
        con.execute(
            """INSERT INTO manufacturer_alias
               (alias_norm, canonical_manufacturer, source_reference, created_at)
               VALUES (?,?,?,?)""",
            ("jinko", "JinkoSolar", "pytest alias", datetime.now(timezone.utc).isoformat()),
        )
        con.commit()
    return equipment_db, load_db


def test_module_query_power_technology_and_legacy(catalog_dbs):
    equipment_db, _ = catalog_dbs
    result = catalog_search.search_modules(
        equipment_db,
        ModuleSearchRequest(query="Jinko 620 W", technology="N-type Mono-crystalline"),
    )
    assert result.total == 1
    assert result.items[0].label == "JinkoSolar | JKM620N-66HL4M-BDV"
    assert result.items[0].status == "LEGACY_VERIFIED_SOURCE"


def test_verified_only_excludes_legacy_but_keeps_current(catalog_dbs):
    equipment_db, _ = catalog_dbs
    legacy = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(query="Jinko", verified_only=True)
    )
    current = catalog_search.search_inverters(
        equipment_db, InverterSearchRequest(query="Sungrow 50 kW", verified_only=True)
    )
    assert legacy.total == 0
    assert current.total == 1
    assert current.items[0].status == "VERIFIED"
def test_inverter_filters_phase_type_and_hybrid(catalog_dbs):
    equipment_db, _ = catalog_dbs
    current = catalog_search.search_inverters(
        equipment_db,
        InverterSearchRequest(
            manufacturer="Sungrow",
            min_ac_power_kw=49,
            max_ac_power_kw=51,
            phase="THREE_PHASE",
            inverter_type="STRING",
        ),
    )
    hybrid = catalog_search.search_inverters(
        equipment_db,
        InverterSearchRequest(query="Deye 12 kW", hybrid=True, battery_supported=True),
    )
    assert current.total == 1
    assert hybrid.total == 1
    assert hybrid.items[0].key_specs["battery_supported"] is True


def test_battery_energy_voltage_and_protocol(catalog_dbs):
    equipment_db, _ = catalog_dbs
    result = catalog_search.search_batteries(
        equipment_db,
        BatterySearchRequest(
            query="BYD HVM 10 kWh",
            voltage_class="HV",
            bms_protocol="CAN",
        ),
    )
    assert result.total == 1
    assert result.items[0].key_specs["nominal_kwh"] == pytest.approx(11.04)


def test_battery_continuous_power_range(catalog_dbs):
    equipment_db, _ = catalog_dbs
    ranged = catalog_search.search_batteries(
        equipment_db,
        BatterySearchRequest(
            min_continuous_power_kw=4.9,
            max_continuous_power_kw=5.1,
        ),
    )
    legacy_min = catalog_search.search_batteries(
        equipment_db,
        BatterySearchRequest(continuous_power=4.9),
    )
    assert ranged.total == 1
    assert ranged.items[0].catalog_id == "battery.pytest.powered"
    assert legacy_min.total >= 1


def test_load_query_and_filters(catalog_dbs):
    _, load_db = catalog_dbs
    result = catalog_search.search_loads(
        load_db,
        LoadSearchRequest(
            query="3-phase pump 15 kW",
            sector="WATER_PUMPING",
            motor_only=True,
            min_power_w=14900,
            max_power_w=15100,
        ),
    )
    assert result.total == 1
    assert result.items[0].key_specs["motor"] is True


def test_pagination_sorting_and_custom_option(catalog_dbs):
    equipment_db, _ = catalog_dbs
    result = catalog_search.search_batteries(
        equipment_db,
        BatterySearchRequest(sort_by="energy", limit=2, offset=0),
    )
    assert result.limit == 2
    assert len(result.items) == 2
    assert result.total > 2
    assert result.has_more is True
    assert result.custom_option["mode"] == "USER_DEFINED"


def test_manufacturer_alias_is_used_without_guessing(catalog_dbs):
    equipment_db, _ = catalog_dbs
    result = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(manufacturer="jinko")
    )
    assert result.total == 1
    assert result.items[0].label.startswith("JinkoSolar |")
def test_wildcards_are_literal_and_sql_injection_is_data(catalog_dbs):
    equipment_db, _ = catalog_dbs
    wild = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(query="%_")
    )
    injected = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(query="' OR 1=1 --")
    )
    assert wild.total == 0
    assert injected.total == 0


def test_detail_resolve_contains_provenance(catalog_dbs):
    equipment_db, _ = catalog_dbs
    search = catalog_search.search_inverters(
        equipment_db, InverterSearchRequest(query="Sungrow")
    )
    record = catalog_search.resolve_equipment(
        equipment_db, search.items[0].catalog_id, search.items[0].revision
    )
    assert record["sources"]
    assert record["verification_status"] == "VERIFIED"
    assert "rated_ac_power_kw" in record


def test_custom_mode_does_not_mutate_catalog(catalog_dbs):
    equipment_db, _ = catalog_dbs
    before = equipment_catalog.catalog_status(equipment_db)["record_count"]
    custom = catalog_search.validate_custom(CustomProjectSelection(
        kind="INVERTER",
        name="User inverter",
        specification={"rated_ac_power_kw": 12.0},
    ))
    after = equipment_catalog.catalog_status(equipment_db)["record_count"]
    assert custom.mode == "USER_DEFINED"
    assert before == after
def test_revision_pinning_preserves_selected_snapshot(catalog_dbs):
    equipment_db, load_db = catalog_dbs
    original = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(query="Jinko 620 W")
    ).items[0]
    rev1 = equipment_catalog.get_equipment(
        equipment_db, original.catalog_id, original.revision
    )
    model = PVModuleCatalogRecord.model_validate(rev1)
    rev2 = model.model_copy(update={
        "revision": 2,
        "superseded_revision": 1,
        "pmax_w": 630.0,
    })
    equipment_catalog.insert_revision(equipment_db, rev2)

    pin1 = catalog_search.pin_selection(
        equipment_db, load_db,
        kind="PV_MODULE", catalog_id=original.catalog_id, revision=1,
    )
    pin2 = catalog_search.pin_selection(
        equipment_db, load_db,
        kind="PV_MODULE", catalog_id=original.catalog_id, revision=2,
    )
    assert pin1.snapshot["pmax_w"] == 620.0
    assert pin2.snapshot["pmax_w"] == 630.0
    assert pin1.selected_at.tzinfo is not None


def test_load_taxonomy_cascades(catalog_dbs):
    _, load_db = catalog_dbs
    root = catalog_search.load_taxonomy(load_db)
    assert "WATER_PUMPING" in root["sectors"]
    categories = catalog_search.load_taxonomy(load_db, sector="WATER_PUMPING")
    assert "Pump" in categories["categories"]
def test_catalog_api_routes(monkeypatch, catalog_dbs):
    equipment_db, load_db = catalog_dbs
    monkeypatch.setattr(
        catalog_api,
        "settings",
        replace(
            catalog_api.settings,
            equipment_db_path=str(equipment_db),
            load_db_path=str(load_db),
        ),
    )
    client = TestClient(app)

    module = client.get(
        "/v1/catalog/modules/search",
        params={"query": "Jinko 620 W", "limit": 5},
    )
    assert module.status_code == 200
    body = module.json()
    assert body["total"] == 1
    catalog_id = body["items"][0]["catalog_id"]

    detail = client.get(f"/v1/catalog/modules/{catalog_id}", params={"revision": 1})
    assert detail.status_code == 200
    assert detail.json()["sources"]

    custom = client.post(
        "/v1/catalog/custom/validate",
        json={
            "kind": "BATTERY",
            "name": "Custom pack",
            "specification": {"nominal_energy_kwh": 10},
        },
    )
    assert custom.status_code == 200
    assert custom.json()["mode"] == "USER_DEFINED"

def test_explicit_model_status_source_and_voltage_filters(catalog_dbs):
    equipment_db, _ = catalog_dbs
    base = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(query="Jinko 620 W")
    ).items[0]
    record = catalog_search.resolve_equipment(
        equipment_db, base.catalog_id, base.revision
    )
    by_model = catalog_search.search_modules(
        equipment_db,
        ModuleSearchRequest(
            manufacturer=record["manufacturer"],
            model=record["model"],
            status=record["catalog_status"],
            source_type=record["sources"][0]["source_type"],
            min_voc=record["voc_v"] - 0.01,
            max_voc=record["voc_v"] + 0.01,
        ),
    )
    assert by_model.total == 1
    assert by_model.items[0].catalog_id == base.catalog_id
    assert by_model.items[0].kind == "PV_MODULE"


def test_load_voltage_phase_status_and_source_filters(catalog_dbs):
    _, load_db = catalog_dbs
    base = catalog_search.search_loads(
        load_db,
        LoadSearchRequest(
            sector="WATER_PUMPING",
            motor_only=True,
            limit=1,
        ),
    ).items[0]
    record = catalog_search.resolve_load(
        load_db, base.catalog_id, base.revision
    )
    result = catalog_search.search_loads(
        load_db,
        LoadSearchRequest(
            sector=record["sector"],
            phase=record["phase"],
            voltage=record["voltage_v"],
            status=record["catalog_status"],
            source_type=record["sources"][0]["source_type"],
            motor_only=True,
        ),
    )
    assert any(x.catalog_id == base.catalog_id for x in result.items)

def test_search_limit_is_hard_capped_at_100(catalog_dbs):
    equipment_db, _ = catalog_dbs
    with pytest.raises(Exception):
        ModuleSearchRequest(limit=101)
    result = catalog_search.search_modules(
        equipment_db, ModuleSearchRequest(limit=100)
    )
    assert result.limit == 100
    assert len(result.items) <= 100


def test_selection_pin_api_returns_revision_safe_snapshot(
    monkeypatch, catalog_dbs
):
    equipment_db, load_db = catalog_dbs
    monkeypatch.setattr(
        catalog_api,
        "settings",
        replace(
            catalog_api.settings,
            equipment_db_path=str(equipment_db),
            load_db_path=str(load_db),
        ),
    )
    base = catalog_search.search_inverters(
        equipment_db, InverterSearchRequest(query="Sungrow")
    ).items[0]
    client = TestClient(app)
    response = client.post(
        "/v1/catalog/selection/pin",
        json={
            "kind": "INVERTER",
            "catalog_id": base.catalog_id,
            "revision": base.revision,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["catalog_id"] == base.catalog_id
    assert body["revision"] == base.revision
    assert body["snapshot"]["sources"]
    assert body["selected_at"]
