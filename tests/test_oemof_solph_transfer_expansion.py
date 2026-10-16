from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.adapters.oemof_solph import (
    oemof_solph_runtime_available,
    run_oemof_solph_planning,
)
from app.platform.planning import (
    CapacityExpansionRequest,
    PlanningCandidateAsset,
    PlanningDemandSeries,
    PlanningExistingAsset,
    PlanningTransfer,
)


pytestmark = pytest.mark.skipif(
    not oemof_solph_runtime_available(),
    reason="oemof-solph/HiGHS runtime unavailable",
)


def hourly_year(year=2030):
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(8760)]


def transfer_request(
    *,
    demand_mw=50.0,
    existing_transfer_mw=20.0,
    maximum_new_transfer_mw=100.0,
    transfer_capex_per_mw=300.0,
    transfer_fixed_opex_per_mw_year=2.0,
    transfer_variable_opex_per_mwh=0.0,
    transfer_lifetime_years=30.0,
    transfer_efficiency=1.0,
):
    timestamps = hourly_year()
    return CapacityExpansionRequest(
        study_id="plan.transfer.runtime",
        scenario_id="base",
        currency="USD",
        discount_rate=0.0,
        planning_start_year=2030,
        planning_end_year=2030,
        existing_assets=[
            PlanningExistingAsset(
                asset_id="source.a",
                technology="FIRM_EXISTING",
                carrier="ELECTRICITY",
                region="A",
                capacity_mw=100.0,
                variable_opex_per_mwh=0.0,
                source="ANALYTICAL FIXTURE",
            )
        ],
        candidate_assets=[
            PlanningCandidateAsset(
                candidate_id="dummy.zero",
                technology="UNUSED_CANDIDATE",
                carrier="ELECTRICITY",
                region="A",
                maximum_new_capacity_mw=0.0,
                capex_per_mw=0.0,
                lifetime_years=20.0,
                construction_time_years=0.0,
                source="ANALYTICAL FIXTURE",
            )
        ],
        demand=[
            PlanningDemandSeries(
                demand_id="load.b",
                region="B",
                carrier="ELECTRICITY",
                timestamps=timestamps,
                demand_mw=[demand_mw] * len(timestamps),
            )
        ],
        transfers=[
            PlanningTransfer(
                transfer_id="A-B",
                carrier="ELECTRICITY",
                from_region="A",
                to_region="B",
                existing_capacity_mw=existing_transfer_mw,
                maximum_new_capacity_mw=maximum_new_transfer_mw,
                capex_per_mw=(
                    transfer_capex_per_mw
                    if maximum_new_transfer_mw > 0
                    else None
                ),
                fixed_opex_per_mw_year=transfer_fixed_opex_per_mw_year,
                variable_opex_per_mwh=transfer_variable_opex_per_mwh,
                lifetime_years=(
                    transfer_lifetime_years
                    if maximum_new_transfer_mw > 0
                    else None
                ),
                efficiency=transfer_efficiency,
            )
        ],
        input_source="ANALYTICAL FIXTURE",
    )


def test_transfer_expansion_requires_explicit_capex_and_lifetime():
    with pytest.raises(ValidationError, match="capex_per_mw"):
        PlanningTransfer(
            transfer_id="A-B",
            carrier="ELECTRICITY",
            from_region="A",
            to_region="B",
            existing_capacity_mw=0.0,
            maximum_new_capacity_mw=10.0,
            lifetime_years=30.0,
        )
    with pytest.raises(ValidationError, match="lifetime_years"):
        PlanningTransfer(
            transfer_id="A-B",
            carrier="ELECTRICITY",
            from_region="A",
            to_region="B",
            existing_capacity_mw=0.0,
            maximum_new_capacity_mw=10.0,
            capex_per_mw=100.0,
        )


def test_transfer_expansion_builds_exact_delivery_gap():
    result = run_oemof_solph_planning(transfer_request())

    assert result.status == "OPTIMAL"
    assert result.transfer_builds_mw["A-B"] == pytest.approx(30.0, abs=1e-7)
    assert result.transfer_energy_mwh["A-B"] == pytest.approx(
        50.0 * 8760,
        rel=1e-9,
    )
    assert result.annualized_transfer_cost_per_mw["A-B"] == pytest.approx(12.0)
    # New transfer: 30 MW * (300/30 + 2) = 360 USD/y.
    # Existing transfer fixed OPEX: 20 MW * 2 = 40 USD/y.
    assert result.objective_system_cost == pytest.approx(400.0, abs=1e-6)
    assert result.solver_metadata["transfer_count"] == 1
    assert result.solver_metadata["transfer_expansion_count"] == 1
    assert result.solver_metadata[
        "existing_transfer_fixed_opex_added_outside_solver"
    ] == pytest.approx(40.0)
    assert result.objective_cost_basis.startswith(
        "ANNUALIZED_SINGLE_YEAR_WITH_TRANSFERS"
    )


def test_transfer_efficiency_reconciles_sending_and_delivered_energy():
    result = run_oemof_solph_planning(
        transfer_request(
            existing_transfer_mw=0.0,
            transfer_efficiency=0.8,
        )
    )

    assert result.status == "OPTIMAL"
    assert result.transfer_builds_mw["A-B"] == pytest.approx(50.0, abs=1e-7)
    delivered = result.transfer_energy_mwh["A-B"]
    sent = result.dispatch_energy_mwh["source.a"]
    assert delivered == pytest.approx(50.0 * 8760, rel=1e-9)
    assert sent * 0.8 == pytest.approx(delivered, rel=1e-8)


def test_existing_transfer_capacity_without_expansion_can_be_infeasible():
    result = run_oemof_solph_planning(
        transfer_request(
            demand_mw=50.0,
            existing_transfer_mw=20.0,
            maximum_new_transfer_mw=0.0,
        )
    )

    assert result.status == "INFEASIBLE"
    assert result.transfer_builds_mw == {}


def test_transfer_variable_opex_is_charged_on_delivered_mwh():
    result = run_oemof_solph_planning(
        transfer_request(
            existing_transfer_mw=50.0,
            maximum_new_transfer_mw=0.0,
            transfer_fixed_opex_per_mw_year=0.0,
            transfer_variable_opex_per_mwh=3.0,
        )
    )

    assert result.status == "OPTIMAL"
    assert result.objective_system_cost == pytest.approx(
        50.0 * 8760 * 3.0,
        rel=1e-9,
    )

def test_transfer_rejects_zero_efficiency_and_duplicate_identifier():
    with pytest.raises(ValidationError, match="efficiency must be positive"):
        PlanningTransfer(
            transfer_id="A-B",
            carrier="ELECTRICITY",
            from_region="A",
            to_region="B",
            existing_capacity_mw=10.0,
            efficiency=0.0,
        )

    base = transfer_request()
    transfer = base.transfers[0]
    with pytest.raises(ValidationError, match="Duplicate planning transfer identifier"):
        CapacityExpansionRequest(
            **{
                **base.model_dump(exclude={"transfers"}),
                "transfers": [transfer, transfer],
            }
        )
