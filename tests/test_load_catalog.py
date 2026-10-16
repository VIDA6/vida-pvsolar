from datetime import datetime, timezone

import pytest

from app.platform.loads import (
    CyclingPattern, LoadCatalogRecord, LoadParameterProvenance, LoadSource,
)
from app.services.load_catalog import (
    catalog_status, categories, get_load, insert_revision, resolve_exact,
    search_loads,
)


def source():
    verified_at = datetime(2026, 10, 2, tzinfo=timezone.utc)
    return LoadSource(
        source_id='fixture.manufacturer.motor',
        source_type='MANUFACTURER_DATASHEET',
        source_reference='TEST FIXTURE manufacturer motor datasheet',
        document='fixture-motor.pdf', page=2, revision='R1',
        confidence='HIGH', verification_status='VERIFIED',
        last_verified=verified_at,
    )


def record(revision=1, power=7500):
    src = source()
    return LoadCatalogRecord(
        load_id='load.fixture.motor.7p5kw',
        revision=revision,
        sector='INDUSTRIAL',
        category='Motor',
        subcategory='Induction Motor',
        load_type='MOTOR',
        device_name='7.5 kW induction motor',
        generic_name='Induction motor',
        manufacturer='Fixture Motor Co',
        model='FM-7P5',
        rated_power_w=7500,
        typical_power_w=power,
        min_power_w=0,
        max_power_w=8000,
        standby_power_w=0,
        voltage_v=400,
        phase='THREE_PHASE',
        frequency_hz=50,
        power_factor=0.85,
        efficiency=0.9,
        motor_load=True,
        criticality='IMPORTANT',
        interruptible_load=False,
        cycling=CyclingPattern(duty_cycle=1.0),
        operating_hours_per_day=8,
        day_operation=True,
        night_operation=False,
        starting_current_multiplier=6,
        verification_status='VERIFIED',
        confidence='HIGH',
        last_verified=src.last_verified,
        sources=[src],
        parameter_provenance=[
            LoadParameterProvenance(
                parameter_name='rated_power_w',
                source_id=src.source_id,
                raw_value='7.5 kW',
                normalized_value='7500',
                unit='W',
                page=2,
                confidence='HIGH',
                verification_status='VERIFIED',
            )
        ],
    )
def test_load_catalog_is_separate_revisioned_and_searchable(tmp_path):
    db = tmp_path / 'loads.sqlite3'
    assert catalog_status(db)['state'] == 'EMPTY_NOT_INITIALIZED'
    inserted = insert_revision(db, record())
    assert inserted['load_id'] == 'load.fixture.motor.7p5kw'
    assert inserted['motor_load'] is True
    assert inserted['sources'][0]['page'] == 2

    found = search_loads(
        db, query='induction', sector='INDUSTRIAL', load_type='MOTOR'
    )
    assert len(found) == 1
    assert found[0]['typical_power_w'] == 7500

    exact = resolve_exact(
        db, sector='INDUSTRIAL',
        device_name='7.5 kW induction motor',
        manufacturer='Fixture Motor Co', model='FM-7P5',
    )
    assert exact['revision'] == 1
    assert exact['parameter_provenance'][0]['unit'] == 'W'


def test_load_catalog_revision_is_immutable(tmp_path):
    db = tmp_path / 'loads.sqlite3'
    insert_revision(db, record())
    with pytest.raises(ValueError, match='immutable'):
        insert_revision(db, record())
    insert_revision(db, record(revision=2, power=7600))
    assert get_load(db, 'load.fixture.motor.7p5kw')['revision'] == 2


def test_categories_cover_all_supported_sectors_without_inventing_values():
    data = categories()
    assert len(data['sectors']) == 27
    assert set(data['sectors']) == set(data['category_foundation'])
    assert 'RESIDENTIAL' in data['category_foundation']
    assert 'HOSPITAL' in data['category_foundation']
    assert 'INDUSTRIAL' in data['category_foundation']
    assert 'AGRICULTURE' in data['category_foundation']
    assert 'DATA_CENTER' in data['category_foundation']
    assert 'EV_CHARGING' in data['category_foundation']
    assert 'authoritative power values' in data['note']


def test_search_escapes_sql_wildcards(tmp_path):
    db = tmp_path / 'loads.sqlite3'
    insert_revision(db, record())
    assert search_loads(db, query='%') == []
    assert search_loads(db, query='_') == []
