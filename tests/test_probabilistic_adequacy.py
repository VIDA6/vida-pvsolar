from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.adequacy import (
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
    ProbabilisticAdequacyRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.services.adequacy import (
    evaluate_deterministic_adequacy,
    evaluate_probabilistic_adequacy,
)


def provenance():
    return EnergyProvenance(
        source='TEST FIXTURE',
        source_quality='USER_PROVIDED',
        confidence='MEDIUM',
    )


def gen(asset_id, capacity, forced_outage_rate):
    return EnergyAsset(
        asset_id=asset_id,
        asset_kind='GENERATION',
        technology='THERMAL',
        carrier='ELECTRICITY',
        installed_capacity_mw=capacity,
        forced_outage_rate=forced_outage_rate,
        provenance=provenance(),
    )


def build(load, units):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    periods = len(load)
    assets = [
        gen(asset_id, capacity, forced_outage_rate)
        for asset_id, capacity, forced_outage_rate in units
    ]
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=assets,
    )
    return DeterministicAdequacyRequest(
        study_id='prob.test',
        scenario_id='base',
        timestamps=[start + timedelta(hours=i) for i in range(periods)],
        load_mw=load,
        supply=[
            AdequacySupplySeries(
                asset_id=asset_id,
                available_mw=[capacity] * periods,
                source='TEST FIXTURE',
            )
            for asset_id, capacity, _ in units
        ],
        timestep_hours=1,
        timezone='UTC',
        portfolio=portfolio,
        input_source='TEST FIXTURE',
    )


def test_single_generator_exact_lolp_lole_and_eue():
    base = build([50], [('g1', 100, 0.1)])
    result = evaluate_probabilistic_adequacy(
        ProbabilisticAdequacyRequest(base=base)
    )

    assert result.stochastic_asset_count == 1
    assert result.expected_lole_event_periods == pytest.approx(0.1)
    assert result.mean_lolp_fraction == pytest.approx(0.1)
    assert result.expected_eue_mwh == pytest.approx(5.0)
    assert result.points[0].expected_available_supply_mw == pytest.approx(90)
    assert result.points[0].capacity_state_count == 2


def test_two_generator_capacity_state_convolution_matches_hand_calculation():
    # 60 + 60 MW, each FOR=0.1, serving a 100 MW load.
    # both up: p=.81, deficit 0
    # exactly one up: p=.18, deficit 40
    # both down: p=.01, deficit 100
    # LOLP=.19, EUE=8.2 MWh per hour.
    base = build(
        [100, 100],
        [('g1', 60, 0.1), ('g2', 60, 0.1)],
    )
    result = evaluate_probabilistic_adequacy(
        ProbabilisticAdequacyRequest(base=base)
    )

    assert result.points[0].lolp_fraction == pytest.approx(0.19)
    assert result.points[0].expected_unserved_mw == pytest.approx(8.2)
    assert result.expected_lole_event_periods == pytest.approx(0.38)
    assert result.expected_eue_mwh == pytest.approx(16.4)
    assert result.points[0].capacity_state_count == 3


def test_deterministic_renewable_supply_combines_with_stochastic_generator():
    # 20 MW renewable is deterministic in this foundation.
    # A 100 MW thermal unit with FOR=.1 serves the remaining load.
    base = build(
        [100],
        [('solar', 20, 0.0), ('thermal', 100, 0.1)],
    )
    result = evaluate_probabilistic_adequacy(
        ProbabilisticAdequacyRequest(base=base)
    )
    assert result.points[0].lolp_fraction == pytest.approx(0.1)
    assert result.expected_eue_mwh == pytest.approx(8.0)
    assert result.points[0].expected_available_supply_mw == pytest.approx(110)


def test_zero_for_collapses_to_deterministic_capacity_result():
    base = build([90, 110], [('g1', 100, 0.0)])
    deterministic = evaluate_deterministic_adequacy(base)
    probabilistic = evaluate_probabilistic_adequacy(
        ProbabilisticAdequacyRequest(base=base)
    )

    assert probabilistic.stochastic_asset_count == 0
    assert probabilistic.expected_lole_event_periods == pytest.approx(
        deterministic.lole_event_periods
    )
    assert probabilistic.expected_eue_mwh == pytest.approx(
        deterministic.eue_mwh
    )
    assert 'NO_POSITIVE_FOR_ASSETS' in probabilistic.warnings[0]


def test_probabilistic_request_requires_portfolio_and_rejects_storage_supply():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    no_portfolio = DeterministicAdequacyRequest(
        study_id='a',
        scenario_id='base',
        timestamps=[start],
        load_mw=[1],
        supply=[
            AdequacySupplySeries(
                asset_id='g1',
                available_mw=[1],
                source='fixture',
            )
        ],
        timestep_hours=1,
        timezone='UTC',
        input_source='fixture',
    )
    with pytest.raises(ValidationError, match='requires an EnergyAssetPortfolio'):
        ProbabilisticAdequacyRequest(base=no_portfolio)

    storage_asset = EnergyAsset(
        asset_id='b1',
        asset_kind='STORAGE',
        technology='LFP',
        carrier='ELECTRICITY',
        installed_capacity_mw=1,
        energy_capacity_mwh=2,
        forced_outage_rate=0.1,
        provenance=provenance(),
    )
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=[storage_asset],
    )
    storage_base = DeterministicAdequacyRequest(
        study_id='a',
        scenario_id='base',
        timestamps=[start],
        load_mw=[1],
        supply=[
            AdequacySupplySeries(
                asset_id='b1',
                available_mw=[1],
                source='fixture',
            )
        ],
        timestep_hours=1,
        timezone='UTC',
        portfolio=portfolio,
        input_source='fixture',
    )
    with pytest.raises(ValidationError, match='explicit storage chronology'):
        ProbabilisticAdequacyRequest(base=storage_base)


def test_exact_state_enumeration_has_explicit_fleet_size_gate():
    base = build(
        [10],
        [('g1', 5, 0.1), ('g2', 5, 0.1), ('g3', 5, 0.1)],
    )
    with pytest.raises(ValidationError, match='exceeds max_stochastic_assets'):
        ProbabilisticAdequacyRequest(base=base, max_stochastic_assets=2)


def test_probability_distribution_is_normalized_for_many_state_convolution():
    units = [(f'g{i}', 1.0, 0.1) for i in range(12)]
    base = build([13.0], units)
    result = evaluate_probabilistic_adequacy(
        ProbabilisticAdequacyRequest(
            base=base,
            max_stochastic_assets=12,
        )
    )

    assert result.points[0].capacity_state_count == 13
    assert result.points[0].lolp_fraction == pytest.approx(1.0)
    assert result.mean_lolp_fraction == pytest.approx(1.0)
    assert result.maximum_period_lolp_fraction == pytest.approx(1.0)
    assert result.expected_eue_mwh == pytest.approx(2.2)
