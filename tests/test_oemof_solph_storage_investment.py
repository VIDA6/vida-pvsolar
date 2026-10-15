from datetime import datetime, timedelta, timezone

import pytest

from app.adapters.oemof_solph import (
    oemof_solph_runtime_available,
    run_oemof_solph_planning,
)
from app.platform.planning import (
    CapacityExpansionRequest,
    PlanningCandidateAsset,
    PlanningDemandSeries,
    PlanningExistingAsset,
)


pytestmark = pytest.mark.skipif(
    not oemof_solph_runtime_available(),
    reason="oemof-solph/HiGHS runtime unavailable",
)


def hourly_year(year=2030):
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(8760)]


def storage_request(
    *,
    charge_efficiency=1.0,
    discharge_efficiency=1.0,
    power_capex=1000.0,
    energy_capex=500.0,
):
    timestamps = hourly_year()
    pv_profile = [1.0 if i % 2 == 0 else 0.0 for i in range(len(timestamps))]
    return CapacityExpansionRequest(
        study_id="plan.storage.runtime",
        scenario_id="base",
        currency="USD",
        discount_rate=0.0,
        planning_start_year=2030,
        planning_end_year=2030,
        existing_assets=[
            PlanningExistingAsset(
                asset_id="pv",
                technology="PV_REFERENCE",
                carrier="ELECTRICITY",
                region="A",
                capacity_mw=120,
                availability_profile=pv_profile,
                source="ANALYTICAL FIXTURE",
            )
        ],
        candidate_assets=[
            PlanningCandidateAsset(
                candidate_id="bess",
                technology="LFP",
                carrier="ELECTRICITY",
                region="A",
                maximum_new_capacity_mw=100,
                maximum_new_energy_capacity_mwh=100,
                capex_per_mw=power_capex,
                capex_per_mwh=energy_capex,
                variable_opex_per_mwh=0,
                fixed_opex_per_mw_year=0,
                storage_charge_efficiency=charge_efficiency,
                storage_discharge_efficiency=discharge_efficiency,
                storage_soc_min=0,
                storage_soc_max=1,
                storage_initial_soc=0,
                storage_loss_rate_per_hour=0,
                storage_terminal_policy="EQUAL_INITIAL",
                lifetime_years=10,
                construction_time_years=0,
                source="ANALYTICAL FIXTURE",
            )
        ],
        demand=[
            PlanningDemandSeries(
                demand_id="load",
                region="A",
                carrier="ELECTRICITY",
                timestamps=timestamps,
                demand_mw=[50.0] * len(timestamps),
            )
        ],
        input_source="ANALYTICAL FIXTURE",
    )


def build_for(result):
    return next(item for item in result.builds if item.candidate_id == "bess")


def test_storage_investment_builds_exact_50mw_50mwh_identity_case():
    result = run_oemof_solph_planning(storage_request())

    assert result.status == "OPTIMAL"
    build = build_for(result)
    assert build.new_capacity_mw == pytest.approx(50.0, abs=1e-6)
    assert build.new_energy_capacity_mwh == pytest.approx(50.0, abs=1e-6)

    assert result.annualized_candidate_cost_per_mw["bess"] == pytest.approx(100.0)
    assert result.annualized_candidate_energy_cost_per_mwh["bess"] == pytest.approx(50.0)
    assert result.objective_system_cost == pytest.approx(7500.0, abs=1e-4)
    assert result.solver_metadata["storage_candidate_count"] == 1


def test_storage_investment_reports_charge_discharge_and_terminal_soc():
    result = run_oemof_solph_planning(storage_request())

    expected_shifted_energy = 50.0 * 4380
    assert result.storage_charge_energy_mwh["bess"] == pytest.approx(
        expected_shifted_energy,
        rel=1e-8,
    )
    assert result.storage_discharge_energy_mwh["bess"] == pytest.approx(
        expected_shifted_energy,
        rel=1e-8,
    )
    assert result.dispatch_energy_mwh["bess"] == pytest.approx(
        expected_shifted_energy,
        rel=1e-8,
    )
    assert result.storage_final_soc_mwh["bess"] == pytest.approx(0.0, abs=1e-7)


def test_storage_efficiency_is_applied_to_chronological_energy_balance():
    result = run_oemof_solph_planning(
        storage_request(
            charge_efficiency=0.9,
            discharge_efficiency=0.9,
        )
    )

    assert result.status == "OPTIMAL"
    charge = result.storage_charge_energy_mwh["bess"]
    discharge = result.storage_discharge_energy_mwh["bess"]
    assert charge * 0.9 * 0.9 == pytest.approx(discharge, rel=1e-7)
    build = build_for(result)
    assert build.new_capacity_mw > 50
    assert build.new_energy_capacity_mwh > 50


def test_storage_objective_basis_names_power_and_energy_capex_separately():
    result = run_oemof_solph_planning(storage_request())

    assert result.objective_cost_basis.startswith(
        "ANNUALIZED_SINGLE_YEAR_WITH_STORAGE"
    )
    assert "storage energy CAPEX annuity" in result.objective_cost_basis
