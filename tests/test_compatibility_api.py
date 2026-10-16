from dataclasses import replace
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app import main
from app.main import app
from app.platform.equipment import (
    EquipmentProvenance, InverterCatalogRecord, PVModuleCatalogRecord,
)
from app.services.equipment_catalog import insert_revision
from test_battery_inverter_compatibility import request as battery_request
from test_module_inverter_compatibility import request as module_request

client = TestClient(app)


def test_explicit_compatibility_endpoints_are_read_only(monkeypatch, tmp_path):
    db = tmp_path / 'compatibility.sqlite3'
    monkeypatch.setattr(
        main, 'settings', replace(main.settings, equipment_db_path=str(db))
    )

    module_payload = module_request().model_dump(mode='json')
    response = client.post(
        '/v1/compatibility/module-inverter', json=module_payload
    )
    assert response.status_code == 200
    assert response.json()['overall_status'] == 'PASS'

    battery_payload = battery_request().model_dump(mode='json')
    response = client.post(
        '/v1/compatibility/battery-inverter', json=battery_payload
    )
    assert response.status_code == 200
    assert response.json()['overall_status'] == 'PASS'

    response = client.post('/v1/compatibility/system', json={
        'module_inverter': module_payload,
        'battery_inverter': battery_payload,
    })
    assert response.status_code == 200
    assert response.json()['overall_status'] == 'PASS'
    assert response.json()['side_effects'] == 'NONE_READ_ONLY_CALCULATION'
    assert not db.exists()
def test_catalog_mode_prefers_latest_verified_revision(monkeypatch, tmp_path):
    db = tmp_path / 'catalog.sqlite3'
    monkeypatch.setattr(
        main, 'settings', replace(main.settings, equipment_db_path=str(db))
    )
    verified_at = datetime(2026, 10, 2, tzinfo=timezone.utc)
    source = EquipmentProvenance(
        source_id='fixture.official', source_type='MANUFACTURER_DATASHEET',
        source_reference='TEST FIXTURE official datasheet',
        verification_status='VERIFIED', last_verified=verified_at,
        confidence='HIGH',
    )
    insert_revision(db, PVModuleCatalogRecord(
        catalog_id='module.fixture.500', revision=1,
        manufacturer='Fixture Module', model='FM-500',
        verification_status='VERIFIED', last_verified=verified_at,
        confidence='HIGH', sources=[source],
        pmax_w=500, voc_v=50, vmp_v=42, isc_a=13, imp_a=12,
        voc_temp_coeff_per_c=-0.0028, vmp_temp_coeff_per_c=-0.0035,
    ))
    insert_revision(db, PVModuleCatalogRecord(
        catalog_id='module.fixture.500', revision=2,
        manufacturer='Fixture Module', model='FM-500',
        verification_status='UNVERIFIED', confidence='LOW',
        sources=[EquipmentProvenance(
            source_id='fixture.unverified', source_type='USER_SUPPLIED',
            source_reference='TEST FIXTURE unverified newer revision',
        )],
        pmax_w=505, voc_v=50.5, vmp_v=42, isc_a=13, imp_a=12,
        voc_temp_coeff_per_c=-0.0028, vmp_temp_coeff_per_c=-0.0035,
    ))
    insert_revision(db, InverterCatalogRecord(
        catalog_id='inverter.fixture.10', revision=1,
        manufacturer='Fixture Inverter', model='FI-10',
        verification_status='VERIFIED', last_verified=verified_at,
        confidence='HIGH', sources=[EquipmentProvenance(
            source_id='fixture.inv.official',
            source_type='MANUFACTURER_DATASHEET',
            source_reference='TEST FIXTURE inverter datasheet',
            verification_status='VERIFIED', last_verified=verified_at,
            confidence='HIGH',
        )],
        max_dc_voltage_v=1000, startup_voltage_v=150,
        mppt_min_voltage_v=200, mppt_max_voltage_v=850,
        full_power_mppt_min_voltage_v=250,
        full_power_mppt_max_voltage_v=800,
        mppt_count=2, inputs_per_mppt=2, input_count=4,
        max_current_per_mppt_a=20, max_isc_per_mppt_a=25,
        rated_ac_power_kw=10, max_dc_power_kw=15,
        efficiency_fraction=0.98,
    ))

    payload = {
        'module': {'catalog': {'catalog_id': 'module.fixture.500'}},
        'inverter': {'catalog': {'catalog_id': 'inverter.fixture.10'}},
        'design_conditions': {
            'minimum_ambient_temperature_c': -10,
            'maximum_ambient_temperature_c': 45,
            'design_cell_temperature_min_c': -10,
            'design_cell_temperature_max_c': 70,
            'altitude_m': 100,
            'source_type': 'USER_INPUT',
            'source_reference': 'TEST FIXTURE design conditions',
            'confidence': 'HIGH',
        },
        'modules_per_string': 12,
        'strings_per_mppt': [1, 1],
    }
    response = client.post('/v1/compatibility/module-inverter', json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body['overall_status'] == 'PASS'
    assert body['equipment_a']['revision'] == 1
