from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.dispatch import (
    DispatchGeneratorSeries,
    ScreeningDispatchRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.services.dispatch import run_screening_dispatch


def provenance():
    return EnergyProvenance(
        source='TEST FIXTURE',
        source_quality='USER_PROVIDED',
        confidence='MEDIUM',
    )


def asset(
    asset_id,
    capacity,
    *,
    fuel=None,
    heat_rate=None,
    minimum_load=None,
):
    return EnergyAsset(
        asset_id=asset_id,
        asset_kind='GENERATION',
        technology='THERMAL' if fuel else 'RENEWABLE',
        carrier='ELECTRICITY',
        fuel=fuel,
        installed_capacity_mw=capacity,
        available_capacity_mw=capacity,
        heat_rate_mmbtu_per_mwh=heat_rate,
        minimum_load_mw=minimum_load,
        provenance=provenance(),
    )


def request(load, generators, *, portfolio=None, penalty=10000):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    periods = len(load)
    return ScreeningDispatchRequest(
        study_id='dispatch.test',
        scenario_id='base',
        timestamps=[start + timedelta(hours=i) for i in range(periods)],
        load_mw=load,
        generators=[
            DispatchGeneratorSeries(
                asset_id=g['asset_id'],
                available_mw=g['available_mw'],
                marginal_cost_per_mwh=g['cost'],
                dispatch_mode=g.get('mode', 'DISPATCHABLE'),
                source='TEST FIXTURE',
            )
            for g in generators
        ],
        timestep_hours=1,
        timezone='UTC',
        currency='TEST',
        unserved_energy_penalty_per_mwh=penalty,
        portfolio=portfolio,
        input_source='TEST FIXTURE',
    )


def test_merit_order_dispatch_uses_cheapest_available_generation_first():
    result = run_screening_dispatch(
        request(
            [100],
            [
                {'asset_id': 'expensive', 'available_mw': [100], 'cost': 80},
                {'asset_id': 'cheap', 'available_mw': [60], 'cost': 20},
            ],
        )
    )

    assert result.points[0].dispatch_mw_by_asset == {
        'expensive': 40.0,
        'cheap': 60.0,
    }
    assert result.generation_mwh_by_asset['cheap'] == pytest.approx(60)
    assert result.generation_mwh_by_asset['expensive'] == pytest.approx(40)
    assert result.variable_production_cost == pytest.approx(60 * 20 + 40 * 80)
    assert result.unserved_energy_mwh == 0


def test_unserved_energy_penalty_is_explicit_and_accounted_separately():
    result = run_screening_dispatch(
        request(
            [120],
            [{'asset_id': 'g1', 'available_mw': [100], 'cost': 50}],
            penalty=1000,
        )
    )

    assert result.unserved_energy_mwh == pytest.approx(20)
    assert result.variable_production_cost == pytest.approx(5000)
    assert result.unserved_energy_cost == pytest.approx(20000)
    assert result.total_screening_cost == pytest.approx(25000)
    assert result.points[0].unserved_mw == pytest.approx(20)


def test_must_take_generation_is_served_before_dispatchable_and_excess_is_curtailed():
    result = run_screening_dispatch(
        request(
            [50, 150],
            [
                {
                    'asset_id': 'solar',
                    'available_mw': [100, 100],
                    'cost': 0,
                    'mode': 'MUST_TAKE',
                },
                {
                    'asset_id': 'thermal',
                    'available_mw': [100, 100],
                    'cost': 40,
                },
            ],
        )
    )

    first, second = result.points
    assert first.dispatch_mw_by_asset['solar'] == pytest.approx(50)
    assert first.dispatch_mw_by_asset['thermal'] == 0
    assert first.must_take_curtailment_mw == pytest.approx(50)

    assert second.dispatch_mw_by_asset['solar'] == pytest.approx(100)
    assert second.dispatch_mw_by_asset['thermal'] == pytest.approx(50)
    assert second.must_take_curtailment_mw == 0
    assert result.must_take_curtailment_mwh == pytest.approx(50)


def test_fuel_burn_uses_explicit_heat_rate_and_reports_completeness():
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=[
            asset('gas', 100, fuel='natural_gas', heat_rate=7.5),
        ],
    )
    result = run_screening_dispatch(
        request(
            [40, 20],
            [{'asset_id': 'gas', 'available_mw': [100, 100], 'cost': 30}],
            portfolio=portfolio,
        )
    )

    assert result.fuel_burn_complete is True
    assert result.fuel_burn_mmbtu_by_asset['gas'] == pytest.approx(60 * 7.5)
    assert sum(
        p.fuel_burn_mmbtu_by_asset.get('gas', 0)
        for p in result.points
    ) == pytest.approx(60 * 7.5)


def test_missing_heat_rate_never_invents_fuel_burn():
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=[
            asset('gas', 100, fuel='natural_gas', heat_rate=None),
        ],
    )
    result = run_screening_dispatch(
        request(
            [50],
            [{'asset_id': 'gas', 'available_mw': [100], 'cost': 30}],
            portfolio=portfolio,
        )
    )

    assert result.fuel_burn_complete is False
    assert result.fuel_burn_mmbtu_by_asset == {}
    assert 'FUEL_BURN_INCOMPLETE' in result.warnings


def test_screening_warns_when_unit_commitment_constraints_exist_but_are_not_enforced():
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=[
            asset(
                'gas',
                100,
                fuel='natural_gas',
                heat_rate=7.0,
                minimum_load=30,
            ),
        ],
    )
    result = run_screening_dispatch(
        request(
            [10],
            [{'asset_id': 'gas', 'available_mw': [100], 'cost': 20}],
            portfolio=portfolio,
        )
    )

    assert result.points[0].dispatch_mw_by_asset['gas'] == pytest.approx(10)
    assert 'UNIT_COMMITMENT_OR_RAMP_CONSTRAINTS_NOT_ENFORCED' in result.warnings


def test_must_take_curtailment_is_proportional_and_deterministic():
    result = run_screening_dispatch(
        request(
            [60],
            [
                {'asset_id': 'a', 'available_mw': [30], 'cost': 0, 'mode': 'MUST_TAKE'},
                {'asset_id': 'b', 'available_mw': [90], 'cost': 0, 'mode': 'MUST_TAKE'},
            ],
        )
    )
    assert result.points[0].dispatch_mw_by_asset['a'] == pytest.approx(15)
    assert result.points[0].dispatch_mw_by_asset['b'] == pytest.approx(45)
    assert result.points[0].must_take_curtailment_mw == pytest.approx(60)


def test_request_rejects_irregular_time_and_portfolio_identity_mismatch():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(ValidationError, match='exact regular spacing'):
        ScreeningDispatchRequest(
            study_id='a',
            scenario_id='base',
            timestamps=[start, start + timedelta(hours=2)],
            load_mw=[1, 1],
            generators=[
                DispatchGeneratorSeries(
                    asset_id='g1',
                    available_mw=[1, 1],
                    marginal_cost_per_mwh=1,
                    source='fixture',
                )
            ],
            timestep_hours=1,
            timezone='UTC',
            currency='TEST',
            unserved_energy_penalty_per_mwh=1000,
            input_source='fixture',
        )

    portfolio = EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=[asset('other', 1)],
    )
    with pytest.raises(ValidationError, match='not found in portfolio'):
        request(
            [1],
            [{'asset_id': 'g1', 'available_mw': [1], 'cost': 1}],
            portfolio=portfolio,
        )
