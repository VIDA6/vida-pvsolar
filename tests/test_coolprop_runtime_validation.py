import math

import pytest
from pydantic import ValidationError

from app.platform.thermal import FluidPropertyInput, FluidPropertyRequest
from app.services.thermophysical import (
    ThermophysicalPropertyError,
    coolprop_dependency_available,
    evaluate_fluid_properties,
)


pytestmark = pytest.mark.skipif(
    not coolprop_dependency_available(),
    reason="CoolProp runtime dependency unavailable",
)


def tp_request(fluid, temperature_k, pressure_pa):
    return FluidPropertyRequest(
        fluid=fluid,
        input_a=FluidPropertyInput(
            key="TEMPERATURE_K",
            value=temperature_k,
        ),
        input_b=FluidPropertyInput(
            key="PRESSURE_PA",
            value=pressure_pa,
        ),
        outputs=[
            "ENTHALPY_J_PER_KG",
            "ENTROPY_J_PER_KG_K",
            "DENSITY_KG_PER_M3",
            "SPECIFIC_HEAT_J_PER_KG_K",
        ],
    )


@pytest.mark.parametrize(
    ("fluid", "temperature_k", "pressure_pa", "expected_phase"),
    [
        ("Water", 300.0, 101325.0, "liquid"),
        ("Air", 300.0, 101325.0, "supercritical_gas"),
        ("R134a", 280.0, 200000.0, "gas"),
    ],
)
def test_coolprop_800_single_phase_runtime_returns_finite_si_properties(
    fluid,
    temperature_k,
    pressure_pa,
    expected_phase,
):
    result = evaluate_fluid_properties(
        tp_request(fluid, temperature_k, pressure_pa)
    )

    assert result.solver == "CoolProp"
    assert result.solver_version == "8.0.0"
    assert result.phase == expected_phase
    assert result.output_units == {
        "ENTHALPY_J_PER_KG": "J/kg",
        "ENTROPY_J_PER_KG_K": "J/(kg*K)",
        "DENSITY_KG_PER_M3": "kg/m^3",
        "SPECIFIC_HEAT_J_PER_KG_K": "J/(kg*K)",
    }
    assert all(math.isfinite(v) for v in result.values.values())
    assert result.values["DENSITY_KG_PER_M3"] > 0
    assert result.values["SPECIFIC_HEAT_J_PER_KG_K"] > 0
    assert "default reference state" in result.reference_state_note


def test_water_runtime_reference_range_at_300k_1atm():
    result = evaluate_fluid_properties(
        tp_request("Water", 300.0, 101325.0)
    )

    assert result.values["DENSITY_KG_PER_M3"] == pytest.approx(
        996.5569,
        rel=2e-5,
    )
    assert result.values["SPECIFIC_HEAT_J_PER_KG_K"] == pytest.approx(
        4180.636,
        rel=2e-5,
    )


@pytest.mark.parametrize(
    ("fluid", "temperature_k", "pressure_pa"),
    [
        ("Water", 300.0, 101325.0),
        ("Air", 300.0, 101325.0),
        ("R134a", 280.0, 200000.0),
    ],
)
def test_tp_to_ph_roundtrip_recovers_temperature_and_entropy(
    fluid,
    temperature_k,
    pressure_pa,
):
    forward = evaluate_fluid_properties(
        tp_request(fluid, temperature_k, pressure_pa)
    )
    enthalpy = forward.values["ENTHALPY_J_PER_KG"]

    backward = evaluate_fluid_properties(
        FluidPropertyRequest(
            fluid=fluid,
            input_a=FluidPropertyInput(
                key="PRESSURE_PA",
                value=pressure_pa,
            ),
            input_b=FluidPropertyInput(
                key="ENTHALPY_J_PER_KG",
                value=enthalpy,
            ),
            outputs=[
                "TEMPERATURE_K",
                "ENTROPY_J_PER_KG_K",
            ],
        )
    )

    assert backward.values["TEMPERATURE_K"] == pytest.approx(
        temperature_k,
        rel=2e-7,
        abs=2e-5,
    )
    assert backward.values["ENTROPY_J_PER_KG_K"] == pytest.approx(
        forward.values["ENTROPY_J_PER_KG_K"],
        rel=2e-7,
        abs=2e-5,
    )


def test_explicit_water_quality_boundary_distinguishes_saturated_liquid_and_vapor():
    def saturated_density(quality):
        result = evaluate_fluid_properties(
            FluidPropertyRequest(
                fluid="Water",
                input_a=FluidPropertyInput(
                    key="TEMPERATURE_K",
                    value=373.15,
                ),
                input_b=FluidPropertyInput(
                    key="QUALITY",
                    value=quality,
                ),
                outputs=[
                    "PRESSURE_PA",
                    "DENSITY_KG_PER_M3",
                    "ENTHALPY_J_PER_KG",
                ],
            )
        )
        assert result.phase == "twophase"
        return result

    liquid = saturated_density(0.0)
    vapor = saturated_density(1.0)

    assert liquid.values["PRESSURE_PA"] == pytest.approx(
        vapor.values["PRESSURE_PA"],
        rel=1e-12,
    )
    assert liquid.values["DENSITY_KG_PER_M3"] > 900
    assert vapor.values["DENSITY_KG_PER_M3"] < 1
    assert (
        liquid.values["ENTHALPY_J_PER_KG"]
        < vapor.values["ENTHALPY_J_PER_KG"]
    )


def test_unsupported_fluid_fails_with_normalized_scientific_error():
    with pytest.raises(
        ThermophysicalPropertyError,
        match="OUT_OF_DOMAIN_OR_UNSUPPORTED_STATE",
    ):
        evaluate_fluid_properties(
            tp_request("DefinitelyNotAFluid", 300.0, 101325.0)
        )


def test_physically_invalid_temperature_and_pressure_fail_before_solver():
    with pytest.raises(ValidationError, match="TEMPERATURE_K must be > 0"):
        FluidPropertyInput(
            key="TEMPERATURE_K",
            value=0,
        )

    with pytest.raises(ValidationError, match="PRESSURE_PA must be > 0"):
        FluidPropertyInput(
            key="PRESSURE_PA",
            value=-1,
        )


def test_quality_must_remain_dimensionless_zero_to_one():
    with pytest.raises(ValidationError, match="QUALITY must be between 0 and 1"):
        FluidPropertyInput(
            key="QUALITY",
            value=1.01,
        )
