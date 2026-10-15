"""Pinch-analysis data foundation.

No heat-cascade or utility-target solver is claimed in this revision because a
validated reference implementation/case has not yet been admitted to the Vida
source register.
"""
from __future__ import annotations

from typing import Literal
import math

from pydantic import Field, model_validator

from .energy_intelligence import ConfidenceLevel, NonNegative, Positive, SourceQuality
from .models import Identifier, Model


class PinchStream(Model):
    stream_id: Identifier
    stream_type: Literal["HOT", "COLD"]
    supply_temperature_k: Positive
    target_temperature_k: Positive
    heat_capacity_flow_kw_per_k: Positive
    thermal_model: Literal[
        "CONSTANT_SENSIBLE_CP",
        "VARIABLE_CP",
        "PHASE_CHANGE",
    ] = "CONSTANT_SENSIBLE_CP"
    source: str = Field(min_length=1, max_length=512)
    source_quality: SourceQuality = "USER_PROVIDED"
    confidence: ConfidenceLevel = "UNKNOWN"

    @model_validator(mode="after")
    def direction(self):
        if (
            self.stream_type == "HOT"
            and self.supply_temperature_k <= self.target_temperature_k
        ):
            raise ValueError(
                "HOT stream requires supply_temperature_k > target_temperature_k"
            )
        if (
            self.stream_type == "COLD"
            and self.supply_temperature_k >= self.target_temperature_k
        ):
            raise ValueError(
                "COLD stream requires supply_temperature_k < target_temperature_k"
            )
        numeric_values = (
            float(self.supply_temperature_k),
            float(self.target_temperature_k),
            float(self.heat_capacity_flow_kw_per_k),
        )
        if not all(math.isfinite(value) for value in numeric_values):
            raise ValueError("Pinch stream numerical inputs must be finite")
        if self.thermal_model != "CONSTANT_SENSIBLE_CP":
            raise ValueError(
                "Current Pinch runtime supports CONSTANT_SENSIBLE_CP only; "
                "VARIABLE_CP and PHASE_CHANGE require a separate validated model"
            )
        return self


class PinchAnalysisRequest(Model):
    study_id: Identifier
    delta_t_min_k: Positive
    streams: list[PinchStream] = Field(min_length=2, max_length=10000)
    temperature_unit: Literal["K"] = "K"
    heat_duty_unit: Literal["kW"] = "kW"
    heat_capacity_flow_unit: Literal["kW/K"] = "kW/K"
    delta_t_min_source: str | None = Field(default=None, max_length=512)
    assumptions: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def input_integrity(self):
        if not math.isfinite(float(self.delta_t_min_k)):
            raise ValueError("delta_t_min_k must be finite")
        ids = [stream.stream_id for stream in self.streams]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate pinch stream_id")
        half_dt = float(self.delta_t_min_k) / 2.0
        for stream in self.streams:
            shifted_supply = (
                float(stream.supply_temperature_k) - half_dt
                if stream.stream_type == "HOT"
                else float(stream.supply_temperature_k) + half_dt
            )
            shifted_target = (
                float(stream.target_temperature_k) - half_dt
                if stream.stream_type == "HOT"
                else float(stream.target_temperature_k) + half_dt
            )
            if shifted_supply <= 0 or shifted_target <= 0:
                raise ValueError(
                    f"Shifted pinch temperatures must remain > 0 K for {stream.stream_id}"
                )
        return self


class PinchFoundationAssessment(Model):
    study_id: Identifier
    status: Literal["FOUNDATION_ONLY"] = "FOUNDATION_ONLY"
    hot_stream_count: int = Field(ge=0, strict=True)
    cold_stream_count: int = Field(ge=0, strict=True)
    total_hot_duty_kw: NonNegative
    total_cold_duty_kw: NonNegative
    data_sufficient_for_future_heat_cascade: bool
    blockers: list[str] = Field(default_factory=list)
    required_future_outputs: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

class PinchIntervalResult(Model):
    upper_shifted_temperature_k: Positive
    lower_shifted_temperature_k: Positive
    delta_temperature_k: Positive
    active_hot_stream_ids: list[Identifier] = Field(default_factory=list)
    active_cold_stream_ids: list[Identifier] = Field(default_factory=list)
    hot_cp_kw_per_k: NonNegative
    cold_cp_kw_per_k: NonNegative
    net_cp_kw_per_k: float
    interval_heat_kw: float


class PinchCascadePoint(Model):
    shifted_temperature_k: Positive
    unadjusted_cascade_kw: float
    adjusted_cascade_kw: NonNegative
    is_pinch: bool = False


class PinchPoint(Model):
    shifted_temperature_k: Positive
    hot_process_temperature_k: Positive
    cold_process_temperature_k: Positive


class PinchAnalysisResult(Model):
    study_id: Identifier
    status: Literal["CALCULATED"] = "CALCULATED"
    delta_t_min_k: Positive
    total_hot_duty_kw: NonNegative
    total_cold_duty_kw: NonNegative
    minimum_hot_utility_kw: NonNegative
    minimum_cold_utility_kw: NonNegative
    maximum_heat_recovery_kw: NonNegative
    energy_balance_residual_kw: float
    intervals: list[PinchIntervalResult]
    cascade: list[PinchCascadePoint]
    pinch_points: list[PinchPoint]
    temperature_unit: Literal["K"] = "K"
    heat_duty_unit: Literal["kW"] = "kW"
    heat_capacity_flow_unit: Literal["kW/K"] = "kW/K"
    stream_provenance: dict[str, dict[str, str]] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

