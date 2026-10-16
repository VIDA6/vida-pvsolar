"""M&V model-performance and readiness foundation."""
from __future__ import annotations

import math

from ..platform.measurement_verification import (
    MVModelPerformanceRequest,
    MVModelPerformanceResult,
    MVReadinessResult,
    MVSavingsCalculationRequest,
    MVSavingsCalculationResult,
    MVStudyDefinition,
)


def evaluate_mv_model_performance(
    request: MVModelPerformanceRequest,
) -> MVModelPerformanceResult:
    n = len(request.observed)
    dof = n - request.fitted_parameter_count
    mean_observed = math.fsum(request.observed) / n
    if mean_observed <= 0:
        raise ValueError(
            "M&V CV(RMSE)/NMBE are undefined when mean observed value is zero"
        )

    residuals = [
        float(obs) - float(pred)
        for obs, pred in zip(request.observed, request.predicted)
    ]
    rmse_dof = math.sqrt(
        math.fsum(residual * residual for residual in residuals) / dof
    )
    cvrmse = 100.0 * rmse_dof / mean_observed
    nmbe = (
        100.0
        * (math.fsum(residuals) / dof)
        / mean_observed
    )

    return MVModelPerformanceResult(
        study_id=request.study_id,
        sample_count=n,
        degrees_of_freedom=dof,
        mean_observed=mean_observed,
        cvrmse_percent=cvrmse,
        nmbe_percent=nmbe,
        convention=(
            "residual = observed - predicted; denominator uses n - "
            "fitted_parameter_count; metrics are reported only, with no "
            "automatic compliance threshold"
        ),
        unit=request.unit,
        source=request.source,
        source_quality=request.source_quality,
        confidence=request.confidence,
        limitations=[
            "FOUNDATION metric calculation only; no standard-specific acceptance "
            "threshold is enforced without an explicit referenced protocol.",
            "No weather normalization, baseline selection or non-routine "
            "adjustment is inferred by this function.",
            "These metrics do not establish VERIFIED SAVINGS.",
        ],
    )


def assess_mv_readiness(study: MVStudyDefinition) -> MVReadinessResult:
    blockers: list[str] = []
    if not study.weather_normalization_method:
        blockers.append("WEATHER_NORMALIZATION_METHOD_NOT_CONFIGURED")
    if not study.savings_uncertainty_method:
        blockers.append("SAVINGS_UNCERTAINTY_METHOD_NOT_CONFIGURED")

    return MVReadinessResult(
        study_id=study.study_id,
        weather_normalization_configured=bool(
            study.weather_normalization_method
        ),
        non_routine_adjustment_count=len(study.non_routine_adjustments),
        savings_uncertainty_configured=bool(
            study.savings_uncertainty_method
        ),
        blockers=blockers,
        limitations=[
            "FOUNDATION_ONLY: readiness records inputs/method declarations but "
            "does not certify an IPMVP/ASHRAE-compliant M&V plan.",
            "VERIFIED SAVINGS remains false until a validated baseline, reporting "
            "period, adjustments, uncertainty method and evidence are reviewed.",
        ],
    )

def calculate_adjusted_baseline_savings(
    request: MVSavingsCalculationRequest,
) -> MVSavingsCalculationResult:
    baseline_total = math.fsum(float(value) for value in request.adjusted_baseline)
    reporting_total = math.fsum(float(value) for value in request.reporting_observed)
    savings = baseline_total - reporting_total

    savings_percent = None
    warnings: list[str] = []
    if baseline_total > 0:
        savings_percent = 100.0 * savings / baseline_total
    else:
        warnings.append("SAVINGS_PERCENT_UNDEFINED_ZERO_ADJUSTED_BASELINE")

    if not request.weather_normalization_method:
        warnings.append("WEATHER_NORMALIZATION_METHOD_NOT_DECLARED")
    if not request.savings_uncertainty_method:
        warnings.append("SAVINGS_UNCERTAINTY_METHOD_NOT_DECLARED")
    if request.confidence == "UNKNOWN":
        warnings.append("SAVINGS_INPUT_CONFIDENCE_UNKNOWN")
    if request.source_quality in {"ASSUMED", "UNVERIFIED"}:
        warnings.append("SAVINGS_INPUT_SOURCE_ASSUMED_OR_UNVERIFIED")
    if savings < 0:
        warnings.append("NEGATIVE_CALCULATED_SAVINGS")

    return MVSavingsCalculationResult(
        study_id=request.study_id,
        sample_count=len(request.adjusted_baseline),
        unit=request.unit,
        adjusted_baseline_total=baseline_total,
        reporting_total=reporting_total,
        calculated_savings=savings,
        savings_percent_of_adjusted_baseline=savings_percent,
        weather_normalization_method=request.weather_normalization_method,
        non_routine_adjustment_count=len(request.non_routine_adjustments),
        savings_uncertainty_method=request.savings_uncertainty_method,
        caller_supplied_savings_uncertainty=(
            request.caller_supplied_savings_uncertainty
        ),
        source=request.source,
        source_quality=request.source_quality,
        confidence=request.confidence,
        warnings=warnings,
        limitations=[
            "CALCULATED_NOT_VERIFIED: adjusted_baseline values must already include all caller-approved routine/weather/non-routine adjustments.",
            "Vida does not infer a weather model, baseline model, non-routine adjustment sign or causal attribution in this calculation.",
            "The calculation is adjusted baseline minus reporting-period observed consumption/energy.",
            "No IPMVP/ASHRAE compliance or VERIFIED SAVINGS claim is made without an explicit validated M&V protocol, baseline model, uncertainty treatment and evidence review.",
        ],
    )

