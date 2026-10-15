from datetime import datetime, timedelta, timezone
import math

import pytest

from app.adapters.oemof_solph import (
    oemof_solph_dependency_available,
    oemof_solph_runtime_available,
    run_oemof_solph_planning,
)
from app.platform.planning import (
    CapacityExpansionRequest,
    PlanningCandidateAsset,
    PlanningDemandSeries,
    PlanningExistingAsset,
    PlanningPolicyConstraint,
    PlanningTransfer,
)


pytestmark = pytest.mark.skipif(
    not oemof_solph_runtime_available(),
    reason="oemof-solph/HiGHS runtime unavailable",
)


def hourly_year(year=2030):
    hours = 8784 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 8760
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(hours)]


def annual_request(
    *,
    year=2030,
    demand_mw=80.0,
    existing_capacity=40.0,
    existing_variable_cost=0.0,
    existing_fixed_cost=0.0,
    retirement_year=None,
    candidate_max=100.0,
    capex_per_mw=200.0,
    candidate_variable_cost=0.0,
    candidate_fixed_cost=0.0,
    discount_rate=0.0,
    lifetime_years=20.0,
    availability_fraction=None,
    availability_profile=None,
    fuel_cost_per_mwh_fuel=None,
    efficiency=None,
):
    timestamps = hourly_year(year)
    existing_assets = []
    if existing_capacity is not None:
        existing_assets.append(
            PlanningExistingAsset(
                asset_id="existing",
                technology="FIRM_EXISTING",
                carrier="ELECTRICITY",
                region="A",
                capacity_mw=existing_capacity,
                variable_opex_per_mwh=existing_variable_cost,
                fixed_opex_per_mw_year=existing_fixed_cost,
                retirement_year=retirement_year,
                source="ANALYTICAL FIXTURE",
            )
        )

    candidate = PlanningCandidateAsset(
        candidate_id="candidate",
        technology="FIRM_NEW",
        carrier="ELECTRICITY",
        region="A",
        maximum_new_capacity_mw=candidate_max,
        capex_per_mw=capex_per_mw,
        variable_opex_per_mwh=candidate_variable_cost,
        fixed_opex_per_mw_year=candidate_fixed_cost,
        fuel_cost_per_mwh_fuel=fuel_cost_per_mwh_fuel,
        efficiency=efficiency,
        availability_fraction=availability_fraction,
        availability_profile=availability_profile,
        lifetime_years=lifetime_years,
        construction_time_years=0,
        source="ANALYTICAL FIXTURE",
    )

    return CapacityExpansionRequest(
        study_id="plan.annual.runtime",
        scenario_id="base",
        currency="USD",
        discount_rate=discount_rate,
        planning_start_year=year,
        planning_end_year=year,
        existing_assets=existing_assets,
        candidate_assets=[candidate],
        demand=[
            PlanningDemandSeries(
                demand_id="load",
                region="A",
                carrier="ELECTRICITY",
                timestamps=timestamps,
                demand_mw=[demand_mw] * len(timestamps),
            )
        ],
        input_source="ANALYTICAL FIXTURE",
    )


def build_for(result, candidate_id="candidate"):
    return next(
        item for item in result.builds if item.candidate_id == candidate_id
    )


def test_runtime_dependency_probe_includes_highs():
    assert oemof_solph_dependency_available() is True
    assert oemof_solph_runtime_available() is True


def test_full_year_peak_gap_builds_exactly_required_firm_capacity():
    result = run_oemof_solph_planning(annual_request())

    assert result.status == "OPTIMAL"
    assert result.solver == "oemof.solph/HiGHS"
    assert result.solver_version == "oemof.solph=0.6.5;highspy=1.15.1"
    assert result.planning_year == 2030
    assert result.modeled_hours == pytest.approx(8760.0)

    build = build_for(result)
    assert build.build_year == 2030
    assert build.new_capacity_mw == pytest.approx(40.0, abs=1e-7)

    # capex 200 / 20 year lifetime at r=0 = 10 USD/MW-year.
    assert result.annualized_candidate_cost_per_mw["candidate"] == pytest.approx(
        10.0
    )
    assert result.objective_system_cost == pytest.approx(400.0, abs=1e-6)
    assert (
        result.objective_cost_basis
        == "ANNUALIZED_SINGLE_YEAR: candidate CAPEX annuity + candidate fixed "
        "OPEX + chronological variable/fuel costs + existing fixed OPEX"
    )
    assert result.solver_metadata["termination_condition"] == "optimal"
    assert result.solver_metadata["single_year_runtime"] is True


def test_full_year_dispatch_energy_closes_to_demand():
    result = run_oemof_solph_planning(annual_request())

    expected_demand = 80.0 * 8760
    assert result.dispatch_energy_mwh["existing"] == pytest.approx(
        40.0 * 8760,
        rel=1e-9,
    )
    assert result.dispatch_energy_mwh["candidate"] == pytest.approx(
        40.0 * 8760,
        rel=1e-9,
    )
    assert sum(result.dispatch_energy_mwh.values()) == pytest.approx(
        expected_demand,
        rel=1e-9,
    )
    assert result.solver_metadata["modeled_demand_mwh"] == pytest.approx(
        expected_demand
    )


def test_retirement_at_planning_year_removes_existing_capacity():
    result = run_oemof_solph_planning(
        annual_request(retirement_year=2030)
    )

    assert result.status == "OPTIMAL"
    assert build_for(result).new_capacity_mw == pytest.approx(80.0, abs=1e-7)
    assert result.retirements[0].asset_id == "existing"
    assert result.retirements[0].retirement_year == 2030
    assert "existing" not in result.dispatch_energy_mwh


