import math

import pytest
from pydantic import ValidationError

from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetLocation,
    EnergyAssetPortfolio,
    EnergyProvenance,
    summarize_capacity,
)
from app.platform.professional import CalculationValidation


def provenance(**updates):
    values = {
        'source': 'TEST FIXTURE asset register',
        'source_quality': 'USER_PROVIDED',
        'confidence': 'MEDIUM',
    }
    values.update(updates)
    return EnergyProvenance(**values)


def generator(asset_id='g1', **updates):
    values = {
        'asset_id': asset_id,
        'asset_kind': 'GENERATION',
        'technology': 'CCGT',
        'carrier': 'ELECTRICITY',
        'fuel': 'natural_gas',
        'installed_capacity_mw': 100.0,
        'available_capacity_mw': 90.0,
        'dependable_capacity_mw': 85.0,
        'firm_capacity_mw': 80.0,
        'efficiency': 0.55,
        'minimum_load_mw': 30.0,
        'ramp_up_mw_per_min': 5.0,
        'ramp_down_mw_per_min': 6.0,
        'forced_outage_rate': 0.05,
        'availability_fraction': 0.95,
        'commissioning_year': 2020,
        'provenance': provenance(),
    }
    values.update(updates)
    return EnergyAsset(**values)


def test_energy_provenance_never_promotes_assumption_to_high_confidence():
    with pytest.raises(ValidationError, match='cannot be labeled HIGH confidence'):
        provenance(source_quality='ASSUMED', confidence='HIGH')


def test_asset_location_requires_coordinate_pair():
    with pytest.raises(ValidationError, match='supplied together'):
        EnergyAssetLocation(latitude_deg=35.7)


def test_asset_capacity_and_lifecycle_bounds_are_explicit():
    with pytest.raises(ValidationError, match='available_capacity_mw'):
        generator(available_capacity_mw=101.0)

    with pytest.raises(ValidationError, match='retirement_year'):
        generator(commissioning_year=2025, retirement_year=2024)


def test_storage_requires_energy_capacity_and_does_not_confuse_mw_with_mwh():
    with pytest.raises(ValidationError, match='energy_capacity_mwh'):
        EnergyAsset(
            asset_id='bess1',
            asset_kind='STORAGE',
            technology='LFP',
            carrier='ELECTRICITY',
            installed_capacity_mw=100,
            provenance=provenance(),
        )

    storage = EnergyAsset(
        asset_id='bess2',
        asset_kind='STORAGE',
        technology='LFP',
        carrier='ELECTRICITY',
        installed_capacity_mw=100,
        energy_capacity_mwh=600,
        provenance=provenance(),
    )
    assert storage.installed_capacity_mw == 100
    assert storage.energy_capacity_mwh == 600


def test_capacity_summary_preserves_unknowns_instead_of_silent_zero():
    complete = generator('g1')
    incomplete = generator(
        'g2',
        technology='SOLAR_PV',
        available_capacity_mw=None,
        dependable_capacity_mw=40,
        firm_capacity_mw=None,
        installed_capacity_mw=50,
        minimum_load_mw=0,
        efficiency=None,
        forced_outage_rate=None,
        availability_fraction=None,
    )
    summary = summarize_capacity(
        EnergyAssetPortfolio(
            portfolio_id='portfolio.test',
            scenario_id='base',
            assets=[complete, incomplete],
        )
    )

    assert summary.asset_count == 2
    assert math.isclose(summary.installed_capacity_mw, 150)
    assert math.isclose(summary.known_available_capacity_mw, 90)
    assert summary.available_capacity_complete is False
    assert summary.available_capacity_gap_mw is None
    assert summary.dependable_capacity_complete is True
    assert math.isclose(summary.dependable_capacity_gap_mw, 25)
    assert summary.firm_capacity_complete is False
    assert 'AVAILABLE_CAPACITY_INCOMPLETE' in summary.warnings
    assert 'FIRM_CAPACITY_INCOMPLETE' in summary.warnings
    assert summary.installed_by_technology_mw == {'CCGT': 100.0, 'SOLAR_PV': 50.0}


def test_portfolio_rejects_duplicate_asset_identity():
    with pytest.raises(ValidationError, match='Duplicate energy asset_id'):
        EnergyAssetPortfolio(
            portfolio_id='portfolio.test',
            scenario_id='base',
            assets=[generator('same'), generator('same')],
        )


def test_common_validation_registry_supports_energy_domains_and_basis():
    record = CalculationValidation(
        calculation_id='asset.capacity.summary',
        discipline='ENERGY_SYSTEMS',
        method='solver_neutral_asset_capacity_summary_v1',
        implementation='app.platform.energy_intelligence.summarize_capacity',
        reference='Vida analytical fixture',
        validation_case='two-generator capacity accounting',
        expected_result='installed capacity equals sum of asset capacities',
        tolerance='1e-9 MW',
        test_id='tests/test_energy_intelligence.py',
        validation_status='VALIDATED',
        validation_basis='ANALYTICAL_GOLDEN',
        version='1',
    )
    assert record.discipline == 'ENERGY_SYSTEMS'
    assert record.validation_basis == 'ANALYTICAL_GOLDEN'
