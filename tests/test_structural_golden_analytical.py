from __future__ import annotations

import pytest

from app.platform.structural import (
    PVTableUpliftRequest,
    SectionPropertyRequest,
    SimplySupportedBeamUDLRequest,
    StabilityCheckRequest,
    ThermalExpansionRequest,
)
from app.services.structural import (
    pv_table_uniform_uplift,
    section_properties,
    simply_supported_beam_udl,
    stability_check,
    thermal_free_expansion,
)


def test_s_g1_simply_supported_beam_matches_hand_solution():
    """w=1000 N/m, L=4 m, E=200 GPa, I=8e-6 m4.

    Hand solution:
      R1=R2=wL/2=2000 N
      Mmax=wL^2/8=2000 N.m
      dmax=5wL^4/(384EI)=0.0020833333333333333 m
    """
    result = simply_supported_beam_udl(
        SimplySupportedBeamUDLRequest(
            calculation_id="struct.sg1",
            span_m=4.0,
            uniform_load_n_per_m=1000.0,
            elastic_modulus_pa=200e9,
            second_moment_m4=8e-6,
            source_reference_ids=["evidence.sg1.E", "evidence.sg1.I"],
        )
    )

    assert result.reaction_left_n == pytest.approx(2000.0, abs=1e-12)
    assert result.reaction_right_n == pytest.approx(2000.0, abs=1e-12)
    assert result.max_moment_nm == pytest.approx(2000.0, abs=1e-12)
    assert result.max_deflection_m == pytest.approx(
        0.0020833333333333333,
        abs=1e-15,
    )
    assert result.source_reference_ids == ["evidence.sg1.E", "evidence.sg1.I"]


@pytest.mark.parametrize(
    ("section_request", "expected"),
    [
        (
            SectionPropertyRequest(
                section_id="rect",
                kind="RECTANGLE",
                width_m=0.2,
                height_m=0.3,
            ),
            {
                "area": 0.06,
                "ix": 0.00045,
                "iy": 0.0002,
                "sx": 0.003,
                "sy": 0.002,
                "rx": 0.08660254037844385,
                "ry": 0.05773502691896259,
            },
        ),
        (
            SectionPropertyRequest(
                section_id="rhs",
                kind="RHS",
                width_m=0.2,
                height_m=0.1,
                thickness_m=0.01,
            ),
            {
                "area": 0.0056000000000000025,
                "ix": 8.98666666666667e-06,
                "iy": 2.7786666666666673e-05,
                "sx": 0.00017973333333333338,
                "sy": 0.00027786666666666673,
                "rx": 0.0400594795867583,
                "ry": 0.0704407890494191,
            },
        ),
        (
            SectionPropertyRequest(
                section_id="chs",
                kind="CHS",
                diameter_m=0.1,
                thickness_m=0.005,
            ),
            {
                "area": 0.0014922565104551523,
                "ix": 1.6881151774523898e-06,
                "iy": 1.6881151774523898e-06,
                "sx": 3.3762303549047795e-05,
                "sy": 3.3762303549047795e-05,
                "rx": 0.033634060117684265,
                "ry": 0.033634060117684265,
            },
        ),
        (
            SectionPropertyRequest(
                section_id="i",
                kind="I_SECTION",
                flange_width_m=0.2,
                overall_height_m=0.3,
                flange_thickness_m=0.02,
                web_thickness_m=0.01,
            ),
            {
                "area": 0.0106,
                "ix": 0.00017171333333333328,
                "iy": 2.668833333333334e-05,
                "sx": 0.0011447555555555552,
                "sy": 0.00026688333333333336,
                "rx": 0.12727674991600935,
                "ry": 0.050177358395968645,
            },
        ),
    ],
)
def test_s_g3_section_properties_match_closed_form_values(section_request, expected):
    result = section_properties(section_request)

    assert result.area_m2 == pytest.approx(expected["area"], rel=1e-12)
    assert result.ix_m4 == pytest.approx(expected["ix"], rel=1e-12)
    assert result.iy_m4 == pytest.approx(expected["iy"], rel=1e-12)
    assert result.section_modulus_x_m3 == pytest.approx(expected["sx"], rel=1e-12)
    assert result.section_modulus_y_m3 == pytest.approx(expected["sy"], rel=1e-12)
    assert result.radius_gyration_x_m == pytest.approx(expected["rx"], rel=1e-12)
    assert result.radius_gyration_y_m == pytest.approx(expected["ry"], rel=1e-12)


