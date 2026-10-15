from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime

import pytest
from pydantic import ValidationError

from app.platform.providers import (
    BuildingGeometryProvider,
    BuildingGeometryQuery,
    ElevationProvider,
    ElevationQuery,
    GeocodeProvider,
    ImageryProvider,
    ImageryQuery,
    ProviderMetadata,
    SolarResourceProvider,
    TerrainProvider,
    TerrainQuery,
)
from app.services import earth_engine, google_solar
from app.services.provider_adapters import (
    EarthEngineProviderBoundary,
    GoogleSolarProvider,
)


def _building_query():
    return BuildingGeometryQuery(
        latitude=35.7,
        longitude=51.4,
        required_quality="BASE",
    )


def _imagery_query():
    return ImageryQuery(
        latitude=35.7,
        longitude=51.4,
        radius_m=100,
        required_quality="BASE",
    )


def test_provider_contracts_are_canonical_and_importable():
    assert ImageryProvider
    assert BuildingGeometryProvider
    assert TerrainProvider
    assert ElevationProvider
    assert GeocodeProvider
    assert SolarResourceProvider


def test_provider_metadata_requires_timezone_aware_retrieval():
    with pytest.raises(ValidationError):
        ProviderMetadata(
            provider="X",
            dataset_product="Y",
            retrieved_at=datetime(2026, 1, 1),
            source_reference="pytest",
        )


def test_google_solar_without_credentials_is_configuration_required(monkeypatch):
    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key=""),
    )

    async def must_not_call(*args, **kwargs):
        raise AssertionError("network/provider call must not occur without credentials")

    monkeypatch.setattr(google_solar, "building_insights", must_not_call)
    result = asyncio.run(
        GoogleSolarProvider().get_building_geometry(_building_query())
    )
    assert result.state == "CONFIGURATION_REQUIRED"
    assert result.geometry is None
    assert result.metadata.provider == "GOOGLE_SOLAR"


def test_google_building_insights_does_not_invent_footprint_from_bbox(monkeypatch):
    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key="SECRET"),
    )

    async def payload(*args, **kwargs):
        return {
            "name": "buildings/test",
            "boundingBox": {
                "sw": {"latitude": 35.699, "longitude": 51.399},
                "ne": {"latitude": 35.701, "longitude": 51.401},
            },
            "center": {"latitude": 35.7, "longitude": 51.4},
            "imageryDate": {"year": 2025, "month": 6, "day": 1},
            "imageryQuality": "HIGH",
        }

    monkeypatch.setattr(google_solar, "building_insights", payload)
    result = asyncio.run(
        GoogleSolarProvider().get_building_geometry(_building_query())
    )
    assert result.state == "NO_USABLE_GEOMETRY"
    assert result.geometry is None
    assert result.metadata.raw_provider_id == "buildings/test"
    assert result.metadata.acquisition_date.isoformat() == "2025-06-01"
    assert "boundingBox" not in result.data["building_insights"]
    assert "SECRET" not in result.model_dump_json()


def test_google_explicit_provider_footprint_is_validated_and_normalized(monkeypatch):
    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key="SECRET"),
    )

    footprint = {
        "type": "Polygon",
        "coordinates": [[
            [51.4, 35.7],
            [51.4001, 35.7],
            [51.4001, 35.7001],
            [51.4, 35.7001],
            [51.4, 35.7],
        ]],
    }

    async def payload(*args, **kwargs):
        return {
            "name": "buildings/explicit",
            "buildingFootprint": footprint,
            "imageryDate": {"year": 2025, "month": 6, "day": 2},
        }

    monkeypatch.setattr(google_solar, "building_insights", payload)
    result = asyncio.run(
        GoogleSolarProvider().get_building_geometry(_building_query())
    )
    assert result.state == "LIVE"
    assert result.geometry["type"] == "Polygon"
    assert result.metadata.crs == "EPSG:4326"
    assert result.metadata.raw_provider_id == "buildings/explicit"


def test_google_data_layers_are_normalized_without_key_leakage(monkeypatch):
    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key="SECRET"),
    )

    async def payload(*args, **kwargs):
        return {
            "rgbUrl": "https://provider.example/rgb",
            "dsmUrl": "https://provider.example/dsm",
            "maskUrl": "https://provider.example/mask",
            "imageryDate": {"year": 2025, "month": 7, "day": 3},
            "pixelSizeMeters": 0.25,
            "imageryQuality": "HIGH",
        }

    monkeypatch.setattr(google_solar, "data_layers", payload)
    result = asyncio.run(GoogleSolarProvider().get_imagery(_imagery_query()))
    assert result.state == "LIVE"
    assert result.metadata.resolution_m == pytest.approx(0.25)
    assert result.metadata.acquisition_date.isoformat() == "2025-07-03"
    assert set(result.data["layers"]) == {"rgbUrl", "dsmUrl", "maskUrl"}
    assert "SECRET" not in result.model_dump_json()


def test_google_404_maps_to_no_coverage(monkeypatch):
    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key="SECRET"),
    )

    async def missing(*args, **kwargs):
        raise RuntimeError("Google Solar API returned HTTP 404; provider data unavailable")

    monkeypatch.setattr(google_solar, "building_insights", missing)
    result = asyncio.run(
        GoogleSolarProvider().get_building_geometry(_building_query())
    )
    assert result.state == "NO_COVERAGE"
    assert result.metadata.coverage == "NONE"
    assert result.geometry is None


def test_earth_engine_query_boundary_remains_foundation_only(monkeypatch):
    monkeypatch.setattr(
        earth_engine,
        "status",
        lambda: {
            "state": "EARTH_ENGINE_READY_NOT_LIVE",
            "library_available": True,
            "project_configured": True,
            "service_account_json_configured": False,
        },
    )
    provider = EarthEngineProviderBoundary()
    imagery = asyncio.run(provider.get_imagery(_imagery_query()))
    terrain = asyncio.run(
        provider.get_terrain(
            TerrainQuery(
                geometry={
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
                },
                crs="EPSG:4326",
            )
        )
    )
    elevation = asyncio.run(
        provider.get_elevation(ElevationQuery(latitude=35.7, longitude=51.4))
    )
    assert imagery.state == "FOUNDATION_ONLY"
    assert terrain.state == "FOUNDATION_ONLY"
    assert elevation.state == "FOUNDATION_ONLY"
    assert imagery.data["runtime_status"]["state"] == "EARTH_ENGINE_READY_NOT_LIVE"
