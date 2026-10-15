import pytest

from app.platform.pinch import PinchAnalysisRequest, PinchStream
from app.services.pinch import evaluate_pinch_analysis


def analytical_four_stream_case():
    return PinchAnalysisRequest(
        study_id="pinch.runtime.analytical",
        delta_t_min_k=20,
        streams=[
            PinchStream(
                stream_id="H1",
                stream_type="HOT",
                supply_temperature_k=453.15,
                target_temperature_k=333.15,
                heat_capacity_flow_kw_per_k=2.0,
                source="ANALYTICAL FIXTURE",
            ),
            PinchStream(
                stream_id="H2",
                stream_type="HOT",
                supply_temperature_k=423.15,
                target_temperature_k=353.15,
                heat_capacity_flow_kw_per_k=1.0,
                source="ANALYTICAL FIXTURE",
            ),
            PinchStream(
                stream_id="C1",
                stream_type="COLD",
                supply_temperature_k=293.15,
                target_temperature_k=413.15,
                heat_capacity_flow_kw_per_k=1.5,
                source="ANALYTICAL FIXTURE",
            ),
            PinchStream(
                stream_id="C2",
                stream_type="COLD",
                supply_temperature_k=353.15,
                target_temperature_k=433.15,
                heat_capacity_flow_kw_per_k=2.0,
                source="ANALYTICAL FIXTURE",
            ),
        ],
        assumptions=[
            "constant sensible-heat CP",
            "symmetric temperature shifting",
        ],
    )


def test_problem_table_heat_cascade_matches_hand_calculation():
    result = evaluate_pinch_analysis(analytical_four_stream_case())

    assert result.status == "CALCULATED"
    assert result.total_hot_duty_kw == pytest.approx(310.0)
    assert result.total_cold_duty_kw == pytest.approx(340.0)
    assert result.minimum_hot_utility_kw == pytest.approx(40.0)
    assert result.minimum_cold_utility_kw == pytest.approx(10.0)
    assert result.maximum_heat_recovery_kw == pytest.approx(300.0)
    assert result.energy_balance_residual_kw == pytest.approx(0.0, abs=1e-10)

    assert [x.interval_heat_kw for x in result.intervals] == pytest.approx(
        [0.0, -15.0, -25.0, 30.0, 10.0, -30.0]
    )
    assert [x.unadjusted_cascade_kw for x in result.cascade] == pytest.approx(
        [0.0, 0.0, -15.0, -40.0, -10.0, 0.0, -30.0]
    )
    assert [x.adjusted_cascade_kw for x in result.cascade] == pytest.approx(
        [40.0, 40.0, 25.0, 0.0, 30.0, 40.0, 10.0]
    )


def test_pinch_temperature_reconstructs_hot_and_cold_process_temperatures():
    result = evaluate_pinch_analysis(analytical_four_stream_case())

    assert len(result.pinch_points) == 1
    pinch = result.pinch_points[0]
    assert pinch.shifted_temperature_k == pytest.approx(363.15)
    assert pinch.hot_process_temperature_k == pytest.approx(373.15)
    assert pinch.cold_process_temperature_k == pytest.approx(353.15)
    assert (
        pinch.hot_process_temperature_k - pinch.cold_process_temperature_k
        == pytest.approx(20.0)
    )


def test_active_stream_sets_follow_shifted_temperature_intervals():
    result = evaluate_pinch_analysis(analytical_four_stream_case())

    first = result.intervals[0]
    assert first.active_hot_stream_ids == ["H1"]
    assert first.active_cold_stream_ids == ["C2"]
    assert first.hot_cp_kw_per_k == pytest.approx(2.0)
    assert first.cold_cp_kw_per_k == pytest.approx(2.0)

    third = result.intervals[2]
    assert third.active_hot_stream_ids == ["H1", "H2"]
    assert third.active_cold_stream_ids == ["C1", "C2"]
    assert third.net_cp_kw_per_k == pytest.approx(-0.5)


def test_maximum_heat_recovery_closes_from_both_hot_and_cold_sides():
    result = evaluate_pinch_analysis(analytical_four_stream_case())

    from_hot = result.total_hot_duty_kw - result.minimum_cold_utility_kw
    from_cold = result.total_cold_duty_kw - result.minimum_hot_utility_kw
    assert from_hot == pytest.approx(300.0)
    assert from_cold == pytest.approx(300.0)
    assert result.maximum_heat_recovery_kw == pytest.approx(from_hot)


def test_pinch_runtime_requires_both_hot_and_cold_streams():
    hot_only = PinchAnalysisRequest(
        study_id="pinch.hot.only.runtime",
        delta_t_min_k=10,
        streams=[
            PinchStream(
                stream_id="H1",
                stream_type="HOT",
                supply_temperature_k=450,
                target_temperature_k=350,
                heat_capacity_flow_kw_per_k=2,
                source="TEST",
            ),
            PinchStream(
                stream_id="H2",
                stream_type="HOT",
                supply_temperature_k=420,
                target_temperature_k=360,
                heat_capacity_flow_kw_per_k=1,
                source="TEST",
            ),
        ],
    )

    with pytest.raises(ValueError, match="COLD_STREAM_REQUIRED"):
        evaluate_pinch_analysis(hot_only)


def test_no_hidden_phase_change_or_network_synthesis_claim():
    result = evaluate_pinch_analysis(analytical_four_stream_case())
    joined = " ".join(result.limitations).lower()

    assert "phase change" in joined
    assert "variable cp" in joined
    assert "heat-exchanger network design" in joined
