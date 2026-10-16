from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.equipment import (
    BatteryCatalogRecord, EquipmentProvenance,
    InverterCatalogRecord, PVModuleCatalogRecord,
)
from app.services.equipment_catalog import (
    catalog_status, get_equipment, insert_revision,
    resolve_exact, search_equipment, stable_catalog_id,
)


def verified_source(source_id='datasheet'):
    return EquipmentProvenance(
        source_id=source_id,
        source_type='MANUFACTURER_DATASHEET',
        source_reference='https://manufacturer.example/spec.pdf',
        document_hash='sha256:0123456789abcdef',
        document_revision='R1',
        verification_status='VERIFIED',
        last_verified=datetime(2026, 10, 2, tzinfo=timezone.utc),
        confidence='HIGH',
    )


def module_record(revision=1, pmax=620):
    return PVModuleCatalogRecord(
        catalog_id='module.acme.x620', revision=revision,
        manufacturer='ACME Solar', series='X', model='X-620',
        lifecycle_status='ACTIVE', verification_status='VERIFIED',
        last_verified=datetime(2026, 10, 2, tzinfo=timezone.utc),
        confidence='HIGH', sources=[verified_source()],
        technology='Mono', cell_type='n-type', pmax_w=pmax,
        voc_v=52.1, vmp_v=43.5, isc_a=15.1, imp_a=14.25,
        efficiency_fraction=.23, pmax_temp_coeff_per_c=-.0029,
        voc_temp_coeff_per_c=-.0024, isc_temp_coeff_per_c=.00045,
        noct_c=45, max_system_voltage_v=1500, max_fuse_a=30,
        width_m=1.134, height_m=2.382, weight_kg=32.5,
        cell_count=132, connector='MC4-compatible', bifacial=True,
        bifaciality_fraction=.8, warranty_years=30,
        certifications=['IEC 61215', 'IEC 61730'],
    )


def test_catalog_revision_search_resolve_and_no_overwrite(tmp_path):
    db = tmp_path / 'equipment.sqlite3'
    inserted = insert_revision(db, module_record())
    assert inserted['pmax_w'] == 620
    assert catalog_status(db)['counts_by_type'] == {'PV_MODULE': 1}

    found = search_equipment(db, query='x-620')
    assert len(found) == 1
    assert found[0]['verification_status'] == 'VERIFIED'
    exact = resolve_exact(
        db, equipment_type='PV_MODULE',
        manufacturer='  acme   SOLAR ', model='X-620',
    )
    assert exact['catalog_id'] == 'module.acme.x620'
    assert exact['sources'][0]['document_revision'] == 'R1'

    with pytest.raises(ValueError, match='already exists'):
        insert_revision(db, module_record())

    insert_revision(db, module_record(revision=2, pmax=625))
    latest = get_equipment(db, 'module.acme.x620')
    assert latest['revision'] == 2 and latest['pmax_w'] == 625
    assert search_equipment(db, manufacturer='ACME Solar')[0]['revision'] == 2
def test_catalog_supports_inverter_and_battery_typed_specs(tmp_path):
    db = tmp_path / 'equipment.sqlite3'
    inv = InverterCatalogRecord(
        catalog_id='inv.acme.h100', revision=1,
        manufacturer='ACME Power', model='H100',
        sources=[verified_source('inv-sheet')],
        inverter_type='HYBRID', rated_ac_power_kw=100,
        max_dc_voltage_v=1100, startup_voltage_v=200,
        mppt_min_voltage_v=180, mppt_max_voltage_v=1000,
        full_power_mppt_min_voltage_v=250, full_power_mppt_max_voltage_v=850,
        mppt_count=10, inputs_per_mppt=2, input_count=20,
        max_current_per_mppt_a=30, max_isc_per_mppt_a=40,
        rated_ac_current_a=145, ac_voltage_v=400, ac_phase='THREE_PHASE', frequency_hz=50,
        efficiency_fraction=.985, battery_voltage_min_v=500, battery_voltage_max_v=900,
        charge_current_max_a=100, discharge_current_max_a=120,
        battery_charge_power_max_kw=80, battery_discharge_power_max_kw=100,
        surge_power_kw=120, surge_apparent_power_kva=150, surge_duration_s=5,
        can_supported=True, rs485_supported=True, modbus_supported=True,
        supported_battery_chemistries=['LiFePO4'],
        approved_batteries=['ACME Storage LFP-100'],
    )
    battery = BatteryCatalogRecord(
        catalog_id='bat.acme.lfp100', revision=1,
        manufacturer='ACME Storage', model='LFP-100',
        sources=[verified_source('bat-sheet')],
        chemistry='LFP', vmin_v=600, vnom_v=700, vmax_v=800,
        nominal_energy_kwh=100, usable_energy_kwh=90, capacity_ah=150,
        charge_current_max_a=90, discharge_current_max_a=110,
        continuous_power_kw=50, peak_power_kw=75, charge_power_max_kw=45,
        peak_duration_s=10, charge_c_rate=.6, discharge_c_rate=.8,
        dod_fraction=.9, soc_min_fraction=.1, soc_max_fraction=1,
        round_trip_efficiency=.95, series_limit=1, parallel_limit=8,
        bms='Integrated', can_supported=True, rs485_supported=True,
        modbus_supported=True, protocol_version='fixture-v1',
        compatible_inverters=['inv.acme.h100'],
        incompatible_inverters=['inv.example.unsupported'],
    )
    insert_revision(db, inv)
    insert_revision(db, battery)
    assert catalog_status(db)['record_count'] == 2
    resolved_inv = resolve_exact(
        db, equipment_type='INVERTER',
        manufacturer='ACME Power', model='H100',
    )
    assert resolved_inv['mppt_count'] == 10
    assert resolved_inv['input_count'] == 20
    assert resolved_inv['surge_apparent_power_kva'] == 150
    assert resolved_inv['approved_batteries'] == ['ACME Storage LFP-100']
    resolved_battery = get_equipment(db, 'bat.acme.lfp100')
    assert resolved_battery['compatible_inverters'] == ['inv.acme.h100']
    assert resolved_battery['incompatible_inverters'] == ['inv.example.unsupported']
    assert resolved_battery['charge_current_max_a'] == 90
def test_catalog_validation_and_stable_identity():
    with pytest.raises(ValidationError, match='last_verified'):
        EquipmentProvenance(
            source_id='bad', source_type='CEC', source_reference='CEC',
            verification_status='VERIFIED',
        )
    with pytest.raises(ValidationError, match='Usable energy'):
        BatteryCatalogRecord(
            catalog_id='bad.battery', revision=1,
            manufacturer='A', model='B', sources=[verified_source()],
            nominal_energy_kwh=10, usable_energy_kwh=11,
        )
    first = stable_catalog_id('PV_MODULE', ' ACME  Solar ', 'X-620')
    second = stable_catalog_id('PV_MODULE', 'acme solar', 'X-620')
    assert first == second


def test_search_uses_literal_wildcards_not_sql_pattern_injection(tmp_path):
    db = tmp_path / 'equipment.sqlite3'
    insert_revision(db, module_record())
    assert search_equipment(db, query='%') == []
    assert search_equipment(db, query='_') == []
    with pytest.raises(ValueError, match='between 1 and 100'):
        search_equipment(db, limit=101)
