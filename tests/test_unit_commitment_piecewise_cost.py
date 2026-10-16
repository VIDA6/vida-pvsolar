from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.dispatch import (
    PiecewiseGenerationCostCurve,
    PiecewiseGenerationCostPoint,
    UnitCommitmentGeneratorSeries,
    UnitCommitmentRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.services.unit_commitment import run_unit_commitment


def curve():
    return PiecewiseGenerationCostCurve(
        points=[
            PiecewiseGenerationCostPoint(
                power_mw=0,
                cumulative_variable_cost_per_hour=0,
            ),
            PiecewiseGenerationCostPoint(
                power_mw=50,
                cumulative_variable_cost_per_hour=500,
            ),
            PiecewiseGenerationCostPoint(
                power_mw=100,
                cumulative_variable_cost_per_hour=1500,
            ),
        ],
        source="ANALYTICAL COST CURVE",
    )


def request(load=75, variable_om=0):
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100],
        marginal_cost_per_mwh=999,  # deliberately ignored by curve
        piecewise_cost_curve=curve(),
        variable_om_per_mwh=variable_om,
        minimum_stable_mw=0,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=75,
        initial_state_duration_hours=10,
        source="TEST",
    )
    return UnitCommitmentRequest(
        study_id="uc.piecewise",
        scenario_id="base",
        timestamps=[datetime(2030, 1, 1, tzinfo=timezone.utc)],
        load_mw=[load],
        generators=[generator],
        timestep_hours=1,
        timezone="UTC",
        currency="USD",
        unserved_energy_penalty_per_mwh=10000,
        portfolio=EnergyAssetPortfolio(
            portfolio_id="p",
            scenario_id="base",
            assets=[
                EnergyAsset(
                    asset_id="g1",
                    asset_kind="GENERATION",
                    technology="THERMAL",
                    carrier="ELECTRICITY",
                    installed_capacity_mw=100,
                    minimum_load_mw=0,
                    provenance=EnergyProvenance(
                        source="TEST",
                        source_quality="USER_PROVIDED",
                        confidence="MEDIUM",
                    ),
                )
            ],
        ),
        input_source="TEST",
    )


def test_piecewise_cost_uses_incremental_segments_not_scalar_marginal_cost():
    result = run_unit_commitment(request(load=75))

    # First 50 MW at $10/MWh = $500.
    # Next 25 MW at $20/MWh = $500.
    assert result.variable_cost == pytest.approx(1000)
    assert result.total_cost == pytest.approx(1000)
    assert result.points[0].dispatch_mw_by_asset["g1"] == pytest.approx(75)
    assert result.method == "vida_pyomo_highs_unit_commitment_v3_piecewise"
    assert (
        "SCALAR_MARGINAL_COST_IGNORED_FOR_PIECEWISE_CURVE:g1"
        in result.warnings
    )


def test_piecewise_cost_adds_variable_om_without_double_counting_curve():
    result = run_unit_commitment(request(load=75, variable_om=2))

    assert result.variable_cost == pytest.approx(1150)
    assert result.total_cost == pytest.approx(1150)


def test_piecewise_curve_breakpoints_must_be_strictly_increasing():
    with pytest.raises(
        ValidationError,
        match="strictly increasing",
    ):
        PiecewiseGenerationCostCurve(
            points=[
                PiecewiseGenerationCostPoint(
                    power_mw=0,
                    cumulative_variable_cost_per_hour=0,
                ),
                PiecewiseGenerationCostPoint(
                    power_mw=50,
                    cumulative_variable_cost_per_hour=500,
                ),
                PiecewiseGenerationCostPoint(
                    power_mw=50,
                    cumulative_variable_cost_per_hour=600,
                ),
            ],
            source="BAD",
        )


def test_piecewise_curve_must_be_convex_for_current_incremental_runtime():
    with pytest.raises(
        ValidationError,
        match="incremental generation cost must be nondecreasing",
    ):
        PiecewiseGenerationCostCurve(
            points=[
                PiecewiseGenerationCostPoint(
                    power_mw=0,
                    cumulative_variable_cost_per_hour=0,
                ),
                PiecewiseGenerationCostPoint(
                    power_mw=50,
                    cumulative_variable_cost_per_hour=1000,
                ),
                PiecewiseGenerationCostPoint(
                    power_mw=100,
                    cumulative_variable_cost_per_hour=1500,
                ),
            ],
            source="NONCONVEX",
        )


def test_piecewise_curve_must_cover_maximum_available_power():
    with pytest.raises(
        ValidationError,
        match="must cover maximum available_mw",
    ):
        UnitCommitmentGeneratorSeries(
            asset_id="g1",
            available_mw=[100],
            marginal_cost_per_mwh=1,
            piecewise_cost_curve=PiecewiseGenerationCostCurve(
                points=[
                    PiecewiseGenerationCostPoint(
                        power_mw=0,
                        cumulative_variable_cost_per_hour=0,
                    ),
                    PiecewiseGenerationCostPoint(
                        power_mw=50,
                        cumulative_variable_cost_per_hour=500,
                    ),
                ],
                source="SHORT",
            ),
            source="TEST",
        )


def test_piecewise_runtime_does_not_claim_automatic_heat_rate_conversion():
    result = run_unit_commitment(request())
    joined = " ".join(result.limitations).lower()
    assert "piecewise fuel-input/heat-rate curves are not yet converted" in joined
