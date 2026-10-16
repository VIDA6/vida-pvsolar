"""Provider-neutral external geospatial/resource contracts.

These contracts normalize provider metadata and failure states without making a
provider-specific schema part of Vida's core engineering models.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal, Protocol

from pydantic import Field, model_validator

from .models import Model


ProviderState = Literal[
    "LIVE",
    "CONFIGURATION_REQUIRED",
    "NO_COVERAGE",
    "NO_USABLE_GEOMETRY",
    "ERROR",
    "FOUNDATION_ONLY",
]
ProviderCoverage = Literal["FULL", "PARTIAL", "NONE", "UNKNOWN"]


class ProviderMetadata(Model):
    provider: Annotated[str, Field(min_length=1, max_length=128)]
    dataset_product: Annotated[str, Field(min_length=1, max_length=256)]
    retrieved_at: datetime
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    license_usage_metadata: str | None = None
    resolution_m: Annotated[float | None, Field(gt=0)] = None
    crs: Annotated[str | None, Field(min_length=1, max_length=256)] = None
    acquisition_date: date | None = None
    confidence: Annotated[float | None, Field(ge=0, le=1)] = None
    coverage: ProviderCoverage = "UNKNOWN"
    raw_provider_id: str | None = None

    @model_validator(mode="after")
    def aware_retrieval_time(self):
        if self.retrieved_at.tzinfo is None or self.retrieved_at.utcoffset() is None:
            raise ValueError("Provider retrieved_at must be timezone-aware")
        return self


class ProviderResult(Model):
    state: ProviderState
    metadata: ProviderMetadata
    geometry: dict | None = None
    data: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def state_consistency(self):
        if self.state == "LIVE" and self.geometry is None and not self.data:
            raise ValueError("LIVE provider result requires normalized geometry or data")
        if self.state == "NO_COVERAGE" and self.metadata.coverage != "NONE":
            raise ValueError("NO_COVERAGE requires metadata.coverage=NONE")
        return self


class ImageryQuery(Model):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    radius_m: Annotated[int, Field(gt=0, le=100000)]
    required_quality: Annotated[str, Field(min_length=1, max_length=64)]


class BuildingGeometryQuery(Model):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    required_quality: Annotated[str, Field(min_length=1, max_length=64)]


class TerrainQuery(Model):
    geometry: dict
    crs: Annotated[str, Field(min_length=1, max_length=256)]


class ElevationQuery(Model):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


class ImageryProvider(Protocol):
    provider_id: str

    async def get_imagery(self, request: ImageryQuery) -> ProviderResult: ...


class BuildingGeometryProvider(Protocol):
    provider_id: str

    async def get_building_geometry(
        self, request: BuildingGeometryQuery
    ) -> ProviderResult: ...


class TerrainProvider(Protocol):
    provider_id: str

    async def get_terrain(self, request: TerrainQuery) -> ProviderResult: ...


class ElevationProvider(Protocol):
    provider_id: str

    async def get_elevation(self, request: ElevationQuery) -> ProviderResult: ...


class GeocodeProvider(Protocol):
    provider_id: str

    def geocode(self, query: str) -> Any: ...

    def reverse_geocode(self, latitude: float, longitude: float) -> Any: ...


class SolarResourceProvider(Protocol):
    provider_id: str

    async def query(self, request: Any) -> Any: ...
