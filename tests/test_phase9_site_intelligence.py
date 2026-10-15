from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.platform.gis import (
    ExclusionZone,
    GeometryBinaryRequest,
    GeometryBufferRequest,
    GeometrySource,
    GeometryTransformRequest,
    GeometryValidationRequest,
    UsableAreaRequest,
)
from app.platform.site_intelligence import (
    SiteIntelligenceRequest,
    SiteObservation,
    SiteSuitabilityRequest,
    SuitabilityCriterion,
    TerrainSample,
)
from app.platform.solar_resource import (
    SolarResourcePoint,
    SolarResourceQuery,
)
from app.services import gis, site_intelligence, solar_resource


def projected_square(x0=500000.0, y0=3900000.0, size=100.0):
    return {
        "type": "Polygon",
        "coordinates": [[
            [x0, y0],
            [x0 + size, y0],
            [x0 + size, y0 + size],
            [x0, y0 + size],
            [x0, y0],
        ]],
    }
def test_projected_area_perimeter_and_centroid():
    result = gis.geometry_metrics(projected_square(), "EPSG:32639")
    assert result.area_m2 == pytest.approx(10000.0)
    assert result.perimeter_m == pytest.approx(400.0)
    assert result.centroid_x == pytest.approx(500050.0)
    assert result.centroid_y == pytest.approx(3900050.0)
    assert result.working_crs == "EPSG:32639"


def test_geographic_geometry_uses_metric_projection():
    polygon = {
        "type": "Polygon",
        "coordinates": [[
            [51.39, 35.69], [51.391, 35.69],
            [51.391, 35.691], [51.39, 35.691],
            [51.39, 35.69],
        ]],
    }
    result = gis.geometry_metrics(polygon, "EPSG:4326")
    assert result.area_m2 > 0
    assert result.perimeter_m > 0
    assert "32639" in result.working_crs
    assert result.crosses_utm_zone is False


def test_cross_utm_zone_falls_back_to_local_projection():
    polygon = {
        "type": "Polygon",
        "coordinates": [[
            [5.9, 50.0], [6.1, 50.0],
            [6.1, 50.1], [5.9, 50.1],
            [5.9, 50.0],
        ]],
    }
    result = gis.geometry_metrics(polygon, "EPSG:4326")
    assert result.crosses_utm_zone is True
    assert "+proj=aeqd" in result.working_crs
def test_invalid_geometry_repair_is_explicit():
    bowtie = {
        "type": "Polygon",
        "coordinates": [[
            [0, 0], [1, 1], [1, 0], [0, 1], [0, 0],
        ]],
    }
    blocked = gis.validate_geometry(
        GeometryValidationRequest(
            geometry=bowtie, crs="EPSG:4326", allow_safe_repair=False
        )
    )
    repaired = gis.validate_geometry(
        GeometryValidationRequest(
            geometry=bowtie, crs="EPSG:4326", allow_safe_repair=True
        )
    )
    assert blocked.valid is False
    assert "INVALID_GEOMETRY" in blocked.errors
    assert repaired.valid is True
    assert repaired.repair_applied is True
    assert "GEOMETRY_REPAIRED" in repaired.warnings


def test_transform_roundtrip_is_stable():
    point = {"type": "Point", "coordinates": [51.4, 35.7]}
    projected = gis.transform_geometry(
        GeometryTransformRequest(
            geometry=point,
            source_crs="EPSG:4326",
            target_crs="EPSG:32639",
        )
    )
    back = gis.transform_geometry(
        GeometryTransformRequest(
            geometry=projected,
            source_crs="EPSG:32639",
            target_crs="EPSG:4326",
        )
    )
    lon, lat = back["coordinates"]
    assert lon == pytest.approx(51.4, abs=1e-7)
    assert lat == pytest.approx(35.7, abs=1e-7)
def test_buffer_binary_and_usable_area():
    site = projected_square()
    source = GeometrySource(
        source_type="USER_DRAWN", source="pytest", confidence=1.0
    )
    exclusion = {
        "type": "Polygon",
        "coordinates": [[
            [500040, 3900040], [500060, 3900040],
            [500060, 3900060], [500040, 3900060],
            [500040, 3900040],
        ]],
    }
    usable = gis.usable_area(
        UsableAreaRequest(
            site_geometry=site,
            site_crs="EPSG:32639",
            exclusions=[
                ExclusionZone(
                    exclusion_id="ex.1",
                    geometry=exclusion,
                    crs="EPSG:32639",
                    reason="test exclusion",
                    source=source,
                )
            ],
        )
    )
    assert usable.gross_area_m2 == pytest.approx(10000.0)
    assert usable.excluded_area_m2 == pytest.approx(400.0)
    assert usable.usable_area_m2 == pytest.approx(9600.0)
    assert usable.usable_fraction == pytest.approx(0.96)

    distance = gis.binary_operation(
        GeometryBinaryRequest(
            left={"type": "Point", "coordinates": [500000, 3900000]},
            right={"type": "Point", "coordinates": [500100, 3900000]},
            crs="EPSG:32639",
            operation="DISTANCE",
        )
    )
    assert distance.value == pytest.approx(100.0)
    assert distance.unit == "m"
