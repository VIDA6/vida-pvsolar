from datetime import datetime, timedelta, timezone
import math

import pytest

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
    _stochastic_capacity_state_distribution,
    evaluate_probabilistic_adequacy,
)


def _provenance():
    return EnergyProvenance(
        source="SCALABLE ADEQUACY TEST",
        source_quality="USER_PROVIDED",
        confidence="MEDIUM",
    )


def _build(load_mw, capacities, forced_outage_rate=0.1):
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    periods = len(load_mw)
    assets = [
        EnergyAsset(
            asset_id=f"g{i}",
            asset_kind="GENERATION",
            technology="THERMAL",
            carrier="ELECTRICITY",
            installed_capacity_mw=float(capacity),
            forced_outage_rate=forced_outage_rate,
            provenance=_provenance(),
        )
        for i, capacity in enumerate(capacities)
    ]
    portfolio = EnergyAssetPortfolio(
        portfolio_id="fleet.scalable",
        scenario_id="base",
        assets=assets,
    )
    return DeterministicAdequacyRequest(
        study_id="adequacy.scalable",
        scenario_id="base",
        timestamps=[start + timedelta(hours=i) for i in range(periods)],
        load_mw=load_mw,
        supply=[
            AdequacySupplySeries(
                asset_id=f"g{i}",
                available_mw=[float(capacity)] * periods,
                source="SCALABLE ADEQUACY TEST",
            )
            for i, capacity in enumerate(capacities)
        ],
        timestep_hours=1.0,
        timezone="UTC",
        portfolio=portfolio,
        input_source="SCALABLE ADEQUACY TEST",
    )


def _binomial_shortfall(n, up_probability, load_units):
    lolp = 0.0
    expected_unserved = 0.0
    for up_units in range(n + 1):
        probability = (
            math.comb(n, up_units)
            * up_probability**up_units
            * (1.0 - up_probability) ** (n - up_units)
        )
        deficit = max(load_units - up_units, 0.0)
        if deficit > 0:
            lolp += probability
            expected_unserved += deficit * probability
    return lolp, expected_unserved


def test_one_hundred_identical_units_match_exact_binomial_distribution():
    base = _build([95.0], [1.0] * 100, forced_outage_rate=0.1)
    result = evaluate_probabilistic_adequacy(
        ProbabilisticAdequacyRequest(base=base)
    )
    expected_lolp, expected_unserved = _binomial_shortfall(
        100,
        up_probability=0.9,
        load_units=95,
    )

    assert result.stochastic_asset_count == 100
    assert result.points[0].capacity_state_count == 101
    assert result.points[0].expected_available_supply_mw == pytest.approx(90.0)
    assert result.points[0].lolp_fraction == pytest.approx(expected_lolp, rel=1e-12)
    assert result.points[0].expected_unserved_mw == pytest.approx(
        expected_unserved,
        rel=1e-12,
    )
    assert result.expected_eue_mwh == pytest.approx(expected_unserved, rel=1e-12)


def test_repeated_chronology_reuses_cached_stochastic_distribution():
    _stochastic_capacity_state_distribution.cache_clear()
    base = _build([95.0] * 24, [1.0] * 100, forced_outage_rate=0.1)
    result = evaluate_probabilistic_adequacy(
        ProbabilisticAdequacyRequest(base=base)
    )
    info = _stochastic_capacity_state_distribution.cache_info()

    assert all(point.capacity_state_count == 101 for point in result.points)
    assert info.misses == 1
    assert info.hits >= 23
    assert result.expected_lole_event_periods == pytest.approx(
        result.points[0].lolp_fraction * 24,
        rel=1e-12,
    )
    assert result.expected_eue_mwh == pytest.approx(
        result.points[0].expected_unserved_mw * 24,
        rel=1e-12,
    )


def test_heterogeneous_exact_state_growth_fails_closed_at_configured_guard():
    capacities = [float(2**i) for i in range(11)]
    base = _build([1000.0], capacities, forced_outage_rate=0.1)

    with pytest.raises(ValueError, match="exceeds max_capacity_states"):
        evaluate_probabilistic_adequacy(
            ProbabilisticAdequacyRequest(
                base=base,
                max_capacity_states=1000,
            )
        )


def test_large_identical_fleet_still_honors_explicit_asset_gate():
    base = _build([1.0], [1.0] * 101, forced_outage_rate=0.1)
    with pytest.raises(ValueError, match="exceeds max_stochastic_assets"):
        ProbabilisticAdequacyRequest(
            base=base,
            max_stochastic_assets=100,
        )
