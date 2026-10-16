from __future__ import annotations

import pytest

from app.platform.civil import (
    BallastOverturningRequest,
    BallastSlidingRequest,
    FootingBearingRequest,
    RationalDrainageRequest,
    TerrainGridRequest,
)
from app.services.civil import (
    analyze_terrain_d8,
    ballast_overturning_screen,
    ballast_sliding_screen,
    footing_bearing_screen,
    rational_peak_flow,
)


def test_c_g1_footing_bearing_known_case():
    result = footing_bearing_screen(
        FootingBearingRequest(
            calculation_id="civil.cg1",
            vertical_load_n=300_000.0,
            footing_width_m=2.0,
            footing_length_m=1.5,
            allowable_bearing_pressure_pa=150_000.0,
            design_basis="Synthetic golden allowable-bearing fixture",
            source_reference_ids=["soil.allowable.cg1"],
        )
    )

    assert result.footing_area_m2 == pytest.approx(3.0)
    assert result.applied_bearing_pressure_pa == pytest.approx(100_000.0)
    assert result.required_area_m2 == pytest.approx(2.0)
    assert result.utilization_fraction == pytest.approx(2.0 / 3.0)
    assert result.status == "PASS"


def test_c_g1_without_allowable_pressure_stays_not_checked():
    result = footing_bearing_screen(
        FootingBearingRequest(
            calculation_id="civil.cg1.no_allowable",
            vertical_load_n=300_000.0,
            footing_width_m=2.0,
            footing_length_m=1.5,
            allowable_bearing_pressure_pa=None,
            design_basis="Geometry and load only; geotechnical limit absent",
        )
    )

    assert result.applied_bearing_pressure_pa == pytest.approx(100_000.0)
    assert result.required_area_m2 is None
    assert result.utilization_fraction is None
    assert result.status == "NOT_CHECKED"


def test_c_g2_ballast_sliding_known_case():
    result = ballast_sliding_screen(
        BallastSlidingRequest(
            calculation_id="civil.cg2",
            horizontal_force_n=10_000.0,
            ballast_weight_n=40_000.0,
            friction_coefficient=0.4,
            minimum_factor=1.5,
            design_basis="Synthetic golden sliding basis",
            source_reference_ids=["friction.cg2"],
        )
    )

    assert result.friction_resistance_n == pytest.approx(16_000.0)
    assert result.factor_of_safety == pytest.approx(1.6)
    assert result.status == "PASS"


def test_c_g2_no_acceptance_factor_stays_not_checked():
    result = ballast_sliding_screen(
        BallastSlidingRequest(
            calculation_id="civil.cg2.no_limit",
            horizontal_force_n=10_000.0,
            ballast_weight_n=40_000.0,
            friction_coefficient=0.4,
            minimum_factor=None,
            design_basis="No acceptance criterion supplied",
        )
    )

    assert result.factor_of_safety == pytest.approx(1.6)
    assert result.status == "NOT_CHECKED"


def test_c_g3_ballast_overturning_known_case():
    result = ballast_overturning_screen(
        BallastOverturningRequest(
            calculation_id="civil.cg3",
            horizontal_force_n=5_000.0,
            force_height_m=1.2,
            ballast_weight_n=20_000.0,
            resisting_arm_m=0.6,
            minimum_factor=1.5,
            design_basis="Synthetic golden overturning basis",
            source_reference_ids=["geometry.cg3"],
        )
    )

    assert result.overturning_moment_nm == pytest.approx(6_000.0)
    assert result.resisting_moment_nm == pytest.approx(12_000.0)
    assert result.factor_of_safety == pytest.approx(2.0)
    assert result.status == "PASS"


def test_c_g3_no_acceptance_factor_stays_not_checked():
    result = ballast_overturning_screen(
        BallastOverturningRequest(
            calculation_id="civil.cg3.no_limit",
            horizontal_force_n=5_000.0,
            force_height_m=1.2,
            ballast_weight_n=20_000.0,
            resisting_arm_m=0.6,
            minimum_factor=None,
            design_basis="No acceptance criterion supplied",
        )
    )

    assert result.factor_of_safety == pytest.approx(2.0)
    assert result.status == "NOT_CHECKED"


def _terrain_fixture() -> TerrainGridRequest:
    return TerrainGridRequest(
        terrain_id="terrain.cg4",
        elevations_m=[
            [12.0, 11.0, 10.0],
            [11.0, 10.0, 8.0],
            [10.0, 9.0, 7.0],
        ],
        cell_size_m=10.0,
        source_reference_ids=["dem.synthetic.cg4"],
    )


def test_c_g4_synthetic_terrain_has_known_d8_flow_and_slope():
    result = analyze_terrain_d8(_terrain_fixture())
    by_cell = {(cell.row, cell.col): cell for cell in result.cells}

    center = by_cell[(1, 1)]
    assert center.status == "DRAINS"
    assert (center.flow_to_row, center.flow_to_col) == (2, 2)
    assert center.slope_fraction == pytest.approx(
        3.0 / (10.0 * 2.0**0.5),
        rel=1e-12,
    )

    upper_left = by_cell[(0, 0)]
    assert (upper_left.flow_to_row, upper_left.flow_to_col) == (1, 1)
    assert upper_left.slope_fraction == pytest.approx(
        2.0 / (10.0 * 2.0**0.5),
        rel=1e-12,
    )

    sink = by_cell[(2, 2)]
    assert sink.status == "SINK_OR_FLAT"
    assert sink.flow_to_row is None
    assert sink.flow_to_col is None
    assert sink.slope_fraction == pytest.approx(0.0)


def test_c_g4_terrain_analysis_is_deterministic():
    first = analyze_terrain_d8(_terrain_fixture()).model_dump(mode="json")
    second = analyze_terrain_d8(_terrain_fixture()).model_dump(mode="json")
    assert first == second


def test_c_g5_rational_method_known_case():
    result = rational_peak_flow(
        RationalDrainageRequest(
            calculation_id="civil.cg5",
            runoff_coefficient=0.8,
            rainfall_intensity_mm_per_h=90.0,
            catchment_area_m2=10_000.0,
            source_reference_ids=[
                "rainfall.intensity.cg5",
                "runoff.coefficient.cg5",
            ],
        )
    )

    # Q = C * i * A
    # i = 90 mm/h = 0.09 / 3600 m/s
    # Q = 0.8 * (0.09 / 3600) * 10000 = 0.2 m3/s
    assert result.peak_flow_m3_s == pytest.approx(0.2, abs=1e-15)
    assert result.formula == "Q = C * i * A"
    assert "Rainfall intensity" in result.assumptions[0]


def test_civil_outputs_do_not_claim_geotechnical_or_hydraulic_design():
    bearing = footing_bearing_screen(
        FootingBearingRequest(
            calculation_id="civil.boundary.bearing",
            vertical_load_n=100_000.0,
            footing_width_m=1.0,
            footing_length_m=1.0,
            design_basis="Boundary fixture",
        )
    )
    drainage = rational_peak_flow(
        RationalDrainageRequest(
            calculation_id="civil.boundary.drainage",
            runoff_coefficient=0.5,
            rainfall_intensity_mm_per_h=50.0,
            catchment_area_m2=1000.0,
        )
    )

    bearing_text = " ".join(bearing.limitations).lower()
    drainage_text = " ".join(drainage.limitations).lower()

    assert "settlement" in bearing_text
    assert "groundwater" in bearing_text
    assert "hydraulic capacity" in drainage_text
    assert "flood-level" in drainage_text
