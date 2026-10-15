from datetime import datetime, timedelta, timezone

import math
import pytest
from pydantic import ValidationError

from app.platform.adequacy import (
    AdequacyStorageSpec,
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
    StorageAdequacyRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.platform.models import BatterySpec, SimulationInput
from app.platform.simulation import simulate
from app.services.adequacy import evaluate_storage_adequacy


def provenance():
    return EnergyProvenance(
        source='TEST FIXTURE',
        source_quality='USER_PROVIDED',
        confidence='MEDIUM',
    )


def base_request(load, supply, *, portfolio=None, timestep_hours=1.0):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    timestamps = [
        start + timedelta(hours=timestep_hours * i)
        for i in range(len(load))
    ]
    return DeterministicAdequacyRequest(
        study_id='storage.adequacy.test',
        scenario_id='base',
        timestamps=timestamps,
        load_mw=load,
        supply=[
            AdequacySupplySeries(
                asset_id='g1',
                available_mw=supply,
                source='TEST FIXTURE',
            )
        ],
        timestep_hours=timestep_hours,
        timezone='UTC',
        portfolio=portfolio,
        input_source='TEST FIXTURE',
    )


def storage(
    periods,
    *,
    energy_mwh=10,
    charge_mw=5,
    discharge_mw=5,
    charge_efficiency=0.8,
    discharge_efficiency=0.9,
    soc_min=0.1,
    soc_max=0.9,
    initial_soc=0.1,
    retention=1.0,
    availability=None,
):
    return AdequacyStorageSpec(
        asset_id='b1',
        charge_capacity_mw=charge_mw,
        discharge_capacity_mw=discharge_mw,
        energy_capacity_mwh=energy_mwh,
        charge_efficiency=charge_efficiency,
        discharge_efficiency=discharge_efficiency,
        soc_min=soc_min,
        soc_max=soc_max,
        initial_soc=initial_soc,
        capacity_retention_fraction=retention,
        availability=availability or [True] * periods,
        source='TEST FIXTURE',
    )


def storage_asset(energy_mwh=10, installed_mw=5):
    return EnergyAsset(
        asset_id='b1',
        asset_kind='STORAGE',
        technology='LFP',
        carrier='ELECTRICITY',
        installed_capacity_mw=installed_mw,
        energy_capacity_mwh=energy_mwh,
        provenance=provenance(),
    )


def generator_asset():
    return EnergyAsset(
        asset_id='g1',
        asset_kind='GENERATION',
        technology='GENERIC_SUPPLY',
        carrier='ELECTRICITY',
        installed_capacity_mw=10,
        provenance=provenance(),
    )


def test_storage_adequacy_matches_existing_vida_bess_dispatch_on_equivalent_case():
    base = base_request([1, 2], [4, 0])
    result = evaluate_storage_adequacy(
        StorageAdequacyRequest(base=base, storage=storage(2))
    )

    battery = BatterySpec(
        component_id='battery',
        revision=1,
        nominal_energy_kwh=10_000,
        charge_power_kw=5_000,
        discharge_power_kw=5_000,
        charge_efficiency=0.8,
        discharge_efficiency=0.9,
        soc_min=0.1,
        soc_max=0.9,
        initial_soc=0.1,
        reserve_soc=0.1,
        evidence_ids=['fixture'],
    )
    times = base.timestamps
    existing = simulate(
        SimulationInput(
            timestamps=times,
            pv_ac_kw=[4_000, 0],
            load_kw=[1_000, 2_000],
            grid_connected=False,
            battery=battery,
            strategy='OFF_GRID_LOAD_FOLLOWING',
            timestep_hours=1,
            time_basis='PARTIAL',
            timezone='UTC',
            input_source='TEST FIXTURE equivalent',
        )
    )

    assert result.after_storage.energy_deficit_mwh == pytest.approx(
        existing['annual']['unserved_kwh'] / 1000
    )
    assert result.storage_points[0].stored_energy_mwh == pytest.approx(
        existing['rows'][0]['stored_energy_kwh'] / 1000
    )
    assert result.final_stored_energy_mwh == pytest.approx(
        existing['final_stored_energy_kwh'] / 1000
    )


def test_storage_duration_matters_100mw_100mwh_is_not_100mw_600mwh():
    load = [100] * 6
    supply = [0] * 6
    short = evaluate_storage_adequacy(
        StorageAdequacyRequest(
            base=base_request(load, supply),
            storage=storage(
                6,
                energy_mwh=100,
                charge_mw=100,
                discharge_mw=100,
                charge_efficiency=1,
                discharge_efficiency=1,
                soc_min=0,
                soc_max=1,
                initial_soc=1,
            ),
        )
    )
    long = evaluate_storage_adequacy(
        StorageAdequacyRequest(
            base=base_request(load, supply),
            storage=storage(
                6,
                energy_mwh=600,
                charge_mw=100,
                discharge_mw=100,
                charge_efficiency=1,
                discharge_efficiency=1,
                soc_min=0,
                soc_max=1,
                initial_soc=1,
            ),
        )
    )

    assert short.after_storage.energy_deficit_mwh == pytest.approx(500)
    assert short.after_storage.lole_event_periods == 5
    assert long.after_storage.energy_deficit_mwh == 0
    assert long.after_storage.lole_event_periods == 0


def test_storage_charges_only_from_surplus_and_respects_power_energy_efficiency():
    result = evaluate_storage_adequacy(
        StorageAdequacyRequest(
            base=base_request([50, 100, 100], [100, 50, 50]),
            storage=storage(
                3,
                energy_mwh=100,
                charge_mw=20,
                discharge_mw=30,
                charge_efficiency=0.9,
                discharge_efficiency=0.8,
                soc_min=0,
                soc_max=1,
                initial_soc=0,
            ),
        )
    )
    first, second, third = result.storage_points
    assert first.charge_input_mwh == pytest.approx(20)
    assert first.stored_energy_mwh == pytest.approx(18)
    assert second.discharge_output_mwh == pytest.approx(14.4)
    assert second.stored_energy_mwh == pytest.approx(0)
    assert third.discharge_output_mwh == 0
    assert result.after_storage.energy_deficit_mwh == pytest.approx(85.6)


def test_storage_availability_and_capacity_retention_are_explicit():
    result = evaluate_storage_adequacy(
        StorageAdequacyRequest(
            base=base_request([50, 50], [0, 0]),
            storage=storage(
                2,
                energy_mwh=100,
                discharge_mw=100,
                charge_mw=0,
                charge_efficiency=1,
                discharge_efficiency=1,
                soc_min=0,
                soc_max=1,
                initial_soc=1,
                retention=0.5,
                availability=[False, True],
            ),
        )
    )
    assert result.storage_points[0].discharge_output_mwh == 0
    assert result.storage_points[1].discharge_output_mwh == pytest.approx(50)
    assert result.final_stored_energy_mwh == 0
    assert 'STORAGE_CAPACITY_RETENTION_DERATE_APPLIED' in result.warnings
    assert 'STORAGE_UNAVAILABLE_DURING_ONE_OR_MORE_INTERVALS' in result.warnings


def test_storage_request_reconciles_with_portfolio_identity_and_energy_capacity():
    portfolio = EnergyAssetPortfolio(
        portfolio_id='p',
        scenario_id='base',
        assets=[generator_asset(), storage_asset(10, 5)],
    )
    req = StorageAdequacyRequest(
        base=base_request([1], [0], portfolio=portfolio),
        storage=storage(1, energy_mwh=10),
    )
    assert req.storage.asset_id == 'b1'

    with pytest.raises(ValidationError, match='conflicts with portfolio'):
        StorageAdequacyRequest(
            base=base_request([1], [0], portfolio=portfolio),
            storage=storage(1, energy_mwh=20),
        )


def test_storage_request_rejects_availability_length_and_invalid_soc():
    with pytest.raises(ValidationError, match='availability length'):
        StorageAdequacyRequest(
            base=base_request([1, 1], [0, 0]),
            storage=storage(1),
        )

    with pytest.raises(ValidationError, match='soc_min < soc_max'):
        storage(1, soc_min=0.5, soc_max=0.5, initial_soc=0.5)