def test_explicit_availability_profile_scales_investment_without_inventing_profile():
    profile = [0.5] * 8760
    result = run_oemof_solph_planning(
        annual_request(availability_profile=profile)
    )

    assert result.status == "OPTIMAL"
    assert build_for(result).new_capacity_mw == pytest.approx(80.0, abs=1e-6)
    assert result.dispatch_energy_mwh["candidate"] == pytest.approx(
        40.0 * 8760,
        rel=1e-8,
    )


def test_discounted_capex_uses_independent_annuity_identity():
    rate = 0.08
    capex = 1000.0
    lifetime = 20.0
    expected_annuity = capex * (
        rate * (1 + rate) ** lifetime
        / ((1 + rate) ** lifetime - 1)
    )

    result = run_oemof_solph_planning(
        annual_request(
            capex_per_mw=capex,
            lifetime_years=lifetime,
            discount_rate=rate,
        )
    )

    assert result.status == "OPTIMAL"
    assert result.annualized_candidate_cost_per_mw["candidate"] == pytest.approx(
        expected_annuity,
        rel=1e-10,
    )
    assert result.objective_system_cost == pytest.approx(
        40.0 * expected_annuity,
        rel=1e-8,
    )


def test_fuel_cost_is_converted_through_explicit_efficiency():
    result = run_oemof_solph_planning(
        annual_request(
            capex_per_mw=0,
            fuel_cost_per_mwh_fuel=20,
            efficiency=0.5,
        )
    )

    # Candidate is forced by the 40 MW capacity gap and therefore produces
    # 40 MW for all 8760 hours. Fuel cost becomes 20/0.5 = 40 USD/MWh output.
    expected = 40.0 * 8760 * 40.0
    assert result.status == "OPTIMAL"
    assert result.objective_system_cost == pytest.approx(expected, rel=1e-8)


def test_existing_fixed_opex_is_added_as_explicit_constant():
    result = run_oemof_solph_planning(
        annual_request(existing_fixed_cost=3.0)
    )

    assert result.status == "OPTIMAL"
    assert result.solver_metadata[
        "existing_fixed_opex_added_outside_solver"
    ] == pytest.approx(120.0)
    assert result.objective_system_cost == pytest.approx(520.0, abs=1e-6)


def test_undersized_portfolio_is_infeasible_not_fake_unserved_energy():
    result = run_oemof_solph_planning(
        annual_request(candidate_max=20.0)
    )

    assert result.status == "INFEASIBLE"
    assert result.objective_system_cost is None
    assert result.builds == []
    assert any(
        warning.startswith("OEMOF_SOLPH_TERMINATION:")
        for warning in result.warnings
    )


@pytest.mark.parametrize(
    ("mutator", "warning_code"),
    [
        (
            lambda req: req.model_copy(
                update={"planning_end_year": req.planning_start_year + 1}
            ),
            "MULTI_YEAR_RUNTIME_NOT_VALIDATED",
        ),
        (
            lambda req: req.model_copy(
                update={
                    "policy_constraints": [
                        PlanningPolicyConstraint(
                            constraint_id="firm",
                            metric="MIN_FIRM_CAPACITY",
                            lower_bound=80,
                            unit="MW",
                            source="TEST",
                        )
                    ]
                }
            ),
            "POLICY_CONSTRAINT_RUNTIME_NOT_VALIDATED",
        ),
        (
            lambda req: req.model_copy(
                update={
                    "candidate_assets": [
                        req.candidate_assets[0].model_copy(
                            update={
                                "maximum_new_energy_capacity_mwh": 100,
                                "capex_per_mwh": 50,
                            }
                        )
                    ]
                }
            ),
            "STORAGE_OPERATING_PARAMETERS_REQUIRED:candidate",
        ),
        (
            lambda req: req.model_copy(
                update={
                    "candidate_assets": [
                        req.candidate_assets[0].model_copy(
                            update={"construction_time_years": 1}
                        )
                    ]
                }
            ),
            "CONSTRUCTION_LEAD_TIME_RUNTIME_NOT_VALIDATED",
        ),
    ],
)
def test_unsupported_planning_features_return_explicit_out_of_scope(
    mutator,
    warning_code,
):
    result = run_oemof_solph_planning(mutator(annual_request()))

    assert result.status == "OUT_OF_SCOPE"
    assert result.objective_system_cost is None
    assert result.warnings == [warning_code]


def test_partial_year_chronology_is_out_of_scope():
    req = annual_request()
    demand = req.demand[0].model_copy(
        update={
            "timestamps": req.demand[0].timestamps[:24],
            "demand_mw": req.demand[0].demand_mw[:24],
        }
    )
    req = req.model_copy(update={"demand": [demand]})

    result = run_oemof_solph_planning(req)

    assert result.status == "OUT_OF_SCOPE"
    assert result.warnings == ["FULL_CALENDAR_YEAR_HOURLY_CHRONOLOGY_REQUIRED"]


def test_fuel_cost_without_efficiency_is_out_of_scope_not_inferred():
    result = run_oemof_solph_planning(
        annual_request(
            fuel_cost_per_mwh_fuel=20,
            efficiency=None,
        )
    )

    assert result.status == "OUT_OF_SCOPE"
    assert result.warnings == [
        "EFFICIENCY_REQUIRED_FOR_FUEL_COST:candidate"
    ]
