from datetime import datetime, timedelta, timezone

import math
import pytest
from pydantic import ValidationError

from app.platform.adequacy import (
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.services.adequacy import evaluate_deterministic_adequacy


def provenance():
    return EnergyProvenance(
        source='TEST FIXTURE',
        source_quality='USER_PROVIDED',
        confidence='MEDIUM',
    )


def asset(asset_id, firm=0.0, forced_outage_rate=None, **updates):
    values = dict(
        asset_id=asset_id,
        asset_kind='GENERATION',
        technology='THERMAL',
        carrier='ELECTRICITY',
        installed_capacity_mw=100,
        available_capacity_mw=100,
        dependable_capacity_mw=90,
        firm_capacity_mw=firm,
        forced_outage_rate=forced_outage_rate,
        provenance=provenance(),
    )
    values.update(updates)
    return EnergyAsset(**values)


def request(load, supply, *, portfolio=None, timestep_hours=1.0, start=None):
    start = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    timestamps = [start + timedelta(hours=timestep_hours * i) for i in range(len(load))]
    series = [
        AdequacySupplySeries(
            asset_id=asset_id,
            available_mw=values,
            source='TEST FIXTURE chronology',
        )
        for asset_id, values in supply.items()
    ]
    return DeterministicAdequacyRequest(
        study_id='adequacy.test',
        scenario_id='base',
        timestamps=timestamps,
        load_mw=load,
        supply=series,
        timestep_hours=timestep_hours,
        timezone='UTC',
        portfolio=portfolio,
        input_source='TEST FIXTURE',
    )


def test_deterministic_shortfall_metrics_match_analytical_case():
    result = evaluate_deterministic_adequacy(
        request(
            [100, 120, 110, 80],
            {'g1': [90, 110, 120, 90]},
        )
    )

    assert result.method == 'deterministic_chronological_adequacy_v1'
    assert result.periods == 4
    assert math.isclose(result.peak_deficit_mw, 10)
    assert math.isclose(result.energy_deficit_mwh, 20)
    assert math.isclose(result.eue_mwh, 20)
    assert math.isclose(result.lole_event_periods, 2)
    assert math.isclose(result.lolp_fraction, 0.5)
    assert math.isclose(result.deficit_duration_hours, 2)
    assert result.adequacy_event_count == 1
    assert result.lold_days == 1
    assert math.isclose(result.peak_capacity_margin_mw, -10)


def test_separated_shortfalls_are_distinct_adequacy_events():
    result = evaluate_deterministic_adequacy(
        request(
            [100, 80, 100, 80],
            {'g1': [90, 90, 90, 90]},
        )
    )
    assert result.lole_event_periods == 2
    assert result.adequacy_event_count == 2


def test_subhourly_energy_deficit_respects_timestep_duration():
    result = evaluate_deterministic_adequacy(
        request(
            [100, 100, 100, 100],
            {'g1': [90, 90, 90, 90]},
            timestep_hours=0.25,
        )
    )
    assert math.isclose(result.energy_deficit_mwh, 10.0)
    assert math.isclose(result.deficit_duration_hours, 1.0)
    assert result.lole_event_periods == 4


def test_firm_capacity_gap_is_only_reported_when_portfolio_is_complete():
    complete = EnergyAssetPortfolio(
        portfolio_id='p1',
        scenario_id='base',
        assets=[asset('g1', firm=115, installed_capacity_mw=120)],
    )
    result = evaluate_deterministic_adequacy(
        request([100, 120], {'g1': [100, 100]}, portfolio=complete)
    )
    assert math.isclose(result.firm_capacity_gap_mw, 5.0)

    incomplete = EnergyAssetPortfolio(
        portfolio_id='p2',
        scenario_id='base',
        assets=[asset('g1', firm=None)],
    )
    result = evaluate_deterministic_adequacy(
        request([100, 120], {'g1': [100, 100]}, portfolio=incomplete)
    )
    assert result.firm_capacity_gap_mw is None
    assert 'FIRM_CAPACITY_INCOMPLETE' in result.warnings


def test_forced_outage_rate_is_not_silently_sampled():
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p1',
        scenario_id='base',
        assets=[asset('g1', firm=80, forced_outage_rate=0.1)],
    )
    result = evaluate_deterministic_adequacy(
        request([100], {'g1': [100]}, portfolio=portfolio)
    )
    assert 'FORCED_OUTAGE_RATE_NOT_SAMPLED_IN_DETERMINISTIC_MODE' in result.warnings
    assert result.energy_deficit_mwh == 0


def test_storage_is_not_silently_dispatched_by_deterministic_core():
    storage = EnergyAsset(
        asset_id='b1',
        asset_kind='STORAGE',
        technology='LFP',
        carrier='ELECTRICITY',
        installed_capacity_mw=50,
        energy_capacity_mwh=100,
        firm_capacity_mw=25,
        provenance=provenance(),
    )
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p1',
        scenario_id='base',
        assets=[asset('g1', firm=80), storage],
    )
    result = evaluate_deterministic_adequacy(
        request([100], {'g1': [90]}, portfolio=portfolio)
    )
    assert 'STORAGE_CHRONOLOGY_REQUIRES_EXPLICIT_SUPPLY_SERIES' in result.warnings


def test_request_rejects_irregular_or_naive_chronology():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(ValidationError, match='exact regular spacing'):
        DeterministicAdequacyRequest(
            study_id='a',
            scenario_id='base',
            timestamps=[start, start + timedelta(hours=2)],
            load_mw=[1, 1],
            supply=[
                AdequacySupplySeries(
                    asset_id='g1',
                    available_mw=[1, 1],
                    source='fixture',
                )
            ],
            timestep_hours=1,
            timezone='UTC',
            input_source='fixture',
        )

    with pytest.raises(ValidationError, match='timezone-aware'):
        DeterministicAdequacyRequest(
            study_id='a',
            scenario_id='base',
            timestamps=[datetime(2026, 1, 1)],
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
