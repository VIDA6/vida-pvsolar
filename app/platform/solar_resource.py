"""Solar resource contracts for Vida PVSolar Phase 9."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Model

ConfidenceScore = Annotated[float, Field(ge=0, le=1)]
ProviderName = Literal[
    "PVGIS", "EARTH_ENGINE", "USER_WEATHER", "MEASURED_WEATHER"
]
ResourceQuality = Literal[
    "MEASURED", "PROVIDER", "USER_SUPPLIED", "SCREENING", "UNVERIFIED"
]


class SolarResourcePoint(Model):
    timestamp: datetime
    ghi_w_m2: Annotated[float, Field(ge=0)] | None = None
    dni_w_m2: Annotated[float, Field(ge=0)] | None = None
    dhi_w_m2: Annotated[float, Field(ge=0)] | None = None
    temperature_c: Annotated[float, Field(ge=-100, le=100)] | None = None
    wind_speed_m_s: Annotated[float, Field(ge=0, le=150)] | None = None
    timezone: str
    source: str
    quality: ResourceQuality
    confidence: ConfidenceScore

    @model_validator(mode="after")
    def timezone_aware(self):
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("Solar resource timestamps must be timezone-aware")
        if not any(
            x is not None for x in (
                self.ghi_w_m2, self.dni_w_m2, self.dhi_w_m2,
                self.temperature_c, self.wind_speed_m_s,
            )
        ):
            raise ValueError("Solar resource point contains no weather/resource data")
        return self
class SolarResourceQuery(Model):
    provider: ProviderName
    latitude_deg: Annotated[float, Field(ge=-90, le=90)]
    longitude_deg: Annotated[float, Field(ge=-180, le=180)]
    radiation_database: str | None = None
    points: list[SolarResourcePoint] = Field(default_factory=list, max_length=200000)

    @model_validator(mode="after")
    def provider_payload(self):
        if self.provider in {"USER_WEATHER", "MEASURED_WEATHER"} and not self.points:
            raise ValueError(f"{self.provider} requires supplied weather points")
        if self.provider in {"PVGIS", "EARTH_ENGINE"} and self.points:
            raise ValueError(f"{self.provider} query must not embed weather points")
        return self


class SolarResourceResult(Model):
    provider: ProviderName
    state: Literal[
        "LIVE", "USER_SUPPLIED", "MEASURED", "UNAVAILABLE", "NOT_IMPLEMENTED"
    ]
    source: str
    quality: ResourceQuality
    confidence: ConfidenceScore
    timezone: str
    points: list[SolarResourcePoint] = Field(default_factory=list, max_length=200000)
    annual_ghi_kwh_m2: Annotated[float, Field(ge=0)] | None = None
    annual_dni_kwh_m2: Annotated[float, Field(ge=0)] | None = None
    annual_dhi_kwh_m2: Annotated[float, Field(ge=0)] | None = None
    minimum_temperature_c: float | None = None
    maximum_temperature_c: float | None = None
    mean_wind_speed_m_s: Annotated[float, Field(ge=0)] | None = None
    metadata: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list, max_length=100)
class SolarProviderStatus(Model):
    provider: ProviderName
    implementation_status: Literal[
        "IMPLEMENTED", "FOUNDATION_ONLY", "NOT_IMPLEMENTED"
    ]
    state: str
    live: bool
    note: str


class SolarProvidersStatus(Model):
    providers: list[SolarProviderStatus]
