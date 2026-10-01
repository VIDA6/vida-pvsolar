from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, Field


class PVsystParseRequest(BaseModel):
    filename: str
    content_text: str | None = None
    content_base64: str | None = None


class XYZPoint(BaseModel):
    x: float
    y: float
    z: float


class PlaneFitRequest(BaseModel):
    points: list[XYZPoint] = Field(min_length=3)


class ModuleSpec(BaseModel):
    width_m: float = Field(gt=0)
    height_m: float = Field(gt=0)
    gap_x_m: float = Field(default=0.02, ge=0)
    gap_y_m: float = Field(default=0.02, ge=0)
    footprint_rotation_deg: float = 0.0


class LayoutRequest(BaseModel):
    boundary: dict[str, Any]
    exclusions: list[dict[str, Any]] = []
    crs: Literal["EPSG:4326", "metric"] = "EPSG:4326"
    module: ModuleSpec
    setback_m: float = Field(default=0.0, ge=0)
    max_panels: int = Field(default=10000, ge=1, le=50000)


class KMLRequest(BaseModel):
    name: str = "Vida PVSolar Project"
    feature_collection: dict[str, Any]


class ForecastRow(BaseModel):
    features: list[float]
    target: float | None = None


class RidgeForecastRequest(BaseModel):
    train: list[ForecastRow] = Field(min_length=3)
    predict: list[ForecastRow] = Field(min_length=1)
    alpha: float = Field(default=1.0, ge=0)
    feature_names: list[str] | None = None


class TelemetryNormalizeRequest(BaseModel):
    vendor: str = "generic"
    payload: dict[str, Any]
    mapping: dict[str, str] | None = None


class EarthEngineInitRequest(BaseModel):
    project: str | None = None


class GoogleSolarBuildingRequest(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    required_quality: Literal["BASE", "MEDIUM", "HIGH"] = "BASE"


class GoogleSolarLayersRequest(GoogleSolarBuildingRequest):
    radius_meters: int = Field(default=50, ge=10, le=100)
