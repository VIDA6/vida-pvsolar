from datetime import datetime, timedelta, timezone
import math

import pytest
from pydantic import ValidationError

from app.platform.measurement_verification import (
    MVModelPerformanceRequest,
    MVSavingsCalculationRequest,
    MVStudyDefinition,
    NonRoutineAdjustment,
)
from app.services.measurement_verification import (
    calculate_adjusted_baseline_savings,
    evaluate_mv_model_performance,
)


def adjustment(**updates):
    values = dict(
        adjustment_id="nra1",
        amount=5.0,
        unit="MWh",
        rationale="Documented process change",
        source="OPERATOR LOG",
        source_quality="VERIFIED",
        confidence="HIGH",
        evidence_ids=["e1"],
    )
    values.update(updates)
    return NonRoutineAdjustment(**values)


def test_mv_study_rejects_overlapping_baseline_and_reporting_periods():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(
        ValidationError,
        match="must not overlap",
    ):
        MVStudyDefinition(
            study_id="mv.overlap",
            baseline_start=start,
            baseline_end=start + timedelta(days=30),
            reporting_start=start + timedelta(days=20),
            reporting_end=start + timedelta(days=60),
            baseline_source="meter",
            reporting_source="meter",
        )


def test_mv_study_rejects_duplicate_adjustment_and_evidence_ids():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(
        ValidationError,
        match="Duplicate M&V non-routine adjustment_id",
    ):
        MVStudyDefinition(
            study_id="mv.dup.adjustment",
            baseline_start=start,
            baseline_end=start + timedelta(days=30),
            reporting_start=start + timedelta(days=31),
            reporting_end=start + timedelta(days=60),
            baseline_source="meter",
            reporting_source="meter",
            non_routine_adjustments=[
                adjustment(),
                adjustment(),
            ],
        )

    with pytest.raises(
        ValidationError,
        match="Duplicate M&V study evidence_id",
    ):
        MVStudyDefinition(
            study_id="mv.dup.evidence",
            baseline_start=start,
            baseline_end=start + timedelta(days=30),
            reporting_start=start + timedelta(days=31),
            reporting_end=start + timedelta(days=60),
            baseline_source="meter",
            reporting_source="meter",
            evidence_ids=["same", "same"],
        )


def test_nonroutine_adjustment_requires_finite_amount_and_aware_timestamp():
    with pytest.raises(ValidationError, match="finite"):
        adjustment(amount=math.inf)

    with pytest.raises(ValidationError, match="timezone-aware"):
        adjustment(effective_timestamp=datetime(2026, 1, 1))


def test_mv_performance_accepts_traceable_ordered_timestamps_and_provenance():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = evaluate_mv_model_performance(
        MVModelPerformanceRequest(
            study_id="mv.performance.meta",
            observed=[100, 120, 80],
            predicted=[90, 110, 90],
            fitted_parameter_count=1,
            unit="MWh",
            timestamps=[
                t0,
                t0 + timedelta(hours=1),
                t0 + timedelta(hours=2),
            ],
            source="METER+MODEL",
            source_quality="VERIFIED",
            confidence="HIGH",
            evidence_ids=["meter1", "model1"],
        )
    )

    assert result.status == "CALCULATED_NOT_VERIFIED"
    assert result.unit == "MWh"
    assert result.source == "METER+MODEL"
    assert result.source_quality == "VERIFIED"
    assert result.confidence == "HIGH"


def test_mv_performance_rejects_duplicate_or_unordered_timestamps():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(ValidationError, match="timestamps must be unique"):
        MVModelPerformanceRequest(
            study_id="mv.performance.dup",
            observed=[1, 2],
            predicted=[1, 2],
            unit="MWh",
            timestamps=[t0, t0],
            source="TEST",
        )

    with pytest.raises(ValidationError, match="strictly increasing"):
        MVModelPerformanceRequest(
            study_id="mv.performance.order",
            observed=[1, 2],
            predicted=[1, 2],
            unit="MWh",
            timestamps=[t0 + timedelta(hours=1), t0],
            source="TEST",
        )


def test_mv_savings_rejects_nonroutine_adjustment_unit_mismatch():
    with pytest.raises(
        ValidationError,
        match="unit must match savings unit",
    ):
        MVSavingsCalculationRequest(
            study_id="mv.unit",
            adjusted_baseline=[100],
            reporting_observed=[90],
            unit="MWh",
            adjustment_basis="caller-approved",
            non_routine_adjustments=[
                adjustment(unit="kWh"),
            ],
            source="TEST",
        )


def test_mv_savings_uncertainty_value_requires_declared_method():
    with pytest.raises(
        ValidationError,
        match="requires savings_uncertainty_method",
    ):
        MVSavingsCalculationRequest(
            study_id="mv.uncertainty.bad",
            adjusted_baseline=[100],
            reporting_observed=[90],
            unit="MWh",
            adjustment_basis="caller-approved",
            caller_supplied_savings_uncertainty=5,
            source="TEST",
        )


def test_mv_savings_carries_uncertainty_and_provenance_but_never_verifies():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = calculate_adjusted_baseline_savings(
        MVSavingsCalculationRequest(
            study_id="mv.savings.meta",
            adjusted_baseline=[100, 120],
            reporting_observed=[90, 100],
            unit="MWh",
            adjustment_basis="caller-approved adjusted baseline",
            timestamps=[t0, t0 + timedelta(hours=1)],
            weather_normalization_method="caller regression",
            savings_uncertainty_method="caller interval",
            caller_supplied_savings_uncertainty=4.0,
            non_routine_adjustments=[adjustment()],
            source="METER+CLIENT MODEL",
            source_quality="VERIFIED",
            confidence="HIGH",
            evidence_ids=["baseline-model", "meter"],
        )
    )

    assert result.calculated_savings == pytest.approx(30)
    assert result.savings_uncertainty_method == "caller interval"
    assert result.caller_supplied_savings_uncertainty == pytest.approx(4)
    assert result.source_quality == "VERIFIED"
    assert result.confidence == "HIGH"
    assert result.verified_savings_claim_allowed is False
    assert "SAVINGS_UNCERTAINTY_METHOD_NOT_DECLARED" not in result.warnings


def test_mv_savings_unknown_provenance_and_missing_uncertainty_method_warn():
    result = calculate_adjusted_baseline_savings(
        MVSavingsCalculationRequest(
            study_id="mv.warn",
            adjusted_baseline=[100],
            reporting_observed=[90],
            unit="MWh",
            adjustment_basis="caller-approved",
            source="UNVERIFIED NOTE",
            source_quality="UNVERIFIED",
            confidence="UNKNOWN",
        )
    )

    assert "SAVINGS_UNCERTAINTY_METHOD_NOT_DECLARED" in result.warnings
    assert "SAVINGS_INPUT_CONFIDENCE_UNKNOWN" in result.warnings
    assert "SAVINGS_INPUT_SOURCE_ASSUMED_OR_UNVERIFIED" in result.warnings
    assert result.verified_savings_claim_allowed is False


def test_mv_savings_rejects_nonfinite_values():
    with pytest.raises(ValidationError, match="finite number"):
        MVSavingsCalculationRequest(
            study_id="mv.inf",
            adjusted_baseline=[math.inf],
            reporting_observed=[1],
            unit="MWh",
            adjustment_basis="caller-approved",
            source="TEST",
        )
