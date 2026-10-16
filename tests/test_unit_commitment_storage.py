from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.dispatch import (
    UnitCommitmentGeneratorSeries,
    UnitCommitmentRequest,
    UnitCommitmentStorageSeries,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.services.unit_commitment import run_unit_commitment


def provenance():
    return EnergyProvenance(
        source="UC STORAGE FIXTURE",
        source_quality="USER_PROVIDED",
        confidence="MEDIUM",
    )


def timestamps(n):
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(n)]


def generator(available, marginal_cost=0):
    return UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=available,
        marginal_cost_per_mwh=marginal_cost,
        minimum_stable_mw=0,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=0,
        initial_state_duration_hours=10,
        source="TEST",
    )


def storage(
    periods,
    *,
    energy_mwh=10,
    charge_mw=10,
    discharge_mw=10,
    charge_efficiency=0.8,
    discharge_efficiency=0.9,
    soc_min=0,
    soc_max=1,
    initial_soc=0,
    terminal_policy="FREE",
    terminal_soc=None,
    availability=None,
    throughput_cost=0,
):
    return UnitCommitmentStorageSeries(
        asset_id="b1",
        charge_capacity_mw=charge_mw,
        discharge_capacity_mw=discharge_mw,
        energy_capacity_mwh=energy_mwh,
        charge_efficiency=charge_efficiency,
        discharge_efficiency=discharge_efficiency,
        soc_min=soc_min,
        soc_max=soc_max,
        initial_soc=initial_soc,
        terminal_soc_policy=terminal_policy,
        terminal_soc=terminal_soc,
        availability=availability or [True] * periods,
        throughput_cost_per_mwh=throughput_cost,
        source="TEST",
    )


def portfolio(energy_mwh=10, storage_power_mw=10):
    return EnergyAssetPortfolio(
        portfolio_id="uc.storage.portfolio",
        scenario_id="base",
        assets=[
            EnergyAsset(
                asset_id="g1",
                asset_kind="GENERATION",
                technology="FIRM",
                carrier="ELECTRICITY",
                installed_capacity_mw=10,
                minimum_load_mw=0,
                provenance=provenance(),
            ),
            EnergyAsset(
                asset_id="b1",
                asset_kind="STORAGE",
                technology="LFP",
                carrier="ELECTRICITY",
                installed_capacity_mw=storage_power_mw,
                energy_capacity_mwh=energy_mwh,
                provenance=provenance(),
            ),
        ],
    )


def request(load, gen, batt, *, penalty=10000, energy_mwh=10):
    return UnitCommitmentRequest(
        study_id="uc.storage",
        scenario_id="base",
        timestamps=timestamps(len(load)),
        load_mw=load,
        generators=[gen],
        storages=[batt],
        timestep_hours=1,
        timezone="UTC",
        currency="USD",
        unserved_energy_penalty_per_mwh=penalty,
        portfolio=portfolio(energy_mwh=energy_mwh),
        input_source="TEST",
    )


def test_storage_uc_energy_conservation_and_efficiency_losses():
    result = run_unit_commitment(
        request(
            [0, 8],
            generator([10, 0]),
            storage(
                2,
                charge_efficiency=0.8,
                discharge_efficiency=0.9,
                initial_soc=0,
            ),
        )
    )

    assert result.method == "vida_pyomo_highs_unit_commitment_v2_storage"
    first, second = result.points
    assert first.storage_charge_mw_by_asset["b1"] == pytest.approx(10)
    assert first.storage_discharge_mw_by_asset["b1"] == pytest.approx(0)
    assert first.storage_energy_mwh_by_asset["b1"] == pytest.approx(8)
    assert first.storage_soc_by_asset["b1"] == pytest.approx(0.8)

    assert second.storage_charge_mw_by_asset["b1"] == pytest.approx(0)
    assert second.storage_discharge_mw_by_asset["b1"] == pytest.approx(7.2)
    assert second.storage_energy_mwh_by_asset["b1"] == pytest.approx(0)
    assert second.unserved_mw == pytest.approx(0.8)

    assert result.storage_charge_input_mwh_by_asset["b1"] == pytest.approx(10)
    assert result.storage_discharge_output_mwh_by_asset["b1"] == pytest.approx(7.2)
    assert result.storage_conversion_loss_mwh_by_asset["b1"] == pytest.approx(
        2.8
    )
    assert result.storage_final_soc_by_asset["b1"] == pytest.approx(0)


