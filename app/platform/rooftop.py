"""Normalized rooftop-intelligence contracts built over existing Vida GIS/roof engines."""
from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .equipment import Confidence, PVModuleCatalogRecord, Verification
from .evidence import CanonicalEvidence
from .gis import (
    ExclusionZone,
    GeometrySource,
    TrueScaleLayoutResult,
)
from .models import Identifier, Model


class RooftopXYZPoint(Model):
    x: float
    y: float
    z: float

    @model_validator(mode="after")
    def finite(self):
        if not all(math.isfinite(v) for v in (self.x, self.y, self.z)):
            raise ValueError("Rooftop plane coordinates must be finite")
        return self


class ExplicitRooftopModule(Model):
    width_m: Annotated[float, Field(gt=0, le=20)]
    height_m: Annotated[float, Field(gt=0, le=20)]
    pmax_w: Annotated[float | None, Field(gt=0)] = None
    source: GeometrySource
    confidence: Confidence = "UNKNOWN"


class RooftopObstacle(Model):
    obstacle_id: Identifier
    footprint: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)]
    height_m: Annotated[float | None, Field(ge=0)] = None
    exclusion_buffer_m: Annotated[float, Field(ge=0, le=100)] = 0.0
    hard_exclusion: bool
    source: GeometrySource


class RooftopStudyRequest(Model):
    rooftop_study_id: Identifier
    roof_geometry: dict
    roof_crs: Annotated[str, Field(min_length=1, max_length=256)]
    roof_source: GeometrySource
    edge_setback_m: Annotated[float, Field(ge=0, le=100)]
    exclusions: list[ExclusionZone] = Field(default_factory=list, max_length=500)
    obstacles: list[RooftopObstacle] = Field(default_factory=list, max_length=500)

    module_record: PVModuleCatalogRecord | None = None
    explicit_module: ExplicitRooftopModule | None = None

    layout_reference_deg: Annotated[float, Field(ge=0, lt=360)]
    gap_x_m: Annotated[float, Field(ge=0, le=10)] = 0.0
    gap_y_m: Annotated[float, Field(ge=0, le=10)] = 0.0
    max_module_count: Annotated[int, Field(ge=1, le=50000)] = 50000

    plane_points: list[RooftopXYZPoint] | None = Field(default=None, max_length=100000)
    plane_source: GeometrySource | None = None

    @model_validator(mode="after")
    def module_and_plane_sources(self):
        if (self.module_record is None) == (self.explicit_module is None):
            raise ValueError("Provide exactly one of module_record or explicit_module")
        if self.plane_points is not None:
            if len(self.plane_points) < 3:
                raise ValueError("At least three plane_points are required")
            if self.plane_source is None:
                raise ValueError("plane_source is required with plane_points")
        elif self.plane_source is not None:
            raise ValueError("plane_source requires plane_points")
        return self


class RoofPlaneAssessment(Model):
    status: Literal["PASS", "NOT_CHECKED"]
    a: float | None = None
    b: float | None = None
    c: float | None = None
    tilt_deg: float | None = None
    azimuth_deg: float | None = None
    rmse_z: float | None = None
    point_count: int | None = Field(default=None, ge=0)
    convention: str | None = None
    source: GeometrySource | None = None
    note: str


class RooftopLayoutOption(Model):
    orientation: Literal["PORTRAIT", "LANDSCAPE"]
    module_count: Annotated[int, Field(ge=0)]
    dc_capacity_kw: Annotated[float | None, Field(ge=0)] = None
    dc_capacity_status: Literal["CALCULATED", "NOT_CHECKED"]
    coverage_fraction: Annotated[float, Field(ge=0, le=1)]
    footprint_long_axis_deg: Annotated[float, Field(ge=0, lt=360)]
    layout: TrueScaleLayoutResult


class RooftopEvidenceSummary(Model):
    roof_geometry_source: GeometrySource
    plane_source: GeometrySource | None = None
    module_catalog_id: str | None = None
    module_revision: int | None = None
    module_verification_status: Verification | None = None
    module_confidence: Confidence | None = None
    explicit_module_source: GeometrySource | None = None
    obstacle_sources: list[GeometrySource] = Field(default_factory=list, max_length=500)


class RooftopStudyResult(Model):
    rooftop_study_id: str
    state: Literal["READY", "PARTIAL", "BLOCKED"]
    roof_geometry: dict
    roof_crs: str
    gross_area_m2: Annotated[float, Field(ge=0)]
    usable_area_m2: Annotated[float, Field(ge=0)]
    edge_setback_m: Annotated[float, Field(ge=0)]
    obstacle_count: Annotated[int, Field(ge=0)]
    exclusion_count: Annotated[int, Field(ge=0)]
    plane: RoofPlaneAssessment
    portrait: RooftopLayoutOption | None = None
    landscape: RooftopLayoutOption | None = None
    selected_orientation: Literal["PORTRAIT", "LANDSCAPE"] | None = None
    selected_layout: TrueScaleLayoutResult | None = None
    selected_module_count: Annotated[int | None, Field(ge=0)] = None
    selected_dc_capacity_kw: Annotated[float | None, Field(ge=0)] = None
    dc_capacity_status: Literal["CALCULATED", "NOT_CHECKED"]
    selection_reason: str | None = None
    blockers: list[str] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)
    evidence: RooftopEvidenceSummary
    canonical_evidence: list[CanonicalEvidence] = Field(default_factory=list, max_length=1000)
    limitations: list[str] = Field(default_factory=list, max_length=100)
