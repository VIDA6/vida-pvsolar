from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.catalog_search import (
    BatterySearchRequest,
    InverterSearchRequest,
)
from app.platform.equipment import (
    BatteryCatalogRecord,
    EquipmentProvenance,
    InverterCatalogRecord,
)
from app.services import catalog_search, equipment_catalog


def _verified_source(source_id: str) -> EquipmentProvenance:
    return EquipmentProvenance(
        source_id=source_id,
        source_type="MANUFACTURER_DATASHEET",
        source_reference="https://manufacturer.example/datasheet.pdf",
        document_hash="a" * 64,
        document_revision="REV-A",
        verification_status="VERIFIED",
        last_verified=datetime(2026, 10, 5, tzinfo=timezone.utc),
        confidence="HIGH",
    )


def _unverified_source(source_id: str) -> EquipmentProvenance:
    return EquipmentProvenance(
        source_id=source_id,
        source_type="USER_SUPPLIED",
        source_reference="user upload",
        verification_status="UNVERIFIED",
        confidence="LOW",
    )


def test_schema_v22_adds_inverter_dimensions_and_quality_summary(tmp_path):
    db = tmp_path / "equipment.sqlite3"
    status = equipment_catalog.initialize_catalog(db)
    assert status["schema_version"] == "2.2"
    assert status["migration_version"] == 6

    columns = {
        row["name"]
        for row in equipment_catalog._connection(db)
        .execute("PRAGMA table_info(inverter_spec)")
        .fetchall()
    }
    assert {"width_m", "height_m", "depth_m", "weight_kg"} <= columns
    assert status["quality_counts"] == []
    assert status["source_counts"] == []


def test_inverter_dimensions_and_source_quality_round_trip_through_search(tmp_path):
    db = tmp_path / "equipment.sqlite3"
    source = _verified_source("src.inv.1")
    record = InverterCatalogRecord(
        catalog_id="inv.acme.x100",
        revision=1,
        manufacturer="ACME",
        model="X100",
        catalog_status="VERIFIED",
        verification_status="VERIFIED",
        last_verified=datetime(2026, 10, 5, tzinfo=timezone.utc),
        confidence="HIGH",
        sources=[source],
        inverter_type="STRING",
        operating_mode="GRID_TIED",
        rated_ac_power_kw=100,
        max_dc_voltage_v=1100,
        startup_voltage_v=200,
        mppt_min_voltage_v=200,
        mppt_max_voltage_v=1000,
        mppt_count=10,
        input_count=20,
        max_current_per_mppt_a=30,
        max_isc_per_mppt_a=40,
        ac_voltage_v=400,
        ac_phase="THREE_PHASE",
        frequency_hz=50,
        efficiency_fraction=0.985,
        euro_efficiency_fraction=0.978,
        width_m=0.72,
        height_m=0.95,
        depth_m=0.36,
        weight_kg=82,
    )
    equipment_catalog.insert_revision(db, record)

    result = catalog_search.search_inverters(
        db,
        InverterSearchRequest(manufacturer="ACME", model="X100"),
    )
    assert result.total == 1
    item = result.items[0]
    assert item.key_specs["width_m"] == pytest.approx(0.72)
    assert item.key_specs["height_m"] == pytest.approx(0.95)
    assert item.key_specs["depth_m"] == pytest.approx(0.36)
    assert item.key_specs["weight_kg"] == pytest.approx(82)
    assert item.key_specs["startup_voltage_v"] == pytest.approx(200)
    assert item.key_specs["max_current_per_mppt_a"] == pytest.approx(30)
    assert item.verification == "VERIFIED"
    assert item.status == "VERIFIED"
    assert item.confidence == "HIGH"
    assert item.source_type == "MANUFACTURER_DATASHEET"
    assert item.source_reference.endswith("datasheet.pdf")
    assert item.source_document_hash == "a" * 64
    assert item.source_document_revision == "REV-A"
    assert item.source_confidence == "HIGH"
    assert item.source_last_verified == datetime(2026, 10, 5, tzinfo=timezone.utc)

    health = equipment_catalog.initialize_catalog(db)
    assert health["counts_by_type"] == {"INVERTER": 1}
    assert health["quality_counts"] == [
        {
            "equipment_type": "INVERTER",
            "catalog_status": "VERIFIED",
            "verification_status": "VERIFIED",
            "confidence": "HIGH",
            "n": 1,
        }
    ]
    assert health["source_counts"] == [
        {
            "equipment_type": "INVERTER",
            "source_type": "MANUFACTURER_DATASHEET",
            "n": 1,
        }
    ]


def test_battery_unknown_fields_remain_none_in_search_output(tmp_path):
    db = tmp_path / "equipment.sqlite3"
    record = BatteryCatalogRecord(
        catalog_id="bat.user.partial",
        revision=1,
        manufacturer="Example",
        model="Partial",
        catalog_status="UNVERIFIED",
        verification_status="UNVERIFIED",
        confidence="LOW",
        sources=[_unverified_source("src.bat.1")],
        chemistry="LFP",
        vnom_v=51.2,
        nominal_energy_kwh=5.12,
    )
    equipment_catalog.insert_revision(db, record)

    result = catalog_search.search_batteries(
        db,
        BatterySearchRequest(manufacturer="Example", model="Partial"),
    )
    assert result.total == 1
    specs = result.items[0].key_specs
    assert specs["nominal_voltage_v"] == pytest.approx(51.2)
    assert specs["nominal_kwh"] == pytest.approx(5.12)
    for unknown in (
        "vmin_v",
        "vmax_v",
        "capacity_ah",
        "usable_kwh",
        "continuous_current_a",
        "peak_current_a",
        "continuous_power_kw",
        "peak_power_kw",
        "charge_power_max_kw",
        "dod_fraction",
        "soc_min_fraction",
        "soc_max_fraction",
        "round_trip_efficiency",
        "cycle_life",
        "series_limit",
        "parallel_limit",
        "width_m",
        "height_m",
        "depth_m",
        "weight_kg",
    ):
        assert specs[unknown] is None
    assert result.items[0].confidence == "LOW"
    assert result.items[0].source_type == "USER_SUPPLIED"
    assert result.items[0].source_document_hash is None


def test_record_exists_is_not_equivalent_to_verified(tmp_path):
    db = tmp_path / "equipment.sqlite3"
    record = BatteryCatalogRecord(
        catalog_id="bat.user.unverified",
        revision=1,
        manufacturer="Example",
        model="Unverified",
        catalog_status="UNVERIFIED",
        verification_status="UNVERIFIED",
        confidence="LOW",
        sources=[_unverified_source("src.bat.2")],
    )
    equipment_catalog.insert_revision(db, record)

    all_rows = catalog_search.search_batteries(db, BatterySearchRequest())
    verified = catalog_search.search_batteries(
        db, BatterySearchRequest(verified_only=True)
    )
    assert all_rows.total == 1
    assert verified.total == 0
