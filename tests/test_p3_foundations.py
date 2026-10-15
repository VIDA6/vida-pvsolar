from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.measurement_verification import (
    MVModelPerformanceRequest,
    MVStudyDefinition,
    NonRoutineAdjustment,
)
from app.platform.pinch import PinchAnalysisRequest, PinchStream
from app.platform.production_impact import ProductionImpactRequest
from app.platform.reliability_cost import (
    InterruptionCostContext,
    ReliabilityCostRequest,
)
from app.services.measurement_verification import (
    assess_mv_readiness,
    evaluate_mv_model_performance,
)
from app.services.pinch import assess_pinch_foundation
from app.services.production_impact import evaluate_production_impact
from app.services.reliability_cost import evaluate_reliability_cost


def test_pinch_foundation_calculates_stream_duties_but_not_pinch_targets():
    result = assess_pinch_foundation(
        PinchAnalysisRequest(
            study_id="pinch",
            delta_t_min_k=10,
            streams=[
                PinchStream(
                    stream_id="H1",
                    stream_type="HOT",
                    supply_temperature_k=450,
                    target_temperature_k=350,
                    heat_capacity_flow_kw_per_k=2,
                    source="TEST FIXTURE",
                ),
                PinchStream(
                    stream_id="C1",
                    stream_type="COLD",
                    supply_temperature_k=300,
                    target_temperature_k=380,
                    heat_capacity_flow_kw_per_k=1.5,
                    source="TEST FIXTURE",
                ),
            ],
        )
    )

    assert result.status == "FOUNDATION_ONLY"
    assert result.total_hot_duty_kw == pytest.approx(200)
    assert result.total_cold_duty_kw == pytest.approx(120)
    assert result.data_sufficient_for_future_heat_cascade is True
    assert "minimum_hot_utility_kw" in result.required_future_outputs
    assert any("no heat cascade" in x.lower() for x in result.limitations)


def test_pinch_foundation_requires_correct_hot_and_cold_stream_directions():
    with pytest.raises(ValidationError, match="HOT stream"):
        PinchStream(
            stream_id="bad",
            stream_type="HOT",
            supply_temperature_k=350,
            target_temperature_k=400,
            heat_capacity_flow_kw_per_k=1,
            source="fixture",
        )


def test_pinch_foundation_reports_missing_cold_stream_as_blocker():
    result = assess_pinch_foundation(
        PinchAnalysisRequest(
            study_id="pinch.hot.only",
            delta_t_min_k=10,
            streams=[
                PinchStream(
                    stream_id="H1",
                    stream_type="HOT",
                    supply_temperature_k=450,
                    target_temperature_k=350,
                    heat_capacity_flow_kw_per_k=2,
                    source="fixture",
                ),
                PinchStream(
                    stream_id="H2",
                    stream_type="HOT",
                    supply_temperature_k=420,
                    target_temperature_k=360,
                    heat_capacity_flow_kw_per_k=1,
                    source="fixture",
                ),
            ],
        )
    )
    assert result.data_sufficient_for_future_heat_cascade is False
    assert "COLD_STREAM_REQUIRED" in result.blockers


def test_mv_metrics_use_explicit_residual_and_degrees_of_freedom_convention():
    result = evaluate_mv_model_performance(
        MVModelPerformanceRequest(
            study_id="mv",
            observed=[100, 120, 80, 100],
            predicted=[90, 110, 90, 100],
            fitted_parameter_count=1,
            unit="kWh",
            source="TEST FIXTURE",
        )
    )

    # residuals = [10, 10, -10, 0], dof=3, mean=100
    assert result.degrees_of_freedom == 3
    assert result.mean_observed == pytest.approx(100)
    assert result.cvrmse_percent == pytest.approx((300 / 3) ** 0.5)
    assert result.nmbe_percent == pytest.approx((10 / 3) / 100 * 100)
    assert result.status == "CALCULATED_NOT_VERIFIED"
    assert "no automatic compliance threshold" in result.convention


def test_mv_metrics_fail_when_mean_observed_is_zero():
    with pytest.raises(ValueError, match="mean observed value is zero"):
        evaluate_mv_model_performance(
            MVModelPerformanceRequest(
                study_id="mv.zero",
                observed=[0, 0],
                predicted=[0, 0],
                fitted_parameter_count=0,
                unit="kWh",
                source="fixture",
            )
        )


