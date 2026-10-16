from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.adapters.gridpath import (
    build_gridpath_screening_bundle,
    build_gridpath_unit_commitment_bundle,
)
from app.platform.dispatch import (
    DispatchGeneratorSeries,
    ReserveRequirementSeries,
    ScreeningDispatchRequest,
    UnitCommitmentGeneratorSeries,
    UnitCommitmentRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)


def provenance():
    return EnergyProvenance(
        source='TEST FIXTURE',
        source_quality='USER_PROVIDED',
        confidence='MEDIUM',
    )


def portfolio():
    return EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=[
            EnergyAsset(
                asset_id='g1',
                plant_id='plant-a',
                unit_id='u1',
                asset_kind='GENERATION',
                technology='CCGT',
                carrier='ELECTRICITY',
                fuel='natural_gas',
                installed_capacity_mw=100,
                available_capacity_mw=100,
                minimum_load_mw=40,
                ramp_up_mw_per_min=2,
                ramp_down_mw_per_min=3,
                heat_rate_mmbtu_per_mwh=7.2,
                provenance=provenance(),
            )
        ],
    )


def timestamps(n=2):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(n)]


def screening_request():
    return ScreeningDispatchRequest(
        study_id='screening',
        scenario_id='base',
        timestamps=timestamps(),
        load_mw=[50, 80],
        generators=[
            DispatchGeneratorSeries(
                asset_id='g1',
                available_mw=[80, 90],
                marginal_cost_per_mwh=35,
                dispatch_mode='DISPATCHABLE',
                source='fixture',
            )
        ],
        timestep_hours=1,
        timezone='UTC',
        currency='USD',
        unserved_energy_penalty_per_mwh=10000,
        portfolio=portfolio(),
        input_source='fixture',
    )


def uc_request():
    return UnitCommitmentRequest(
        study_id='uc',
        scenario_id='base',
        timestamps=timestamps(),
        load_mw=[50, 80],
        generators=[
            UnitCommitmentGeneratorSeries(
                asset_id='g1',
                available_mw=[80, 90],
                marginal_cost_per_mwh=30,
                variable_om_per_mwh=5,
                no_load_cost_per_hour=2,
                startup_cost=100,
                shutdown_cost=25,
                minimum_stable_mw=40,
                ramp_up_mw_per_min=2,
                ramp_down_mw_per_min=3,
                minimum_up_time_hours=3,
                minimum_down_time_hours=2,
                startup_time_minutes=30,
                initial_committed=True,
                initial_dispatch_mw=40,
                initial_state_duration_hours=4,
                can_provide_spinning_reserve=True,
                can_provide_load_following_up=True,
                source='fixture',
            )
        ],
        reserves=[
            ReserveRequirementSeries(
                reserve_type='SPINNING_UP',
                required_mw=[10, 15],
            )
        ],
        timestep_hours=1,
        timezone='UTC',
        currency='USD',
        unserved_energy_penalty_per_mwh=10000,
        reserve_shortfall_penalty_per_mwh=5000,
        portfolio=portfolio(),
        input_source='fixture',
    )


def test_screening_bundle_is_non_executable_and_preserves_vida_identity():
    bundle = build_gridpath_screening_bundle(screening_request())

    assert bundle.executable is False
    assert bundle.adapter == 'gridpath'
    assert bundle.source_license == 'Apache-2.0'
    assert bundle.model_kind == 'PRODUCTION_COST_SCREENING'
    assert bundle.project_records[0]['asset_id'] == 'g1'
    assert bundle.project_records[0]['plant_id'] == 'plant-a'
    assert bundle.project_records[0]['unit_id'] == 'u1'
    assert bundle.project_records[0]['operational_type'] == 'gen_simple'


def test_availability_is_normalized_against_installed_capacity():
    bundle = build_gridpath_screening_bundle(screening_request())

    assert bundle.availability_records[0]['available_mw'] == pytest.approx(80)
    assert bundle.availability_records[0]['availability_fraction'] == pytest.approx(0.8)
    assert bundle.availability_records[1]['availability_fraction'] == pytest.approx(0.9)


def test_screening_bundle_preserves_fuel_and_heat_rate_without_inventing_curve():
    bundle = build_gridpath_screening_bundle(screening_request())

    assert bundle.fuel_records == [
        {
            'asset_id': 'g1',
            'fuel': 'natural_gas',
            'heat_rate_mmbtu_per_mwh': 7.2,
        }
    ]
    assert any('no GridPath files' in item for item in bundle.limitations)


def test_uc_schema_preserves_commitment_and_reserve_inputs():
    bundle = build_gridpath_unit_commitment_bundle(uc_request())
    op = bundle.operational_records[0]

    assert bundle.executable is False
    assert bundle.model_kind == 'UNIT_COMMITMENT'
    assert op['operational_type'] == 'gen_commit_bin'
    assert op['minimum_stable_fraction'] == pytest.approx(0.4)
    assert op['minimum_up_time_hours'] == pytest.approx(3)
    assert op['minimum_down_time_hours'] == pytest.approx(2)
    assert op['startup_time_minutes'] == pytest.approx(30)
    assert op['can_provide_spinning_reserve'] is True
    assert bundle.reserve_records == [
        {'reserve_type': 'SPINNING_UP', 'required_mw': [10.0, 15.0]}
    ]


def test_unit_commitment_rejects_portfolio_availability_conflict():
    bad = portfolio()
    with pytest.raises(ValidationError, match='available_mw exceeds installed capacity'):
        UnitCommitmentRequest(
            study_id='uc',
            scenario_id='base',
            timestamps=timestamps(),
            load_mw=[50, 80],
            generators=[
                UnitCommitmentGeneratorSeries(
                    asset_id='g1',
                    available_mw=[110, 90],
                    marginal_cost_per_mwh=30,
                    minimum_stable_mw=40,
                    source='fixture',
                )
            ],
            timestep_hours=1,
            timezone='UTC',
            currency='USD',
            unserved_energy_penalty_per_mwh=10000,
            portfolio=bad,
            input_source='fixture',
        )


def test_unit_commitment_rejects_inconsistent_minimum_load_contract():
    p = portfolio()
    with pytest.raises(ValidationError, match='minimum stable load conflicts'):
        UnitCommitmentRequest(
            study_id='uc',
            scenario_id='base',
            timestamps=timestamps(),
            load_mw=[50, 80],
            generators=[
                UnitCommitmentGeneratorSeries(
                    asset_id='g1',
                    available_mw=[80, 90],
                    marginal_cost_per_mwh=30,
                    minimum_stable_mw=20,
                    source='fixture',
                )
            ],
            timestep_hours=1,
            timezone='UTC',
            currency='USD',
            unserved_energy_penalty_per_mwh=10000,
            portfolio=p,
            input_source='fixture',
        )


def test_unit_commitment_rejects_initial_output_when_unit_is_off():
    with pytest.raises(ValidationError, match='must be zero'):
        UnitCommitmentGeneratorSeries(
            asset_id='g1',
            available_mw=[100],
            marginal_cost_per_mwh=10,
            minimum_stable_mw=20,
            initial_committed=False,
            initial_dispatch_mw=10,
            source='fixture',
        )
