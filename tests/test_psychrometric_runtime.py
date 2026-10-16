import pytest
from pydantic import ValidationError

from app.platform.thermal import PsychrometricStateRequest
from app.services.thermophysical import evaluate_psychrometric_state


def state(t_c, rh, pressure=101325.0):
    return evaluate_psychrometric_state(
        PsychrometricStateRequest(
            dry_bulb_temperature_k=t_c + 273.15,
            relative_humidity_fraction=rh,
            pressure_pa=pressure,
            source="PSYCHROMETRIC TEST FIXTURE",
        )
    )


def test_coolprop_humid_air_state_regression_30c_50rh():
    result = state(30.0, 0.5)

    assert result.dry_bulb_temperature_k == pytest.approx(303.15)
    assert result.relative_humidity_fraction == pytest.approx(0.5)
    assert result.humidity_ratio_kg_water_per_kg_dry_air == pytest.approx(
        0.01337258655974562,
        rel=1e-7,
    )
    assert result.dew_point_temperature_k == pytest.approx(
        291.6008253667626,
        abs=1e-6,
    )
    assert result.wet_bulb_temperature_k == pytest.approx(
        295.1508778718497,
        abs=1e-6,
    )
    assert result.enthalpy_j_per_kg_dry_air == pytest.approx(
        64355.67707062224,
        rel=1e-7,
    )
    assert result.specific_volume_m3_per_kg_dry_air == pytest.approx(
        0.8769559270109655,
        rel=1e-7,
    )
    assert result.solver == "CoolProp"
    assert "PsychroLib" in result.validation_reference


def test_ashrae_psychrolib_reference_example_is_cross_validated():
    result = state(40.0, 0.14)

    # PsychroLib 2.5.0 test suite cites ASHRAE Handbook Fundamentals:
    # approximately 20 C wet bulb, 7 C dew point, W=0.0065 kg/kg,
    # h=56.7 kJ/kg dry air and v=0.896 m3/kg dry air.
    assert result.wet_bulb_temperature_k - 273.15 == pytest.approx(20.0, abs=0.1)
    assert result.dew_point_temperature_k - 273.15 == pytest.approx(7.0, abs=0.6)
    assert result.humidity_ratio_kg_water_per_kg_dry_air == pytest.approx(
        0.0065,
        abs=0.0002,
    )
    assert result.enthalpy_j_per_kg_dry_air == pytest.approx(56700.0, abs=300.0)
    assert result.specific_volume_m3_per_kg_dry_air == pytest.approx(
        0.896,
        abs=0.01,
    )


def test_psychrolib_wet_bulb_reference_case_7c_61rh():
    result = state(7.0, 0.61, pressure=100000.0)
    assert result.wet_bulb_temperature_k - 273.15 == pytest.approx(
        3.92667433781955,
        abs=0.02,
    )


@pytest.mark.parametrize("rh", [0.0, -0.1, 1.0001])
def test_relative_humidity_outside_supported_state_contract_is_rejected(rh):
    with pytest.raises(ValidationError):
        PsychrometricStateRequest(
            dry_bulb_temperature_k=303.15,
            relative_humidity_fraction=rh,
            pressure_pa=101325.0,
            source="INVALID TEST FIXTURE",
        )


def test_psychrometric_result_does_not_claim_hvac_process_simulation():
    result = state(25.0, 0.5)
    limitations = " ".join(result.limitations).lower()
    assert "air-mixing" in limitations
    assert "humidification" in limitations
    assert "dynamic hvac" in limitations
