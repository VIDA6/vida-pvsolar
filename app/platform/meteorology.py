"""Vida-native meteorology analytical and provenance contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


class WindObservation(Model):
    timestamp: datetime
    wind_speed_m_s: NonNegative
    wind_direction_deg: float = Field(ge=0.0, lt=360.0)
    source_reference_id: Identifier | None = None

    @model_validator(mode="after")
    def aware(self):
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("WIND_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self


class WindRoseBin(Model):
    direction_start_deg: float
    direction_end_deg: float
    count: int = Field(ge=0, strict=True)
    frequency_fraction: float = Field(ge=0.0, le=1.0)
    mean_speed_m_s: float | None = Field(default=None, ge=0.0)


class WindRoseResult(Model):
    direction_bins: int = Field(ge=4, le=72, strict=True)
    observations: int = Field(ge=1, strict=True)
    calm_threshold_m_s: NonNegative
    calm_count: int = Field(ge=0, strict=True)
    calm_fraction: float = Field(ge=0.0, le=1.0)
    bins: list[WindRoseBin]
    closure_fraction: float
    method: Literal["VIDA_EQUAL_DIRECTION_BINS_V1"] = "VIDA_EQUAL_DIRECTION_BINS_V1"


class WeibullFitResult(Model):
    shape_k: Positive
    scale_lambda_m_s: Positive
    sample_count: int = Field(ge=3, strict=True)
    method: Literal["WEIBULL_PLOT_LINEAR_REGRESSION_V1"] = (
        "WEIBULL_PLOT_LINEAR_REGRESSION_V1"
    )
    plotting_position: Literal["MEDIAN_RANK_I_MINUS_HALF_OVER_N"] = (
        "MEDIAN_RANK_I_MINUS_HALF_OVER_N"
    )
    r_squared: float = Field(ge=0.0, le=1.0)
    limitations: list[str] = Field(default_factory=list)


class AirDensityRequest(Model):
    temperature_c: float = Field(gt=-100.0, lt=100.0)
    pressure_pa: Positive
    relative_humidity_fraction: float = Field(ge=0.0, le=1.0)


class AirDensityResult(Model):
    density_kg_m3: Positive
    dry_air_partial_pressure_pa: NonNegative
    water_vapor_partial_pressure_pa: NonNegative
    saturation_vapor_pressure_pa: Positive
    method: Literal["IDEAL_GAS_MIXTURE_BUCK1981_V1"] = (
        "IDEAL_GAS_MIXTURE_BUCK1981_V1"
    )
    assumptions: list[str] = Field(default_factory=list)


class WeatherDatasetProvenance(Model):
    provenance_id: Identifier
    provider: str = Field(min_length=1, max_length=128)
    dataset: str = Field(min_length=1, max_length=256)
    dataset_version: str = Field(min_length=1, max_length=128)
    latitude_deg: float = Field(ge=-90.0, le=90.0)
    longitude_deg: float = Field(ge=-180.0, le=180.0)
    timezone: str = Field(min_length=1, max_length=128)
    period_start: datetime
    period_end: datetime
    resolution: str = Field(min_length=1, max_length=128)
    retrieved_at: datetime
    transformations: list[str] = Field(default_factory=list, max_length=100)
    raw_payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    normalized_payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_times(self):
        for value in (self.period_start, self.period_end, self.retrieved_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("WEATHER_PROVENANCE_TIMESTAMPS_MUST_BE_AWARE")
        if self.period_end <= self.period_start:
            raise ValueError("WEATHER_PROVENANCE_PERIOD_INVALID")
        return self
