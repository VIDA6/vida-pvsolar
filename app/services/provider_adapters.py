"""Provider-neutral adapters over existing external-service integrations."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from ..platform.gis import GeometryValidationRequest
from ..platform.providers import (
    BuildingGeometryQuery,
    ElevationQuery,
    ImageryQuery,
    ProviderMetadata,
    ProviderResult,
    TerrainQuery,
)
from . import earth_engine, google_solar


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _google_metadata(
    dataset_product: str,
    *,
    payload: dict | None = None,
    coverage: str = "UNKNOWN",
    crs: str | None = None,
) -> ProviderMetadata:
    payload = payload or {}
    imagery_date = payload.get("imageryDate")
    acquisition_date = None
    if isinstance(imagery_date, dict):
        try:
            acquisition_date = date(
                int(imagery_date["year"]),
                int(imagery_date["month"]),
                int(imagery_date["day"]),
            )
        except (KeyError, TypeError, ValueError):
            acquisition_date = None

    resolution = payload.get("pixelSizeMeters")
    if not isinstance(resolution, (int, float)) or resolution <= 0:
        resolution = None

    raw_id = payload.get("name")
    if raw_id is not None:
        raw_id = str(raw_id)

    return ProviderMetadata(
        provider="GOOGLE_SOLAR",
        dataset_product=dataset_product,
        retrieved_at=_utcnow(),
        source_reference=f"{google_solar.BASE}/{dataset_product}",
        license_usage_metadata=(
            "Google Maps Platform provider terms and project entitlement apply; "
            "Vida does not relicense provider data."
        ),
        resolution_m=resolution,
        crs=crs,
        acquisition_date=acquisition_date,
        confidence=None,
        coverage=coverage,
        raw_provider_id=raw_id,
    )


def _configuration_required(dataset_product: str) -> ProviderResult:
    return ProviderResult(
        state="CONFIGURATION_REQUIRED",
        metadata=_google_metadata(dataset_product),
        warnings=["GOOGLE_MAPS_SOLAR_API_KEY is not configured"],
    )


def _provider_failure(dataset_product: str, exc: RuntimeError) -> ProviderResult:
    message = str(exc)
    if "HTTP 404" in message:
        return ProviderResult(
            state="NO_COVERAGE",
            metadata=_google_metadata(dataset_product, coverage="NONE"),
            warnings=["Provider reported no coverage for the requested location."],
        )
    return ProviderResult(
        state="ERROR",
        metadata=_google_metadata(dataset_product),
        warnings=[message],
    )


def _explicit_building_geometry(payload: dict) -> dict | None:
    candidate = payload.get("buildingFootprint")
    if not isinstance(candidate, dict):
        candidate = payload.get("geometry")
    if not isinstance(candidate, dict):
        return None

    from . import gis

    validation = gis.validate_geometry(
        GeometryValidationRequest(
            geometry=candidate,
            crs="EPSG:4326",
            allow_safe_repair=False,
        )
    )
    if not validation.valid or validation.normalized_geometry is None:
        return None
    if validation.geometry_type not in {"Polygon", "MultiPolygon"}:
        return None
    return validation.normalized_geometry


class GoogleSolarProvider:
    """Normalized Google Solar provider without changing legacy adapter calls."""

    provider_id = "GOOGLE_SOLAR"

    async def get_building_geometry(
        self,
        request: BuildingGeometryQuery,
    ) -> ProviderResult:
        if not google_solar.status()["configured"]:
            return _configuration_required("buildingInsights:findClosest")
        try:
            payload = await google_solar.building_insights(
                request.latitude,
                request.longitude,
                request.required_quality,
            )
        except RuntimeError as exc:
            return _provider_failure("buildingInsights:findClosest", exc)

        geometry = _explicit_building_geometry(payload)
        metadata = _google_metadata(
            "buildingInsights:findClosest",
            payload=payload,
            crs="EPSG:4326" if geometry is not None else None,
        )
        normalized = {
            key: payload[key]
            for key in (
                "center",
                "imageryDate",
                "imageryQuality",
                "postalCode",
                "administrativeArea",
                "statisticalArea",
                "regionCode",
                "solarPotential",
            )
            if key in payload
        }
        if geometry is None:
            return ProviderResult(
                state="NO_USABLE_GEOMETRY",
                metadata=metadata,
                data={"building_insights": normalized},
                warnings=[
                    "Google Solar response contained no explicit validated building footprint; "
                    "Vida did not convert a bounding box into a roof/building polygon."
                ],
            )
        return ProviderResult(
            state="LIVE",
            metadata=metadata,
            geometry=geometry,
            data={"building_insights": normalized},
        )

    async def get_imagery(self, request: ImageryQuery) -> ProviderResult:
        if not google_solar.status()["configured"]:
            return _configuration_required("dataLayers:get")
        try:
            payload = await google_solar.data_layers(
                request.latitude,
                request.longitude,
                request.radius_m,
                request.required_quality,
            )
        except RuntimeError as exc:
            return _provider_failure("dataLayers:get", exc)

        layer_keys = (
            "rgbUrl",
            "dsmUrl",
            "maskUrl",
            "annualFluxUrl",
            "monthlyFluxUrl",
            "hourlyShadeUrls",
        )
        layers = {key: payload[key] for key in layer_keys if key in payload}
        if not layers:
            return ProviderResult(
                state="NO_COVERAGE",
                metadata=_google_metadata(
                    "dataLayers:get",
                    payload=payload,
                    coverage="NONE",
                ),
                warnings=["Provider response contained no supported imagery/data-layer references."],
            )

        metadata = _google_metadata(
            "dataLayers:get",
            payload=payload,
            coverage="UNKNOWN",
            crs=None,
        )
        return ProviderResult(
            state="LIVE",
            metadata=metadata,
            data={
                "layers": layers,
                "imagery_quality": payload.get("imageryQuality"),
            },
        )


class EarthEngineProviderBoundary:
    """Status-only boundary; no Earth Engine data query is claimed."""

    provider_id = "EARTH_ENGINE"

    def _foundation(self, dataset_product: str) -> ProviderResult:
        status = earth_engine.status()
        return ProviderResult(
            state="FOUNDATION_ONLY",
            metadata=ProviderMetadata(
                provider=self.provider_id,
                dataset_product=dataset_product,
                retrieved_at=_utcnow(),
                source_reference="Google Earth Engine adapter boundary",
                license_usage_metadata=(
                    "Dataset-specific terms are not known until a concrete Earth Engine "
                    "dataset/query adapter is selected."
                ),
                coverage="UNKNOWN",
            ),
            data={"runtime_status": status},
            warnings=[
                "Earth Engine initialization/status exists, but no validated dataset-query "
                "adapter is implemented."
            ],
        )

    async def get_imagery(self, request: ImageryQuery) -> ProviderResult:
        return self._foundation("imagery-query")

    async def get_terrain(self, request: TerrainQuery) -> ProviderResult:
        return self._foundation("terrain-query")

    async def get_elevation(self, request: ElevationQuery) -> ProviderResult:
        return self._foundation("elevation-query")