def test_storage_uc_never_charges_and_discharges_simultaneously():
    result = run_unit_commitment(
        request(
            [0, 5, 5],
            generator([10, 0, 10]),
            storage(
                3,
                charge_efficiency=1,
                discharge_efficiency=1,
                initial_soc=0.5,
            ),
        )
    )

    for point in result.points:
        charge = point.storage_charge_mw_by_asset["b1"]
        discharge = point.storage_discharge_mw_by_asset["b1"]
        assert not (charge > 1e-8 and discharge > 1e-8)


def test_storage_uc_equal_initial_terminal_soc_policy_is_enforced():
    result = run_unit_commitment(
        request(
            [0, 4],
            generator([10, 0]),
            storage(
                2,
                charge_efficiency=1,
                discharge_efficiency=1,
                initial_soc=0.5,
                terminal_policy="EQUAL_INITIAL",
            ),
        )
    )

    # Initial stored energy = 5 MWh. Charge 4 MWh then discharge 4 MWh,
    # finishing back at the initial 5 MWh.
    assert result.points[0].storage_charge_mw_by_asset["b1"] == pytest.approx(4)
    assert result.points[1].storage_discharge_mw_by_asset["b1"] == pytest.approx(
        4
    )
    assert result.storage_final_soc_by_asset["b1"] == pytest.approx(0.5)


def test_storage_uc_fixed_terminal_soc_is_enforced():
    result = run_unit_commitment(
        request(
            [0, 2],
            generator([10, 0]),
            storage(
                2,
                charge_efficiency=1,
                discharge_efficiency=1,
                initial_soc=0.2,
                terminal_policy="FIXED",
                terminal_soc=0.4,
            ),
        )
    )

    assert result.storage_final_soc_by_asset["b1"] == pytest.approx(0.4)


def test_storage_uc_availability_blocks_charge_and_discharge():
    result = run_unit_commitment(
        request(
            [0, 5],
            generator([10, 0]),
            storage(
                2,
                charge_efficiency=1,
                discharge_efficiency=1,
                initial_soc=0,
                availability=[False, True],
            ),
        )
    )

    assert result.points[0].storage_charge_mw_by_asset["b1"] == pytest.approx(0)
    assert result.points[1].storage_discharge_mw_by_asset["b1"] == pytest.approx(
        0
    )
    assert result.unserved_energy_mwh == pytest.approx(5)


def test_storage_uc_throughput_cost_reconciles_to_objective():
    result = run_unit_commitment(
        request(
            [0, 5],
            generator([10, 0]),
            storage(
                2,
                charge_efficiency=1,
                discharge_efficiency=1,
                initial_soc=0,
                throughput_cost=2,
            ),
        )
    )

    # 5 MWh charge + 5 MWh discharge at $2/MWh interface throughput.
    assert result.storage_throughput_cost == pytest.approx(20)
    assert result.total_cost == pytest.approx(20)


def test_storage_uc_portfolio_energy_capacity_conflict_is_rejected():
    with pytest.raises(
        ValidationError,
        match="energy capacity conflicts",
    ):
        UnitCommitmentRequest(
            study_id="uc.storage.bad",
            scenario_id="base",
            timestamps=timestamps(2),
            load_mw=[0, 1],
            generators=[generator([10, 10])],
            storages=[storage(2, energy_mwh=20)],
            timestep_hours=1,
            timezone="UTC",
            currency="USD",
            unserved_energy_penalty_per_mwh=10000,
            portfolio=portfolio(energy_mwh=10),
            input_source="TEST",
        )


def test_storage_uc_soc_validation_is_strict():
    with pytest.raises(ValidationError, match="soc_min < soc_max"):
        storage(1, soc_min=0.5, soc_max=0.5, initial_soc=0.5)

    with pytest.raises(ValidationError, match="FIXED terminal SOC"):
        storage(1, terminal_policy="FIXED", terminal_soc=None)


def test_storage_uc_does_not_claim_storage_reserve():
    result = run_unit_commitment(
        request(
            [0, 5],
            generator([10, 0]),
            storage(2, initial_soc=0.5),
        )
    )
    assert any(
        "Storage reserve provision is not modeled" in item
        for item in result.limitations
    )
