from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from app.platform.electrical_analysis import VoltageDropRequest
from app.services.electrical_analysis import calculate_voltage_drop


def test_e_g4_three_phase_hand_calculation_golden():
    """E-G4 independent analytical feeder check.

    Given:
      Vll = 400 V
      I = 100 A
      one-way L = 100 m = 0.1 km
      R = 0.2 ohm/km
      X = 0.08 ohm/km
      PF = 0.9 lagging

    Independent hand result:
      sin(phi) = sqrt(1 - 0.9^2) = 0.435889894354...
      dV = sqrt(3)*100*0.1*(0.2*0.9 + 0.08*0.435889894354...)
         = 3.7216782084456397 V
      dV% = 0.9304195521114099 %
    """
    request = VoltageDropRequest(
        calculation_id="calc.vdrop.eg4",
        phase_system="THREE_PHASE",
        nominal_voltage_v=400.0,
        current_a=100.0,
        length_m=100.0,
        resistance_ohm_per_km=0.2,
        reactance_ohm_per_km=0.08,
        power_factor=0.9,
        reactive_mode="LAGGING",
        source_reference_ids=["evidence.eg4.r", "evidence.eg4.x"],
    )

    result = calculate_voltage_drop(request)

    assert result.voltage_change_v == pytest.approx(
        3.7216782084456397,
        abs=1e-12,
    )
    assert result.voltage_change_percent == pytest.approx(
        0.9304195521114099,
        abs=1e-12,
    )
    assert result.receiving_voltage_v == pytest.approx(
        396.27832179155433,
        abs=1e-12,
    )
    assert result.formula.startswith("sqrt(3)")
    assert result.source_reference_ids == [
        "evidence.eg4.r",
        "evidence.eg4.x",
    ]


def test_e_g4_single_phase_resistive_known_case():
    """Independent closed-form case with PF=1 so the X term is exactly zero.

    dV = 2 * 20 A * 0.05 km * 0.5 ohm/km = 1.0 V.
    """
    result = calculate_voltage_drop(
        VoltageDropRequest(
            calculation_id="calc.vdrop.single",
            phase_system="SINGLE_PHASE",
            nominal_voltage_v=230.0,
            current_a=20.0,
            length_m=50.0,
            resistance_ohm_per_km=0.5,
            reactance_ohm_per_km=0.1,
            power_factor=1.0,
            reactive_mode="LAGGING",
        )
    )

    assert result.voltage_change_v == pytest.approx(1.0, abs=1e-12)
    assert result.reactance_component_v == pytest.approx(0.0, abs=1e-12)
    assert result.voltage_change_percent == pytest.approx(
        100.0 / 230.0,
        abs=1e-12,
    )


def test_e_g4_leading_reactive_component_uses_opposite_sign():
    base = dict(
        calculation_id="calc.vdrop.leading",
        phase_system="THREE_PHASE",
        nominal_voltage_v=400.0,
        current_a=100.0,
        length_m=100.0,
        resistance_ohm_per_km=0.0,
        reactance_ohm_per_km=0.2,
        power_factor=0.8,
    )

    lagging = calculate_voltage_drop(
        VoltageDropRequest(**base, reactive_mode="LAGGING")
    )
    leading = calculate_voltage_drop(
        VoltageDropRequest(**base, reactive_mode="LEADING")
    )

    assert lagging.voltage_change_v > 0
    assert leading.voltage_change_v < 0
    assert leading.voltage_change_v == pytest.approx(
        -lagging.voltage_change_v,
        abs=1e-12,
    )
    assert any("voltage rise" in warning for warning in leading.warnings)


def test_e_g4_resistance_and_reactance_components_close_exactly():
    result = calculate_voltage_drop(
        VoltageDropRequest(
            calculation_id="calc.vdrop.components",
            phase_system="THREE_PHASE",
            nominal_voltage_v=415.0,
            current_a=80.0,
            length_m=120.0,
            resistance_ohm_per_km=0.35,
            reactance_ohm_per_km=0.09,
            power_factor=0.85,
            reactive_mode="LAGGING",
        )
    )

    assert (
        result.resistance_component_v + result.reactance_component_v
    ) == pytest.approx(result.voltage_change_v, abs=1e-12)


@pytest.mark.parametrize(
    "updates",
    [
        {"nominal_voltage_v": 0.0},
        {"current_a": -1.0},
        {"length_m": -1.0},
        {"resistance_ohm_per_km": -0.1},
        {"power_factor": 0.0},
        {"power_factor": 1.01},
        {"reactance_ohm_per_km": math.inf},
    ],
)
def test_e_g4_invalid_or_nonphysical_inputs_fail_closed(updates):
    payload = dict(
        calculation_id="calc.vdrop.invalid",
        phase_system="THREE_PHASE",
        nominal_voltage_v=400.0,
        current_a=100.0,
        length_m=100.0,
        resistance_ohm_per_km=0.2,
        reactance_ohm_per_km=0.08,
        power_factor=0.9,
        reactive_mode="LAGGING",
    )
    payload.update(updates)

    with pytest.raises(ValidationError):
        VoltageDropRequest(**payload)


def test_e_g4_does_not_invent_code_limit_or_pass_fail_status():
    result = calculate_voltage_drop(
        VoltageDropRequest(
            calculation_id="calc.vdrop.no-code-inference",
            phase_system="THREE_PHASE",
            nominal_voltage_v=400.0,
            current_a=100.0,
            length_m=100.0,
            resistance_ohm_per_km=0.2,
            reactance_ohm_per_km=0.08,
            power_factor=0.9,
            reactive_mode="LAGGING",
        )
    )

    payload = result.model_dump(mode="json")
    assert "status" not in payload
    assert "pass" not in payload
    assert "limit_percent" not in payload
    assert any(
        "code limit" in assumption
        for assumption in result.assumptions
    )
