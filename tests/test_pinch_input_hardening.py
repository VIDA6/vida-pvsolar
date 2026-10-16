import math

import pytest
from pydantic import ValidationError

from app.platform.pinch import PinchAnalysisRequest, PinchStream
from app.services.pinch import evaluate_pinch_analysis


def hot(**updates):
    values = dict(
        stream_id="H1",
        stream_type="HOT",
        supply_temperature_k=450,
        target_temperature_k=350,
        heat_capacity_flow_kw_per_k=2,
        source="MEASURED PROCESS DATA",
        source_quality="MEASURED",
        confidence="HIGH",
    )
    values.update(updates)
    return PinchStream(**values)


def cold(**updates):
    values = dict(
        stream_id="C1",
        stream_type="COLD",
        supply_temperature_k=300,
        target_temperature_k=400,
        heat_capacity_flow_kw_per_k=1.5,
        source="PROCESS DESIGN DATA",
        source_quality="VERIFIED",
        confidence="MEDIUM",
    )
    values.update(updates)
    return PinchStream(**values)


def test_duplicate_stream_ids_are_rejected():
    with pytest.raises(ValidationError, match="Duplicate pinch stream_id"):
        PinchAnalysisRequest(
            study_id="pinch.dup",
            delta_t_min_k=20,
            streams=[
                hot(stream_id="same"),
                cold(stream_id="same"),
            ],
        )


@pytest.mark.parametrize("model", ["VARIABLE_CP", "PHASE_CHANGE"])
def test_unvalidated_thermal_models_fail_closed(model):
    with pytest.raises(
        ValidationError,
        match="CONSTANT_SENSIBLE_CP only",
    ):
        hot(thermal_model=model)


def test_nonfinite_stream_inputs_are_rejected():
    with pytest.raises(
        ValidationError,
        match="finite number",
    ):
        hot(heat_capacity_flow_kw_per_k=math.inf)


def test_nonfinite_delta_t_min_is_rejected():
    with pytest.raises(
        ValidationError,
        match="finite number",
    ):
        PinchAnalysisRequest(
            study_id="pinch.inf",
            delta_t_min_k=math.inf,
            streams=[hot(), cold()],
        )


def test_shifted_temperatures_must_remain_physically_positive():
    with pytest.raises(
        ValidationError,
        match="Shifted pinch temperatures must remain > 0 K",
    ):
        PinchAnalysisRequest(
            study_id="pinch.shifted.bad",
            delta_t_min_k=250,
            streams=[
                hot(
                    supply_temperature_k=120,
                    target_temperature_k=110,
                ),
                cold(
                    supply_temperature_k=100,
                    target_temperature_k=200,
                ),
            ],
        )


def test_calculated_result_carries_units_and_stream_provenance():
    result = evaluate_pinch_analysis(
        PinchAnalysisRequest(
            study_id="pinch.meta",
            delta_t_min_k=20,
            delta_t_min_source="CLIENT DESIGN BASIS",
            streams=[hot(), cold()],
        )
    )

    assert result.temperature_unit == "K"
    assert result.heat_duty_unit == "kW"
    assert result.heat_capacity_flow_unit == "kW/K"
    assert result.stream_provenance["H1"] == {
        "source": "MEASURED PROCESS DATA",
        "source_quality": "MEASURED",
        "confidence": "HIGH",
        "thermal_model": "CONSTANT_SENSIBLE_CP",
    }
    assert "DELTA_T_MIN_SOURCE_NOT_DECLARED" not in result.warnings


def test_missing_delta_t_source_and_unknown_confidence_are_visible_warnings():
    result = evaluate_pinch_analysis(
        PinchAnalysisRequest(
            study_id="pinch.warn",
            delta_t_min_k=20,
            streams=[
                hot(
                    source_quality="ASSUMED",
                    confidence="UNKNOWN",
                ),
                cold(),
            ],
        )
    )

    assert "DELTA_T_MIN_SOURCE_NOT_DECLARED" in result.warnings
    assert "ONE_OR_MORE_STREAM_CONFIDENCE_LEVELS_UNKNOWN" in result.warnings
    assert "ONE_OR_MORE_STREAMS_ASSUMED_OR_UNVERIFIED" in result.warnings


def test_hardening_does_not_change_known_heat_cascade_identity():
    result = evaluate_pinch_analysis(
        PinchAnalysisRequest(
            study_id="pinch.identity",
            delta_t_min_k=20,
            delta_t_min_source="ANALYTICAL FIXTURE",
            streams=[
                PinchStream(
                    stream_id="H1",
                    stream_type="HOT",
                    supply_temperature_k=453.15,
                    target_temperature_k=333.15,
                    heat_capacity_flow_kw_per_k=2.0,
                    source="ANALYTICAL FIXTURE",
                    source_quality="VERIFIED",
                    confidence="HIGH",
                ),
                PinchStream(
                    stream_id="H2",
                    stream_type="HOT",
                    supply_temperature_k=423.15,
                    target_temperature_k=353.15,
                    heat_capacity_flow_kw_per_k=1.0,
                    source="ANALYTICAL FIXTURE",
                    source_quality="VERIFIED",
                    confidence="HIGH",
                ),
                PinchStream(
                    stream_id="C1",
                    stream_type="COLD",
                    supply_temperature_k=293.15,
                    target_temperature_k=413.15,
                    heat_capacity_flow_kw_per_k=1.5,
                    source="ANALYTICAL FIXTURE",
                    source_quality="VERIFIED",
                    confidence="HIGH",
                ),
                PinchStream(
                    stream_id="C2",
                    stream_type="COLD",
                    supply_temperature_k=353.15,
                    target_temperature_k=433.15,
                    heat_capacity_flow_kw_per_k=2.0,
                    source="ANALYTICAL FIXTURE",
                    source_quality="VERIFIED",
                    confidence="HIGH",
                ),
            ],
        )
    )

    assert result.minimum_hot_utility_kw == pytest.approx(40)
    assert result.minimum_cold_utility_kw == pytest.approx(10)
    assert result.maximum_heat_recovery_kw == pytest.approx(300)
    assert result.energy_balance_residual_kw == pytest.approx(0, abs=1e-10)

