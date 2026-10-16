from datetime import datetime, timedelta, timezone

import pytest

from app.platform.dispatch import (
    ReserveRequirementSeries,
    UnitCommitmentGeneratorSeries,
    UnitCommitmentRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.services.unit_commitment import (
    UnitCommitmentRuntimeError,
    run_unit_commitment,
    unit_commitment_runtime_available,
)


pytestmark = pytest.mark.skipif(
    not unit_commitment_runtime_available(),
    reason="Pyomo/HiGHS runtime unavailable",
)


def provenance():
    return EnergyProvenance(
        source="UC ANALYTICAL FIXTURE",
        source_quality="USER_PROVIDED",
        confidence="MEDIUM",
    )


def portfolio(minimum_load_mw=0.0):
    return EnergyAssetPortfolio(
        portfolio_id="uc.portfolio",
        scenario_id="base",
        assets=[
            EnergyAsset(
                asset_id="g1",
                plant_id="plant",
                unit_id="u1",
                asset_kind="GENERATION",
                technology="FIRM_THERMAL",
                carrier="ELECTRICITY",
                installed_capacity_mw=100,
                available_capacity_mw=100,
                minimum_load_mw=minimum_load_mw,
                provenance=provenance(),
            )
        ],
    )


def times(n):
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(n)]


def request_for(
    *,
    load,
    generator,
    reserves=None,
    minimum_load_mw=0.0,
    unserved_penalty=10000.0,
    reserve_penalty=5000.0,
):
    return UnitCommitmentRequest(
        study_id="uc.runtime",
        scenario_id="base",
        timestamps=times(len(load)),
        load_mw=load,
        generators=[generator],
        reserves=reserves or [],
        timestep_hours=1,
        timezone="UTC",
        currency="USD",
        unserved_energy_penalty_per_mwh=unserved_penalty,
        reserve_shortfall_penalty_per_mwh=reserve_penalty,
        portfolio=portfolio(minimum_load_mw),
        input_source="UC ANALYTICAL FIXTURE",
    )


def test_startup_min_up_shutdown_and_cost_identity():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100, 100, 100, 100],
        marginal_cost_per_mwh=2,
        variable_om_per_mwh=0,
        no_load_cost_per_hour=10,
        startup_cost=100,
        shutdown_cost=25,
        minimum_stable_mw=20,
        minimum_up_time_hours=2,
        minimum_down_time_hours=0,
        startup_time_minutes=0,
        initial_committed=False,
        initial_dispatch_mw=0,
        initial_state_duration_hours=10,
        source="fixture",
    )
    result = run_unit_commitment(
        request_for(
            load=[0, 50, 50, 0],
            generator=generator,
            minimum_load_mw=20,
        )
    )

    assert result.method == "vida_pyomo_highs_unit_commitment_v1"
    assert result.solver_name == "HiGHS/Pyomo"
    assert result.solver_version == "1.15.1"
    assert result.solver_metadata["pyomo_version"] == "6.10.1"

    assert [p.committed_by_asset["g1"] for p in result.points] == [
        False,
        True,
        True,
        False,
    ]
    assert [p.startup_by_asset["g1"] for p in result.points] == [
        False,
        True,
        False,
        False,
    ]
    assert [p.shutdown_by_asset["g1"] for p in result.points] == [
        False,
        False,
        False,
        True,
    ]
    assert [p.dispatch_mw_by_asset["g1"] for p in result.points] == pytest.approx(
        [0, 50, 50, 0]
    )

    assert result.variable_cost == pytest.approx(200)
    assert result.no_load_cost == pytest.approx(20)
    assert result.startup_cost == pytest.approx(100)
    assert result.shutdown_cost == pytest.approx(25)
    assert result.unserved_energy_mwh == pytest.approx(0)
    assert result.total_cost == pytest.approx(345)
    assert sum(p.production_cost for p in result.points) == pytest.approx(
        result.total_cost
    )


def test_ramp_limit_creates_exact_unserved_energy():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100, 100],
        marginal_cost_per_mwh=0,
        minimum_stable_mw=0,
        ramp_up_mw_per_min=0.5,  # 30 MW/h
        ramp_down_mw_per_min=100,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=40,
        initial_state_duration_hours=10,
        source="fixture",
    )
    result = run_unit_commitment(
        request_for(
            load=[40, 100],
            generator=generator,
            unserved_penalty=1000,
        )
    )

    assert result.points[0].dispatch_mw_by_asset["g1"] == pytest.approx(40)
    assert result.points[1].dispatch_mw_by_asset["g1"] == pytest.approx(70)
    assert result.points[1].unserved_mw == pytest.approx(30)
    assert result.unserved_energy_mwh == pytest.approx(30)
    assert result.unserved_energy_cost == pytest.approx(30000)
    assert result.total_cost == pytest.approx(30000)