def measured_resource():
    points = [
        SolarResourcePoint(
            timestamp=datetime(2026, 1, 1, h, tzinfo=timezone.utc),
            ghi_w_m2=500 + h * 10,
            dni_w_m2=700 + h * 10,
            dhi_w_m2=100 + h * 5,
            temperature_c=5 + h,
            wind_speed_m_s=2 + h * 0.1,
            timezone="UTC",
            source="weather-station",
            quality="MEASURED",
            confidence=0.98,
        )
        for h in range(3)
    ]
    return asyncio.run(
        solar_resource.query_resource(
            SolarResourceQuery(
                provider="MEASURED_WEATHER",
                latitude_deg=35.7,
                longitude_deg=51.4,
                points=points,
            )
        )
    )


def test_measured_resource_summary_and_design_conditions():
    result = measured_resource()
    assert result.state == "MEASURED"
    assert result.annual_ghi_kwh_m2 == pytest.approx((500 + 510 + 520) / 1000)
    assert result.minimum_temperature_c == 5
    assert result.maximum_temperature_c == 7

    dc = solar_resource.design_conditions_from_resource(
        result, altitude_m=1200
    )
    assert dc.minimum_ambient_temperature_c == 5
    assert dc.maximum_ambient_temperature_c == 7
    assert dc.altitude_m == 1200
    assert dc.source_type == "MEASURED"
