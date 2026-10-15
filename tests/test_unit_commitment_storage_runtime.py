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
        source="UC STORAGE ANALYTICAL FIXTURE",
        source_quality="USER_PROVIDED",
        confidence="MEDIUM",
    )


def timestamps(periods):
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(periods)]


def generator(available, *, marginal_cost=1.0):
    return UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=list(available),
        marginal_cost_per_mwh=marginal_cost,
        minimum_stable_mw=0,
        startup_time_minutes=0,
        initial_committed=False,
        initial_dispatch_mw=0,
        initial_state_duration_hours=10,
        source="UC STORAGE ANALYTICAL FIXTURE",
    )


def storage(
    periods,
    *,
    charge_mw=100,
    discharge_mw=100,
    energy_mwh=100,
    charge_efficiency=0.9,
    discharge_efficiency=0.9,
    soc_min=0.0,
    soc_max=1.0,
    initial_soc=0.0,
    terminal_soc_policy="FREE",
    terminal_soc=None,
    availability=None,
    throughput_cost_per_mwh=0.0,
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
        terminal_soc_policy=terminal_soc_policy,
        terminal_soc=terminal_soc,
        availability=availability or [True] * periods,
        throughput_cost_per_mwh=throughput_cost_per_mwh,
        source="UC STORAGE ANALYTICAL FIXTURE",
    )


def portfolio(*, generator_mw=100, storage_mw=100, storage_mwh=100):
    return EnergyAssetPortfolio(
        portfolio_id="uc.storage.portfolio",
        scenario_id="base",
        assets=[
            EnergyAsset(
                asset_id="g1",
                asset_kind="GENERATION",
                technology="FIRM_GEN",
                carrier="ELECTRICITY",
                installed_capacity_mw=generator_mw,
                provenance=provenance(),
            ),
            EnergyAsset(
                asset_id="b1",
                asset_kind="STORAGE",
                technology="LFP",
                carrier="ELECTRICITY",
                installed_capacity_mw=storage_mw,
                energy_capacity_mwh=storage_mwh,
                provenance=provenance(),
            ),
        ],
    )


def request(load, gen_available, storage_spec, *, generator_mw=100, storage_mw=100, storage_mwh=100):
    return UnitCommitmentRequest(
        study_id="uc.storage.runtime",
        scenario_id="base",
        timestamps=timestamps(len(load)),
        load_mw=list(load),
        generators=[generator(gen_available)],
        storages=[storage_spec],
        reserves=[],
        timestep_hours=1,
        timezone="UTC",
        currency="USD",
        unserved_energy_penalty_per_mwh=10000,
        reserve_shortfall_penalty_per_mwh=0,
        portfolio=portfolio(
            generator_mw=generator_mw,
            storage_mw=storage_mw,
            storage_mwh=storage_mwh,
        ),
        input_source="UC STORAGE ANALYTICAL FIXTURE",
    )


def test_storage_uc_energy_conservation_with_charge_and_discharge_efficiency():
    spec = storage(
        2,
        charge_efficiency=0.9,
        discharge_efficiency=0.9,
        initial_soc=0.0,
    )
    result = run_unit_commitment(
        request(
            load=[0, 81],
            gen_available=[100, 0],
            storage_spec=spec,
        )
    )

    assert result.method == "vida_pyomo_highs_unit_commitment_v2_storage"
    assert result.unserved_energy_mwh == pytest.approx(0.0, abs=1e-8)

    p0, p1 = result.points
    assert p0.storage_charge_mw_by_asset["b1"] == pytest.approx(100.0)
    assert p0.storage_discharge_mw_by_asset["b1"] == pytest.approx(0.0)
    assert p0.storage_energy_mwh_by_asset["b1"] == pytest.approx(90.0)

    assert p1.storage_charge_mw_by_asset["b1"] == pytest.approx(0.0)
    assert p1.storage_discharge_mw_by_asset["b1"] == pytest.approx(81.0)
    assert p1.storage_energy_mwh_by_asset["b1"] == pytest.approx(0.0, abs=1e-8)

    assert result.storage_charge_input_mwh_by_asset["b1"] == pytest.approx(100.0)
    assert result.storage_discharge_output_mwh_by_asset["b1"] == pytest.approx(81.0)
    # 10 MWh charge loss + 9 MWh discharge loss.
    assert result.storage_conversion_loss_mwh_by_asset["b1"] == pytest.approx(19.0)
    assert result.storage_final_soc_by_asset["b1"] == pytest.approx(0.0, abs=1e-8)


