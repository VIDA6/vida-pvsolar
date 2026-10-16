"""CRS-safe GIS contracts for Vida PVSolar Phase 9."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Identifier, Model
from .providers import GeocodeProvider

ConfidenceScore = Annotated[float, Field(ge=0, le=1)]
Fraction = Annotated[float, Field(ge=0, le=1)]
GeometrySourceType = Literal[
    "USER_DRAWN", "GEOJSON_UPLOAD", "COORDINATE_LIST", "SURVEY",
    "REMOTE_PROVIDER", "DERIVED", "UNKNOWN",
]


class GeometrySource(Model):
    source_type: GeometrySourceType
    source: Annotated[str, Field(min_length=1, max_length=512)]
    source_reference: str | None = None
    retrieved_at: datetime | None = None
    confidence: ConfidenceScore = 1.0


class GISGeometry(Model):
    geometry: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)] = "EPSG:4326"
    source: GeometrySource


class GeometryValidationRequest(Model):
    geometry: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)] = "EPSG:4326"
    allow_safe_repair: bool = False


class GeometryValidationResult(Model):
    valid: bool
    geometry_type: str | None = None
    original_geometry: dict
    normalized_geometry: dict | None = None
    crs: str
    repair_applied: bool = False
    repair_method: str | None = None
    errors: list[str] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)


class UTMSelection(Model):
    epsg: int | None = None
    crs: str
    zone: int | None = None
    hemisphere: Literal["N", "S"] | None = None
    crosses_utm_zone: bool
    method: Literal["UTM", "LOCAL_AEQD", "PROJECTED_INPUT", "LOCAL_METRIC"]
    warning: str | None = None


class GeometryMetrics(Model):
    geometry_type: str
    input_crs: str
    working_crs: str
    area_m2: Annotated[float, Field(ge=0)]
    perimeter_m: Annotated[float, Field(ge=0)]
    centroid_longitude: float | None = None
    centroid_latitude: float | None = None
    centroid_x: float | None = None
    centroid_y: float | None = None
    bounds: tuple[float, float, float, float]
    crosses_utm_zone: bool = False
    accuracy_note: str


class GeometryTransformRequest(Model):
    geometry: dict
    source_crs: Annotated[str, Field(min_length=1, max_length=256)]
    target_crs: Annotated[str, Field(min_length=1, max_length=256)]


class GeometryBufferRequest(Model):
    geometry: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)]
    distance_m: Annotated[float, Field(ge=0)]


class GeometryBinaryRequest(Model):
    left: dict
    right: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)]
    operation: Literal[
        "INTERSECTION", "DIFFERENCE", "UNION", "CONTAINS", "INTERSECTS", "DISTANCE"
    ]


class GeometryOperationResult(Model):
    operation: str
    geometry: dict | None = None
    value: float | bool | None = None
    unit: str | None = None
    input_crs: str
    working_crs: str
    warnings: list[str] = Field(default_factory=list, max_length=50)


class ExclusionZone(Model):
    exclusion_id: Identifier
    geometry: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)]
    reason: Annotated[str, Field(min_length=1, max_length=512)]
    source: GeometrySource
    hard_or_soft: Literal["HARD", "SOFT"] = "HARD"
    buffer_distance_m: Annotated[float, Field(ge=0)] = 0.0
    confidence: ConfidenceScore = 1.0


class UsableAreaRequest(Model):
    site_geometry: dict
    site_crs: Annotated[str, Field(min_length=1, max_length=256)]
    exclusions: list[ExclusionZone] = Field(default_factory=list, max_length=500)
    boundary_setback_m: Annotated[float, Field(ge=0)] = 0.0


class UsableAreaResult(Model):
    gross_geometry: dict
    usable_geometry: dict | None
    site_crs: str
    working_crs: str
    gross_area_m2: Annotated[float, Field(ge=0)]
    excluded_area_m2: Annotated[float, Field(ge=0)]
    usable_area_m2: Annotated[float, Field(ge=0)]
    usable_fraction: Fraction
    output_geometry_type: str | None = None
    exclusion_ids: list[str] = Field(default_factory=list, max_length=500)
    warnings: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def area_balance(self):
        tolerance = max(1e-6, self.gross_area_m2 * 1e-8)
        if self.usable_area_m2 - self.gross_area_m2 > tolerance:
            raise ValueError("usable_area_m2 cannot exceed gross_area_m2")
        return self


class Coordinate2D(Model):
    x: float
    y: float

    @model_validator(mode="after")
    def finite_coordinates(self):
        import math
        if not math.isfinite(self.x) or not math.isfinite(self.y):
            raise ValueError("Coordinates must be finite")
        return self


class GeocodeRequest(Model):
    query: Annotated[str, Field(min_length=1, max_length=512)]


class ReverseGeocodeRequest(Model):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


class GeocodeResult(Model):
    query: str | None = None
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    formatted_address: str | None = None
    provider: Annotated[str, Field(min_length=1, max_length=128)]
    provider_reference: str | None = None
    confidence: ConfidenceScore | None = None


class MapBBoxRequest(Model):
    geometry: dict | None = None
    crs: Annotated[str, Field(min_length=1, max_length=256)] = "EPSG:4326"
    latitude: Annotated[float | None, Field(ge=-90, le=90)] = None
    longitude: Annotated[float | None, Field(ge=-180, le=180)] = None
    radius_m: Annotated[float | None, Field(gt=0, le=1_000_000)] = None

    @model_validator(mode="after")
    def one_source(self):
        has_geometry = self.geometry is not None
        has_point = self.latitude is not None or self.longitude is not None or self.radius_m is not None
        if has_geometry == has_point:
            raise ValueError("Provide either geometry or latitude/longitude/radius_m")
        if has_point and None in (self.latitude, self.longitude, self.radius_m):
            raise ValueError("latitude, longitude and radius_m are all required")
        return self


class MapBBoxResult(Model):
    min_longitude: float
    min_latitude: float
    max_longitude: float
    max_latitude: float
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    source_crs: str
    working_crs: str | None = None


class RoofPolygonRequest(Model):
    points: list[Coordinate2D] = Field(min_length=3, max_length=10000)
    crs: Annotated[str, Field(min_length=1, max_length=256)]
    allow_safe_repair: bool = False
    source: GeometrySource


class RoofPolygonResult(Model):
    geometry: dict
    crs: str
    area_m2: Annotated[float, Field(ge=0)]
    perimeter_m: Annotated[float, Field(ge=0)]
    centroid_longitude: float | None = None
    centroid_latitude: float | None = None
    working_crs: str
    source: GeometrySource
    accuracy_note: str


class DistanceMeasureRequest(Model):
    left: dict
    right: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)]


class DistanceMeasureResult(Model):
    distance_m: Annotated[float, Field(ge=0)]
    input_crs: str
    working_crs: str
    accuracy_note: str


class LocalXYRequest(Model):
    coordinate: Coordinate2D
    origin: Coordinate2D
    crs: Annotated[str, Field(min_length=1, max_length=256)] = "EPSG:4326"


class LocalXYResult(Model):
    x_east_m: float
    y_north_m: float
    input_crs: str
    working_crs: str
    origin: Coordinate2D
    local_frame_definition: str


class KMLExportRequest(Model):
    name: Annotated[str, Field(min_length=1, max_length=256)]
    geometry: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)] = "EPSG:4326"


class TrueScaleLayoutRequest(Model):
    boundary: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)]
    exclusions: list[dict] = Field(default_factory=list, max_length=500)
    module_width_m: Annotated[float, Field(gt=0, le=20)]
    module_height_m: Annotated[float, Field(gt=0, le=20)]
    orientation_deg: float = 0.0
    gap_x_m: Annotated[float, Field(ge=0, le=10)] = 0.0
    gap_y_m: Annotated[float, Field(ge=0, le=10)] = 0.0
    setback_m: Annotated[float, Field(ge=0, le=100)] = 0.0
    max_module_count: Annotated[int, Field(ge=1, le=50000)] = 50000


class TrueScaleLayoutResult(Model):
    module_polygons: list[dict]
    module_count: Annotated[int, Field(ge=0)]
    gross_area_m2: Annotated[float, Field(ge=0)]
    usable_area_m2: Annotated[float, Field(ge=0)]
    packed_module_area_m2: Annotated[float, Field(ge=0)]
    coverage_fraction: Fraction
    orientation_deg: float
    input_crs: str
    working_crs: str
    accuracy_note: str


GIS_ERROR_CODES = (
    "INVALID_GEOMETRY",
    "INVALID_COORDINATE",
    "UNSUPPORTED_CRS",
    "CRS_TRANSFORM_FAILED",
    "SITE_AREA_TOO_SMALL",
    "SITE_GEOMETRY_EMPTY",
)

GIS_WARNING_CODES = (
    "GEOMETRY_REPAIRED",
    "CROSS_UTM_ZONE_LOCAL_PROJECTION",
)
