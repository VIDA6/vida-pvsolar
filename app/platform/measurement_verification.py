"""Measurement & Verification foundation contracts."""
from __future__ import annotations

from datetime import datetime
import math
from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import ConfidenceLevel, SourceQuality
from .models import Identifier, Model


class NonRoutineAdjustment(Model):
    adjustment_id: Identifier
    amount: float
    unit: str = Field(min_length=1, max_length=64)
    rationale: str = Field(min_length=1, max_length=1000)
    source: str = Field(min_length=1, max_length=512)
    source_quality: SourceQuality = "USER_PROVIDED"
    confidence: ConfidenceLevel = "UNKNOWN"
    effective_timestamp: datetime | None = None
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_adjustment(self):
        if not math.isfinite(float(self.amount)):
            raise ValueError("M&V non-routine adjustment amount must be finite")
        if (
            self.effective_timestamp is not None
            and (
                self.effective_timestamp.tzinfo is None
                or self.effective_timestamp.utcoffset() is None
            )
        ):
            raise ValueError(
                "M&V non-routine adjustment effective_timestamp must be timezone-aware"
            )
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate M&V non-routine adjustment evidence_id")
        return self


class MVStudyDefinition(Model):
    study_id: Identifier
    baseline_start: datetime
    baseline_end: datetime
    reporting_start: datetime
    reporting_end: datetime
    baseline_source: str = Field(min_length=1, max_length=512)
    reporting_source: str = Field(min_length=1, max_length=512)
    baseline_source_quality: SourceQuality = "USER_PROVIDED"
    reporting_source_quality: SourceQuality = "USER_PROVIDED"
    baseline_confidence: ConfidenceLevel = "UNKNOWN"
    reporting_confidence: ConfidenceLevel = "UNKNOWN"
    evidence_ids: list[Identifier] = Field(default_factory=list)
    weather_normalization_method: str | None = None
    non_routine_adjustments: list[NonRoutineAdjustment] = Field(default_factory=list)
    savings_uncertainty_method: str | None = None

    @model_validator(mode="after")
    def valid_periods(self):
        for value in (
            self.baseline_start,
            self.baseline_end,
            self.reporting_start,
            self.reporting_end,
        ):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("M&V period timestamps must be timezone-aware")
        if self.baseline_start >= self.baseline_end:
            raise ValueError("M&V baseline_start must precede baseline_end")
        if self.reporting_start >= self.reporting_end:
            raise ValueError("M&V reporting_start must precede reporting_end")
        if self.reporting_start < self.baseline_end:
            raise ValueError(
                "M&V baseline and reporting periods must not overlap"
            )
        adjustment_ids = [
            item.adjustment_id for item in self.non_routine_adjustments
        ]
        if len(adjustment_ids) != len(set(adjustment_ids)):
            raise ValueError("Duplicate M&V non-routine adjustment_id")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate M&V study evidence_id")
        return self


class MVModelPerformanceRequest(Model):
    study_id: Identifier
    observed: list[float] = Field(min_length=2, max_length=100000)
    predicted: list[float] = Field(min_length=2, max_length=100000)
    fitted_parameter_count: int = Field(default=0, ge=0, strict=True)
    unit: str = Field(min_length=1, max_length=64)
    timestamps: list[datetime] | None = Field(default=None, min_length=2, max_length=100000)
    source: str = Field(min_length=1, max_length=512)
    source_quality: SourceQuality = "USER_PROVIDED"
    confidence: ConfidenceLevel = "UNKNOWN"
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="after")
    def aligned(self):
        if len(self.observed) != len(self.predicted):
            raise ValueError("M&V observed and predicted arrays must align")
        if len(self.observed) <= self.fitted_parameter_count:
            raise ValueError(
                "M&V sample count must exceed fitted_parameter_count"
            )
        if not all(
            math.isfinite(float(value))
            for value in [*self.observed, *self.predicted]
        ):
            raise ValueError("M&V observed/predicted values must be finite")
        if any(value < 0 for value in self.observed):
            raise ValueError("M&V observed values must be non-negative")
        if any(value < 0 for value in self.predicted):
            raise ValueError("M&V predicted values must be non-negative")
        if self.timestamps is not None:
            if len(self.timestamps) != len(self.observed):
                raise ValueError(
                    "M&V timestamps must align with observed/predicted arrays"
                )
            if any(
                value.tzinfo is None or value.utcoffset() is None
                for value in self.timestamps
            ):
                raise ValueError("M&V timestamps must be timezone-aware")
            if len(set(self.timestamps)) != len(self.timestamps):
                raise ValueError("M&V timestamps must be unique")
            if any(
                later <= earlier
                for earlier, later in zip(
                    self.timestamps, self.timestamps[1:]
                )
            ):
                raise ValueError("M&V timestamps must be strictly increasing")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate M&V model-performance evidence_id")
        return self