def test_storage_uc_prevents_simultaneous_charge_and_discharge():
    result = run_unit_commitment(
        request(
            load=[0, 81],
            gen_available=[100, 0],
            storage_spec=storage(2),
        )
    )

    for point in result.points:
        charge = point.storage_charge_mw_by_asset["b1"]
        discharge = point.storage_discharge_mw_by_asset["b1"]
        assert min(charge, discharge) == pytest.approx(0.0, abs=1e-8)


def test_storage_uc_power_and_energy_limits_are_not_confused():
    spec = storage(
        1,
        charge_mw=100,
        discharge_mw=100,
        energy_mwh=10,
        charge_efficiency=1.0,
        discharge_efficiency=1.0,
        initial_soc=1.0,
    )
    result = run_unit_commitment(
        request(
            load=[50],
            gen_available=[0],
            storage_spec=spec,
            storage_mw=100,
            storage_mwh=10,
        )
    )

    assert result.points[0].storage_discharge_mw_by_asset["b1"] == pytest.approx(10.0)
    assert result.points[0].unserved_mw == pytest.approx(40.0)
    assert result.unserved_energy_mwh == pytest.approx(40.0)


def test_storage_uc_soc_minimum_is_respected():
    spec = storage(
        1,
        energy_mwh=100,
        charge_efficiency=1.0,
        discharge_efficiency=1.0,
        soc_min=0.2,
        soc_max=1.0,
        initial_soc=0.5,
    )
    result = run_unit_commitment(
        request(
            load=[40],
            gen_available=[0],
            storage_spec=spec,
        )
    )

    assert result.points[0].storage_discharge_mw_by_asset["b1"] == pytest.approx(30.0)
    assert result.points[0].storage_soc_by_asset["b1"] == pytest.approx(0.2)
    assert result.points[0].unserved_mw == pytest.approx(10.0)


def test_storage_uc_availability_blocks_dispatch_even_with_energy_available():
    spec = storage(
        2,
        charge_efficiency=1.0,
        discharge_efficiency=1.0,
        initial_soc=1.0,
        availability=[True, False],
    )
    result = run_unit_commitment(
        request(
            load=[0, 50],
            gen_available=[0, 0],
            storage_spec=spec,
        )
    )

    assert result.points[1].storage_discharge_mw_by_asset["b1"] == pytest.approx(0.0)
    assert result.points[1].unserved_mw == pytest.approx(50.0)


def test_storage_uc_equal_initial_terminal_policy_closes_soc():
    spec = storage(
        2,
        charge_efficiency=1.0,
        discharge_efficiency=1.0,
        initial_soc=0.2,
        terminal_soc_policy="EQUAL_INITIAL",
    )
    result = run_unit_commitment(
        request(
            load=[0, 50],
            gen_available=[100, 0],
            storage_spec=spec,
        )
    )

    assert result.points[0].storage_charge_mw_by_asset["b1"] == pytest.approx(50.0)
    assert result.points[1].storage_discharge_mw_by_asset["b1"] == pytest.approx(50.0)
    assert result.storage_final_soc_by_asset["b1"] == pytest.approx(0.2)


def test_storage_uc_fixed_terminal_policy_is_enforced():
    spec = storage(
        2,
        charge_efficiency=1.0,
        discharge_efficiency=1.0,
        initial_soc=0.1,
        terminal_soc_policy="FIXED",
        terminal_soc=0.3,
    )
    result = run_unit_commitment(
        request(
            load=[0, 0],
            gen_available=[100, 100],
            storage_spec=spec,
        )
    )

    assert result.storage_final_soc_by_asset["b1"] == pytest.approx(0.3)
    assert sum(result.storage_charge_input_mwh_by_asset.values()) == pytest.approx(20.0)


def test_storage_uc_throughput_cost_reconciles_objective():
    spec = storage(
        2,
        charge_efficiency=0.9,
        discharge_efficiency=0.9,
        initial_soc=0.0,
        throughput_cost_per_mwh=2.0,
    )
    result = run_unit_commitment(
        request(
            load=[0, 81],
            gen_available=[100, 0],
            storage_spec=spec,
        )
    )

    assert result.storage_throughput_cost == pytest.approx((100 + 81) * 2)
    assert result.variable_cost == pytest.approx(100.0)
    assert result.total_cost == pytest.approx(462.0)


def test_storage_uc_energy_capacity_must_match_portfolio_asset():
    with pytest.raises(ValidationError, match="energy capacity conflicts"):
        request(
            load=[0, 10],
            gen_available=[100, 0],
            storage_spec=storage(2, energy_mwh=50),
            storage_mwh=100,
        )


def test_storage_reserve_is_not_silently_claimed():
    result = run_unit_commitment(
        request(
            load=[0, 81],
            gen_available=[100, 0],
            storage_spec=storage(2),
        )
    )
    assert any(
        "Storage reserve provision is not modeled" in limitation
        for limitation in result.limitations
    )