def test_pvgis_parser_accepts_hourly_tmy_shape():
    rows = []
    for i in range(8760):
        day = 1 + (i // 24) % 28
        month = 1 + (i // (24 * 28)) % 12
        hour = i % 24
        rows.append({
            "time(UTC)": f"2020{month:02d}{day:02d}:{hour:02d}00",
            "T2m": 20.0,
            "RH": 50.0,
            "G(h)": 300.0,
            "Gb(n)": 400.0,
            "Gd(h)": 100.0,
            "IR(h)": 300.0,
            "WS10m": 2.0,
            "WD10m": 180.0,
            "SP": 101000.0,
        })
    result = solar_resource._parse_pvgis_payload({
        "outputs": {"tmy_hourly": rows},
        "inputs": {"location": {"latitude": 35.7, "longitude": 51.4}},
        "meta": {"source": "pytest"},
    })
    assert result.provider == "PVGIS"
    assert result.state == "LIVE"
    assert len(result.points) == 8760
    assert result.annual_ghi_kwh_m2 == pytest.approx(2628.0)


def test_provider_status_does_not_claim_earth_engine_live():
    status = solar_resource.provider_status()
    providers = {x.provider: x for x in status.providers}
    assert providers["PVGIS"].implementation_status == "IMPLEMENTED"
    assert providers["EARTH_ENGINE"].implementation_status == "FOUNDATION_ONLY"
    assert providers["EARTH_ENGINE"].live is False
def test_site_intelligence_builds_terrain_resource_and_completeness():
    req = SiteIntelligenceRequest(
        site_id="site.1",
        project_id="project.1",
        latitude_deg=35.7,
        longitude_deg=51.4,
        site_type="GROUND",
        source_type="MEASURED",
        source="survey",
        confidence=0.95,
        geometry=projected_square(),
        crs="EPSG:32639",
        terrain_samples=[
            TerrainSample(elevation_m=1200, slope_deg=4, aspect_deg=350),
            TerrainSample(elevation_m=1210, slope_deg=6, aspect_deg=10),
        ],
        solar_resource=measured_resource(),
    )
    result = site_intelligence.build_site_intelligence(req)
    assert result.area_m2 == pytest.approx(10000.0)
    assert result.terrain.mean_elevation_m == pytest.approx(1205.0)
    assert result.terrain.mean_slope_deg == pytest.approx(5.0)
    assert result.terrain.mean_aspect_deg == pytest.approx(0.0, abs=1e-8)
    assert result.completeness_fraction == 1.0
    assert result.design_conditions.altitude_m == pytest.approx(1205.0)
    assert result.missing_metrics == []
def base_site(protected=False):
    return site_intelligence.build_site_intelligence(
        SiteIntelligenceRequest(
            site_id="site.suitability",
            project_id="project.1",
            latitude_deg=35.7,
            longitude_deg=51.4,
            site_type="GROUND",
            source_type="MEASURED",
            source="survey",
            confidence=0.95,
            observations=[
                SiteObservation(
                    metric="GHI_KWH_M2_YEAR", value=1800.0,
                    unit="kWh/m2/year", source_type="PROVIDER",
                    source="resource", confidence=0.9, quality="VERIFIED",
                ),
                SiteObservation(
                    metric="SLOPE_DEG", value=4.0, unit="deg",
                    source_type="MEASURED", source="survey",
                    confidence=0.98, quality="MEASURED",
                ),
                SiteObservation(
                    metric="PROTECTED_AREA", value=protected,
                    source_type="MAP_DATA", source="protected-area-layer",
                    confidence=0.9, quality="VERIFIED",
                ),
            ],
        )
    )


def criteria():
    return [
        SuitabilityCriterion(
            criterion_id="protected", metric="PROTECTED_AREA",
            criterion_type="HARD_CONSTRAINT",
            mode="EXCLUDE_IF_TRUE", weight=5,
        ),
        SuitabilityCriterion(
            criterion_id="ghi", metric="GHI_KWH_M2_YEAR",
            criterion_type="SOFT_CRITERION",
            mode="MAXIMIZE", weight=3,
            score_min=1200, score_max=1900,
        ),
        SuitabilityCriterion(
            criterion_id="slope", metric="SLOPE_DEG",
            criterion_type="SOFT_CRITERION",
            mode="MINIMIZE", weight=2,
            score_min=0, score_max=20,
        ),
    ]
def test_suitability_hard_and_soft_logic():
    suitable = site_intelligence.evaluate_suitability(
        SiteSuitabilityRequest(
            site=base_site(False),
            criteria=criteria(),
            suitable_score_min=0.75,
            conditional_score_min=0.45,
        )
    )
    assert suitable.classification == "SUITABLE"
    assert suitable.score is not None
    assert suitable.blockers == []

    excluded = site_intelligence.evaluate_suitability(
        SiteSuitabilityRequest(
            site=base_site(True),
            criteria=criteria(),
            suitable_score_min=0.75,
            conditional_score_min=0.45,
        )
    )
    assert excluded.classification == "EXCLUDED"
    assert "HARD_CONSTRAINT:protected" in excluded.blockers


def test_missing_required_metric_is_unverified():
    req = SiteSuitabilityRequest(
        site=base_site(False),
        criteria=[
            SuitabilityCriterion(
                criterion_id="grid", metric="GRID_DISTANCE_M",
                criterion_type="SOFT_CRITERION",
                mode="MINIMIZE", weight=1,
                score_min=0, score_max=10000,
            )
        ],
        suitable_score_min=0.7,
        conditional_score_min=0.4,
    )
    result = site_intelligence.evaluate_suitability(req)
    assert result.classification == "UNVERIFIED"
    assert "MISSING_REQUIRED_METRIC:GRID_DISTANCE_M" in result.warnings
def test_phase9_api_contracts():
    client = TestClient(app)
    status = client.get("/v1/site/providers/status")
    assert status.status_code == 200
    assert any(
        x["provider"] == "EARTH_ENGINE"
        and x["implementation_status"] == "FOUNDATION_ONLY"
        for x in status.json()["providers"]
    )

    validate = client.post(
        "/v1/gis/geometry/validate",
        json={
            "geometry": projected_square(),
            "crs": "EPSG:32639",
            "allow_safe_repair": False,
        },
    )
    assert validate.status_code == 200
    assert validate.json()["valid"] is True

    usable = client.post(
        "/v1/site/usable-area",
        json={
            "site_geometry": projected_square(),
            "site_crs": "EPSG:32639",
            "exclusions": [],
            "boundary_setback_m": 0,
        },
    )
    assert usable.status_code == 200
    assert usable.json()["usable_area_m2"] == pytest.approx(10000.0)


def test_earth_engine_resource_query_fails_explicitly():
    client = TestClient(app)
    response = client.post(
        "/v1/solar-resource/query",
        json={
            "provider": "EARTH_ENGINE",
            "latitude_deg": 35.7,
            "longitude_deg": 51.4,
            "points": [],
        },
    )
    assert response.status_code == 503
    assert "NOT_IMPLEMENTED" in response.json()["detail"]