class MVModelPerformanceResult(Model):
    study_id: Identifier
    status: Literal["CALCULATED_NOT_VERIFIED"] = "CALCULATED_NOT_VERIFIED"
    sample_count: int = Field(ge=2, strict=True)
    degrees_of_freedom: int = Field(ge=1, strict=True)
    mean_observed: float
    cvrmse_percent: float
    nmbe_percent: float
    convention: str
    unit: str
    source: str
    source_quality: SourceQuality = "USER_PROVIDED"
    confidence: ConfidenceLevel = "UNKNOWN"
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class MVReadinessResult(Model):
    study_id: Identifier
    status: Literal["FOUNDATION_ONLY"] = "FOUNDATION_ONLY"
    weather_normalization_configured: bool
    non_routine_adjustment_count: int = Field(ge=0, strict=True)
    savings_uncertainty_configured: bool
    verified_savings_claim_allowed: Literal[False] = False
    blockers: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

class MVSavingsCalculationRequest(Model):
    study_id: Identifier
    adjusted_baseline: list[float] = Field(min_length=1, max_length=100000)
    reporting_observed: list[float] = Field(min_length=1, max_length=100000)
    unit: str = Field(min_length=1, max_length=64)
    adjustment_basis: str = Field(min_length=1, max_length=2000)
    timestamps: list[datetime] | None = Field(default=None, min_length=1, max_length=100000)
    weather_normalization_method: str | None = None
    savings_uncertainty_method: str | None = None
    caller_supplied_savings_uncertainty: float | None = Field(default=None, ge=0)
    non_routine_adjustments: list[NonRoutineAdjustment] = Field(default_factory=list)
    source: str = Field(min_length=1, max_length=512)
    source_quality: SourceQuality = "USER_PROVIDED"
    confidence: ConfidenceLevel = "UNKNOWN"
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="after")
    def aligned(self):
        if len(self.adjusted_baseline) != len(self.reporting_observed):
            raise ValueError(
                "M&V adjusted_baseline and reporting_observed arrays must align"
            )
        if not all(
            math.isfinite(float(value))
            for value in [*self.adjusted_baseline, *self.reporting_observed]
        ):
            raise ValueError(
                "M&V adjusted_baseline/reporting_observed values must be finite"
            )
        if any(value < 0 for value in self.adjusted_baseline):
            raise ValueError("M&V adjusted_baseline values must be non-negative")
        if any(value < 0 for value in self.reporting_observed):
            raise ValueError("M&V reporting_observed values must be non-negative")
        if self.timestamps is not None:
            if len(self.timestamps) != len(self.adjusted_baseline):
                raise ValueError(
                    "M&V savings timestamps must align with calculation arrays"
                )
            if any(
                value.tzinfo is None or value.utcoffset() is None
                for value in self.timestamps
            ):
                raise ValueError(
                    "M&V savings timestamps must be timezone-aware"
                )
            if len(set(self.timestamps)) != len(self.timestamps):
                raise ValueError("M&V savings timestamps must be unique")
            if any(
                later <= earlier
                for earlier, later in zip(
                    self.timestamps, self.timestamps[1:]
                )
            ):
                raise ValueError(
                    "M&V savings timestamps must be strictly increasing"
                )
        adjustment_ids = [
            item.adjustment_id for item in self.non_routine_adjustments
        ]
        if len(adjustment_ids) != len(set(adjustment_ids)):
            raise ValueError("Duplicate M&V savings non-routine adjustment_id")
        for adjustment in self.non_routine_adjustments:
            if adjustment.unit != self.unit:
                raise ValueError(
                    f"M&V non-routine adjustment unit must match savings unit: "
                    f"{adjustment.adjustment_id}"
                )
        if (
            self.caller_supplied_savings_uncertainty is not None
            and not self.savings_uncertainty_method
        ):
            raise ValueError(
                "caller_supplied_savings_uncertainty requires "
                "savings_uncertainty_method"
            )
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate M&V savings evidence_id")
        return self


class MVSavingsCalculationResult(Model):
    study_id: Identifier
    status: Literal["CALCULATED_NOT_VERIFIED"] = "CALCULATED_NOT_VERIFIED"
    sample_count: int = Field(ge=1, strict=True)
    unit: str
    adjusted_baseline_total: float
    reporting_total: float
    calculated_savings: float
    savings_percent_of_adjusted_baseline: float | None = None
    weather_normalization_method: str | None = None
    non_routine_adjustment_count: int = Field(ge=0, strict=True)
    savings_uncertainty_method: str | None = None
    caller_supplied_savings_uncertainty: float | None = None
    verified_savings_claim_allowed: Literal[False] = False
    source: str
    source_quality: SourceQuality = "USER_PROVIDED"
    confidence: ConfidenceLevel = "UNKNOWN"
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