def test_mv_readiness_never_claims_verified_savings():
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    study = MVStudyDefinition(
        study_id="mv.ready",
        baseline_start=start,
        baseline_end=start + timedelta(days=365),
        reporting_start=start + timedelta(days=366),
        reporting_end=start + timedelta(days=731),
        baseline_source="meter",
        reporting_source="meter",
        weather_normalization_method="caller-defined regression",
        non_routine_adjustments=[
            NonRoutineAdjustment(
                adjustment_id="nra1",
                amount=10,
                unit="kWh",
                rationale="explicit process change",
                source="operator record",
            )
        ],
        savings_uncertainty_method="caller-defined interval",
    )
    result = assess_mv_readiness(study)

    assert result.status == "FOUNDATION_ONLY"
    assert result.verified_savings_claim_allowed is False
    assert result.blockers == []


def _impact():
    return evaluate_production_impact(
        ProductionImpactRequest(
            study_id="impact",
            carrier="ELECTRICITY",
            energy_deficit_mwh=5,
            deficit_duration_hours=1,
            mapping_method="DOWNTIME_RATE",
            production_rate_units_per_hour=10,
            economic_value_per_unit=100,
            economic_value_basis="CONTRIBUTION_MARGIN",
            currency="USD",
            source="TEST FIXTURE",
        )
    )


def test_voll_without_method_remains_data_method_gap():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.none",
            unserved_energy_mwh=5,
            expected_unserved_energy_mwh=20,
            context=InterruptionCostContext(
                customer_type="industrial",
                industry="steel",
                process="mill",
            ),
            currency="USD",
        )
    )

    assert result.status == "DATA_METHOD_GAP"
    assert result.event_cost is None
    assert result.expected_interruption_cost is None
    assert "NO_CREDIBLE_INTERRUPTION_COST_METHOD_OR_VALUE_SUPPLIED" in result.warnings


def test_user_supplied_voll_requires_source_and_calculates_event_and_expected_cost():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.user",
            unserved_energy_mwh=5,
            expected_unserved_energy_mwh=20,
            context=InterruptionCostContext(customer_type="industrial"),
            user_supplied_voll_per_mwh=2000,
            user_supplied_voll_source="CLIENT STUDY",
            currency="USD",
        )
    )

    assert result.status == "USER_SUPPLIED_VOLL"
    assert result.event_cost == pytest.approx(10000)
    assert result.expected_interruption_cost == pytest.approx(40000)
    assert result.effective_voll_per_mwh == pytest.approx(2000)


def test_user_supplied_voll_without_source_is_rejected():
    with pytest.raises(ValidationError, match="must be supplied together"):
        ReliabilityCostRequest(
            study_id="voll.bad",
            unserved_energy_mwh=5,
            context=InterruptionCostContext(),
            user_supplied_voll_per_mwh=1000,
            currency="USD",
        )


def test_production_impact_value_is_event_specific_and_not_auto_extrapolated():
    impact = _impact()
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.impact",
            unserved_energy_mwh=5,
            expected_unserved_energy_mwh=20,
            context=InterruptionCostContext(
                customer_type="industrial",
                industry="factory",
            ),
            production_impact=impact,
            currency="USD",
        )
    )

    assert result.status == "PRODUCTION_IMPACT_DERIVED"
    assert result.event_cost == pytest.approx(1000)
    assert result.effective_voll_per_mwh == pytest.approx(200)
    assert result.expected_interruption_cost is None
    assert (
        "EXPECTED_INTERRUPTION_COST_NOT_EXTRAPOLATED_WITHOUT_EXPLICIT_PERMISSION"
        in result.warnings
    )


def test_production_impact_can_be_extrapolated_only_with_explicit_permission():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.impact.explicit",
            unserved_energy_mwh=5,
            expected_unserved_energy_mwh=20,
            context=InterruptionCostContext(customer_type="industrial"),
            production_impact=_impact(),
            allow_event_value_extrapolation_to_eens=True,
            currency="USD",
        )
    )

    assert result.expected_interruption_cost == pytest.approx(4000)
    assert (
        "EVENT_SPECIFIC_VALUE_EXTRAPOLATED_TO_EXPECTED_UNSERVED_ENERGY"
        in result.warnings
    )