def test_s_g4_pv_table_uniform_uplift_force_resultant_and_reactions():
    result = pv_table_uniform_uplift(
        PVTableUpliftRequest(
            calculation_id="struct.sg4",
            table_width_m=4.0,
            table_length_m=6.0,
            uplift_pressure_pa=800.0,
            left_support_x_m=0.5,
            right_support_x_m=3.5,
            source_reference_ids=["weather.wind.pressure.sg4"],
        )
    )

    assert result.area_m2 == pytest.approx(24.0)
    assert result.total_uplift_n == pytest.approx(19200.0)
    assert result.resultant_x_m == pytest.approx(2.0)
    assert result.resultant_y_m == pytest.approx(3.0)
    assert result.left_support_uplift_demand_n == pytest.approx(9600.0)
    assert result.right_support_uplift_demand_n == pytest.approx(9600.0)
    assert (
        result.left_support_uplift_demand_n
        + result.right_support_uplift_demand_n
    ) == pytest.approx(result.total_uplift_n)


def test_s_g5_sliding_and_overturning_known_case_with_explicit_limits():
    result = stability_check(
        StabilityCheckRequest(
            calculation_id="struct.sg5",
            horizontal_force_n=2000.0,
            vertical_weight_n=10000.0,
            friction_coefficient=0.4,
            force_height_m=1.5,
            resisting_arm_m=0.6,
            minimum_sliding_factor=1.5,
            minimum_overturning_factor=1.5,
            design_basis="Synthetic golden basis: minimum factors supplied explicitly",
            source_reference_ids=["basis.sg5"],
        )
    )

    assert result.friction_resistance_n == pytest.approx(4000.0)
    assert result.sliding_factor == pytest.approx(2.0)
    assert result.resisting_moment_nm == pytest.approx(6000.0)
    assert result.overturning_moment_nm == pytest.approx(3000.0)
    assert result.overturning_factor == pytest.approx(2.0)
    assert result.sliding_status == "PASS"
    assert result.overturning_status == "PASS"


def test_s_g5_without_explicit_acceptance_factors_stays_not_checked():
    result = stability_check(
        StabilityCheckRequest(
            calculation_id="struct.sg5.no_limits",
            horizontal_force_n=2000.0,
            vertical_weight_n=10000.0,
            friction_coefficient=0.4,
            force_height_m=1.5,
            resisting_arm_m=0.6,
            design_basis="Forces only; no acceptance criteria supplied",
        )
    )

    assert result.sliding_factor == pytest.approx(2.0)
    assert result.overturning_factor == pytest.approx(2.0)
    assert result.sliding_status == "NOT_CHECKED"
    assert result.overturning_status == "NOT_CHECKED"


def test_s_g6_free_thermal_expansion_known_case_does_not_invent_force():
    result = thermal_free_expansion(
        ThermalExpansionRequest(
            calculation_id="struct.sg6",
            thermal_expansion_per_k=12e-6,
            length_m=10.0,
            delta_temperature_k=40.0,
            restraint_model="FREE",
            source_reference_ids=["material.alpha.sg6"],
        )
    )

    assert result.free_expansion_m == pytest.approx(0.0048, abs=1e-15)
    assert result.thermal_force_n is None
    assert result.status == "FREE_EXPANSION_ONLY"


def test_s_g6_undefined_restraint_requires_restraint_model_for_force():
    result = thermal_free_expansion(
        ThermalExpansionRequest(
            calculation_id="struct.sg6.undefined",
            thermal_expansion_per_k=12e-6,
            length_m=10.0,
            delta_temperature_k=-20.0,
            restraint_model="UNDEFINED",
        )
    )

    assert result.free_expansion_m == pytest.approx(-0.0024, abs=1e-15)
    assert result.thermal_force_n is None
    assert result.status == "RESTRAINT_REQUIRED_FOR_FORCE"
    assert any("not calculated" in item for item in result.limitations)
