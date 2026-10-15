"""Typed contracts for Phase 9 site intelligence and suitability."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .compatibility import DesignConditions
from .gis import GeometryMetrics
from .models import Identifier, Model
from .solar_resource import SolarResourceResult

ConfidenceScore = Annotated[float, Field(ge=0, le=1)]
Fraction = Annotated[float, Field(ge=0, le=1)]

SiteSourceType = Literal[
    "USER_INPUT", "MEASURED", "PROVIDER", "SATELLITE",
    "MAP_DATA", "DERIVED", "SCREENING",
]
ObservationQuality = Literal[
    "MEASURED", "VERIFIED", "PROVIDER", "SCREENING", "UNVERIFIED",
]
SiteMetricName = Literal[
    "ELEVATION_M",
    "MIN_ELEVATION_M",
    "MAX_ELEVATION_M",
    "MEAN_ELEVATION_M",
    "SLOPE_DEG",
    "ASPECT_DEG",
    "TERRAIN_VARIABILITY_M",
    "GHI_KWH_M2_YEAR",
    "DNI_KWH_M2_YEAR",
    "DHI_KWH_M2_YEAR",
    "ROAD_DISTANCE_M",
    "GRID_DISTANCE_M",
    "WATER_OVERLAP_FRACTION",
    "FLOOD_RISK_SCORE",
    "PROTECTED_AREA",
    "URBAN_OVERLAP_FRACTION",
    "BUILDING_FOOTPRINT_FRACTION",
    "LAND_COVER_CODE",
    "LAND_COVER_SUITABILITY",
    "USABLE_AREA_M2",
]
class SiteObservation(Model):
    metric: SiteMetricName
    value: float | bool | str
    unit: str | None = None
    source_type: SiteSourceType
    source: Annotated[str, Field(min_length=1, max_length=512)]
    source_reference: str | None = None
    observed_at: datetime | None = None
    confidence: ConfidenceScore
    quality: ObservationQuality = "UNVERIFIED"

    @model_validator(mode="after")
    def finite_numeric(self):
        if isinstance(self.value, float):
            import math
            if not math.isfinite(self.value):
                raise ValueError("Numeric site observation must be finite")
        return self


class TerrainSample(Model):
    elevation_m: Annotated[float, Field(ge=-500, le=10000)]
    slope_deg: Annotated[float, Field(ge=0, le=90)] | None = None
    aspect_deg: Annotated[float, Field(ge=0, lt=360)] | None = None


class TerrainSummary(Model):
    minimum_elevation_m: float
    maximum_elevation_m: float
    mean_elevation_m: float
    mean_slope_deg: Annotated[float, Field(ge=0, le=90)] | None = None
    mean_aspect_deg: Annotated[float, Field(ge=0, lt=360)] | None = None
    terrain_variability_m: Annotated[float, Field(ge=0)]
    sample_count: int = Field(ge=1)
    source: str
    confidence: ConfidenceScore
class SiteIntelligenceRequest(Model):
    site_id: Identifier
    project_id: Identifier
    latitude_deg: Annotated[float, Field(ge=-90, le=90)]
    longitude_deg: Annotated[float, Field(ge=-180, le=180)]
    site_type: Annotated[str, Field(min_length=1, max_length=128)]
    source_type: SiteSourceType
    source: Annotated[str, Field(min_length=1, max_length=512)]
    confidence: ConfidenceScore
    geometry: dict | None = None
    crs: str = "EPSG:4326"
    observations: list[SiteObservation] = Field(default_factory=list, max_length=500)
    terrain_samples: list[TerrainSample] = Field(default_factory=list, max_length=100000)
    solar_resource: SolarResourceResult | None = None

    @model_validator(mode="after")
    def unique_metrics(self):
        metrics = [item.metric for item in self.observations]
        if len(metrics) != len(set(metrics)):
            raise ValueError("Site observations must contain at most one value per metric")
        return self


class SiteIntelligenceResult(Model):
    site_id: Identifier
    project_id: Identifier
    latitude_deg: float
    longitude_deg: float
    site_type: str
    geometry: dict | None = None
    crs: str
    area_m2: Annotated[float, Field(ge=0)] | None = None
    perimeter_m: Annotated[float, Field(ge=0)] | None = None
    boundary_metrics: GeometryMetrics | None = None
    terrain: TerrainSummary | None = None
    design_conditions: DesignConditions | None = None
    observations: list[SiteObservation]
    source_type: SiteSourceType
    source: str
    completeness_fraction: Fraction
    confidence: ConfidenceScore
    missing_metrics: list[SiteMetricName] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)
    limitations: list[str] = Field(default_factory=list, max_length=100)
CriterionMode = Literal[
    "MAXIMIZE", "MINIMIZE", "EXCLUDE_IF_TRUE", "EXCLUDE_IF_FALSE"
]
CriterionType = Literal["HARD_CONSTRAINT", "SOFT_CRITERION"]


class SuitabilityCriterion(Model):
    criterion_id: Identifier
    metric: SiteMetricName
    criterion_type: CriterionType
    mode: CriterionMode
    weight: Annotated[float, Field(gt=0)]
    required: bool = True
    hard_min: float | None = None
    hard_max: float | None = None
    score_min: float | None = None
    score_max: float | None = None

    @model_validator(mode="after")
    def ranges(self):
        if self.hard_min is not None and self.hard_max is not None:
            if self.hard_max < self.hard_min:
                raise ValueError("hard_max must be >= hard_min")
        if self.criterion_type == "SOFT_CRITERION":
            if self.mode not in {"MAXIMIZE", "MINIMIZE"}:
                raise ValueError("Soft criterion must use MAXIMIZE or MINIMIZE")
            if self.score_min is None or self.score_max is None:
                raise ValueError("Soft numeric criterion requires score_min and score_max")
            if self.score_max <= self.score_min:
                raise ValueError("score_max must be greater than score_min")
        if self.mode in {"EXCLUDE_IF_TRUE", "EXCLUDE_IF_FALSE"}:
            if self.criterion_type != "HARD_CONSTRAINT":
                raise ValueError("Exclude modes require HARD_CONSTRAINT")
        return self
class SiteSuitabilityRequest(Model):
    site: SiteIntelligenceResult
    criteria: list[SuitabilityCriterion] = Field(min_length=1, max_length=100)
    suitable_score_min: ConfidenceScore
    conditional_score_min: ConfidenceScore

    @model_validator(mode="after")
    def thresholds(self):
        if self.conditional_score_min > self.suitable_score_min:
            raise ValueError("conditional_score_min must be <= suitable_score_min")
        ids = [item.criterion_id for item in self.criteria]
        if len(ids) != len(set(ids)):
            raise ValueError("Suitability criterion IDs must be unique")
        return self


class CriterionResult(Model):
    criterion_id: Identifier
    metric: SiteMetricName
    criterion_type: CriterionType
    status: Literal["PASS", "BLOCKED", "NOT_CHECKED"]
    raw_value: float | bool | str | None = None
    normalized_score: ConfidenceScore | None = None
    weighted_score: Annotated[float, Field(ge=0)] | None = None
    weight: Annotated[float, Field(gt=0)]
    confidence: ConfidenceScore | None = None
    reason: str
class SiteSuitabilityResult(Model):
    site_id: Identifier
    classification: Literal[
        "SUITABLE", "CONDITIONALLY_SUITABLE", "EXCLUDED", "UNVERIFIED"
    ]
    score: ConfidenceScore | None = None
    confidence: ConfidenceScore
    evaluated_weight_fraction: Fraction
    criteria: list[CriterionResult]
    blockers: list[str] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)
    method: Literal["CONSTRAINT_MASKING_WEIGHTED_OVERLAY"] = (
        "CONSTRAINT_MASKING_WEIGHTED_OVERLAY"
    )
    limitations: list[str] = Field(default_factory=list, max_length=100)
