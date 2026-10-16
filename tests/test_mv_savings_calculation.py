import pytest
from pydantic import ValidationError

from app.platform.measurement_verification import (
    MVSavingsCalculationRequest,
    NonRoutineAdjustment,
)
from app.services.measurement_verification import (
    calculate_adjusted_baseline_savings,
)


def request(**updates):
    values = dict(
        study_id="mv.savings",
        adjusted_baseline=[100.0, 120.0, 80.0],
        reporting_observed=[90.0, 100.0, 70.0],
        unit="MWh",
        adjustment_basis="Caller-approved adjusted baseline from the declared M&V model.",
        weather_normalization_method="caller-provided weather-normalized baseline",
        non_routine_adjustments=[
            NonRoutineAdjustment(
                adjustment_id="nra1",
                amount=5.0,
                unit="MWh",
                rationale="Documented process change already incorporated in adjusted baseline.",
                source="TEST EVIDENCE",
            )
        ],
        source="TEST FIXTURE",
    )
    values.update(updates)
    return MVSavingsCalculationRequest(**values)


def test_adjusted_baseline_savings_is_simple_traceable_difference():
    result = calculate_adjusted_baseline_savings(request())

    assert result.status == "CALCULATED_NOT_VERIFIED"
    assert result.adjusted_baseline_total == pytest.approx(300.0)
    assert result.reporting_total == pytest.approx(260.0)
    assert result.calculated_savings == pytest.approx(40.0)
    assert result.savings_percent_of_adjusted_baseline == pytest.approx(
        100 * 40 / 300
    )
    assert result.non_routine_adjustment_count == 1
    assert result.verified_savings_claim_allowed is False


def test_negative_savings_is_reported_not_clipped_to_zero():
    result = calculate_adjusted_baseline_savings(
        request(reporting_observed=[110.0, 130.0, 90.0])
    )

    assert result.calculated_savings == pytest.approx(-30.0)
    assert result.savings_percent_of_adjusted_baseline == pytest.approx(-10.0)
    assert "NEGATIVE_CALCULATED_SAVINGS" in result.warnings


def test_zero_adjusted_baseline_has_no_fake_percentage():
    result = calculate_adjusted_baseline_savings(
        request(
            adjusted_baseline=[0.0, 0.0, 0.0],
            reporting_observed=[0.0, 0.0, 0.0],
        )
    )

    assert result.calculated_savings == pytest.approx(0.0)
    assert result.savings_percent_of_adjusted_baseline is None
    assert "SAVINGS_PERCENT_UNDEFINED_ZERO_ADJUSTED_BASELINE" in result.warnings


def test_weather_normalization_is_declared_not_inferred():
    result = calculate_adjusted_baseline_savings(
        request(weather_normalization_method=None)
    )

    assert "WEATHER_NORMALIZATION_METHOD_NOT_DECLARED" in result.warnings
    joined = " ".join(result.limitations).lower()
    assert "does not infer a weather model" in joined


def test_savings_inputs_must_align():
    with pytest.raises(ValidationError, match="arrays must align"):
        request(reporting_observed=[90.0, 100.0])


def test_calculator_never_claims_verified_savings():
    result = calculate_adjusted_baseline_savings(request())
    assert result.verified_savings_claim_allowed is False
    assert any(
        "verified savings" in limitation.lower()
        for limitation in result.limitations
    )