def test_spinning_reserve_uses_headroom_and_reports_shortfall():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100, 100],
        marginal_cost_per_mwh=1,
        minimum_stable_mw=0,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=50,
        initial_state_duration_hours=10,
        can_provide_spinning_reserve=True,
        source="fixture",
    )
    reserves = [
        ReserveRequirementSeries(
            reserve_type="SPINNING_UP",
            required_mw=[30, 60],
        )
    ]
    result = run_unit_commitment(
        request_for(
            load=[50, 50],
            generator=generator,
            reserves=reserves,
            reserve_penalty=1000,
        )
    )

    assert result.points[0].reserve_mw_by_type["SPINNING_UP"] == pytest.approx(
        30
    )
    assert result.points[0].reserve_shortfall_mw_by_type[
        "SPINNING_UP"
    ] == pytest.approx(0)
    assert result.points[1].reserve_mw_by_type["SPINNING_UP"] == pytest.approx(
        50
    )
    assert result.points[1].reserve_shortfall_mw_by_type[
        "SPINNING_UP"
    ] == pytest.approx(10)
    assert result.reserve_shortfall_mwh_by_type[
        "SPINNING_UP"
    ] == pytest.approx(10)
    assert result.reserve_shortfall_cost == pytest.approx(10000)


def test_load_following_down_is_limited_by_minimum_stable_headroom():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100],
        marginal_cost_per_mwh=1,
        minimum_stable_mw=20,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=50,
        initial_state_duration_hours=10,
        can_provide_load_following_down=True,
        source="fixture",
    )
    reserves = [
        ReserveRequirementSeries(
            reserve_type="LOAD_FOLLOWING_DOWN",
            required_mw=[40],
        )
    ]
    result = run_unit_commitment(
        request_for(
            load=[50],
            generator=generator,
            reserves=reserves,
            minimum_load_mw=20,
            reserve_penalty=1000,
        )
    )

    assert result.points[0].reserve_mw_by_type[
        "LOAD_FOLLOWING_DOWN"
    ] == pytest.approx(30)
    assert result.points[0].reserve_shortfall_mw_by_type[
        "LOAD_FOLLOWING_DOWN"
    ] == pytest.approx(10)


def test_initial_minimum_down_obligation_is_enforced():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100, 100, 100],
        marginal_cost_per_mwh=0,
        minimum_stable_mw=0,
        minimum_down_time_hours=2,
        startup_time_minutes=0,
        initial_committed=False,
        initial_dispatch_mw=0,
        initial_state_duration_hours=0,
        source="fixture",
    )
    result = run_unit_commitment(
        request_for(
            load=[50, 50, 50],
            generator=generator,
            unserved_penalty=1000,
        )
    )

    assert [p.committed_by_asset["g1"] for p in result.points] == [
        False,
        False,
        True,
    ]
    assert result.unserved_energy_mwh == pytest.approx(100)


def test_noninteger_min_up_time_is_conservatively_rounded_with_warning():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100, 100],
        marginal_cost_per_mwh=1,
        minimum_stable_mw=0,
        minimum_up_time_hours=1.5,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=10,
        initial_state_duration_hours=10,
        source="fixture",
    )
    result = run_unit_commitment(
        request_for(load=[10, 10], generator=generator)
    )

    assert any(
        warning.startswith("MINIMUM_UP_TIME_HOURS_ROUNDED_UP_TO_TIMESTEP")
        for warning in result.warnings
    )


def test_nonzero_startup_time_is_fail_closed():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100],
        marginal_cost_per_mwh=1,
        minimum_stable_mw=0,
        startup_time_minutes=30,
        initial_committed=False,
        initial_dispatch_mw=0,
        source="fixture",
    )
    with pytest.raises(
        UnitCommitmentRuntimeError,
        match="STARTUP_TRAJECTORY_NOT_VALIDATED",
    ):
        run_unit_commitment(request_for(load=[50], generator=generator))


def test_regulation_reserve_is_fail_closed_until_validated():
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100],
        marginal_cost_per_mwh=1,
        minimum_stable_mw=0,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=50,
        initial_state_duration_hours=10,
        source="fixture",
    )
    reserves = [
        ReserveRequirementSeries(
            reserve_type="REGULATION_UP",
            required_mw=[10],
        )
    ]
    with pytest.raises(
        UnitCommitmentRuntimeError,
        match="REGULATION_RESERVE_NOT_VALIDATED",
    ):
        run_unit_commitment(
            request_for(
                load=[50],
                generator=generator,
                reserves=reserves,
            )
        )
