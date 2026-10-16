from __future__ import annotations

import math

import pytest
from hypothesis import given, strategies as st

from app.main import app
from app.platform.gis import (
    Coordinate2D,
    DistanceMeasureRequest,
    GeocodeResult,
    GeometrySource,
    KMLExportRequest,
    LocalXYRequest,
    MapBBoxRequest,
    RoofPolygonRequest,
    TrueScaleLayoutRequest,
)
from app.services import gis


def _source() -> GeometrySource:
    return GeometrySource(
        source_type="USER_DRAWN",
        source="pytest",
        confidence=1.0,
    )


def _projected_square(size: float = 100.0) -> dict:
    x0, y0 = 500000.0, 3900000.0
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


class DummyGeocoder:
    provider_id = "dummy"

    def geocode(self, query: str) -> GeocodeResult:
        return GeocodeResult(
            query=query,
            latitude=35.7,
            longitude=51.4,
            formatted_address="Test address",
            provider=self.provider_id,
            provider_reference="dummy:1",
            confidence=0.9,
        )

    def reverse_geocode(self, latitude: float, longitude: float) -> GeocodeResult:
        return GeocodeResult(
            latitude=latitude,
            longitude=longitude,
            formatted_address="Reverse test address",
            provider=self.provider_id,
            provider_reference="dummy:2",
            confidence=0.9,
        )


def test_geocode_contract_is_provider_neutral_and_fails_closed():
    gis.configure_geocode_provider(None)
    with pytest.raises(RuntimeError, match="GEOCODE_PROVIDER_UNCONFIGURED"):
        gis.geocode("Tehran")

    provider = DummyGeocoder()
    try:
        gis.configure_geocode_provider(provider)
        forward = gis.geocode("Tehran")
        reverse = gis.reverse_geocode(35.7, 51.4)
        assert forward.provider == "dummy"
        assert forward.query == "Tehran"
        assert reverse.provider_reference == "dummy:2"
    finally:
        gis.configure_geocode_provider(None)


def test_point_radius_bbox_uses_metric_projection_not_degree_delta():
    result = gis.get_map_bbox(
        MapBBoxRequest(latitude=35.7, longitude=51.4, radius_m=1000)
    )
    assert result.crs == "EPSG:4326"
    assert "32639" in (result.working_crs or "")
    assert result.min_longitude < 51.4 < result.max_longitude
    assert result.min_latitude < 35.7 < result.max_latitude
    # One kilometre is a small local span, but it is not treated as one degree.
    assert result.max_longitude - result.min_longitude < 0.1
    assert result.max_latitude - result.min_latitude < 0.1


def test_geometry_bbox_transforms_projected_input_to_wgs84():
    result = gis.get_map_bbox(
        MapBBoxRequest(geometry=_projected_square(), crs="EPSG:32639")
    )
    assert result.crs == "EPSG:4326"
    assert 50 < result.min_longitude < 52
    assert 34 < result.min_latitude < 36
    assert result.max_longitude > result.min_longitude
    assert result.max_latitude > result.min_latitude


def test_roof_polygon_from_points_is_closed_measured_and_source_linked():
    points = [
        Coordinate2D(x=500000, y=3900000),
        Coordinate2D(x=500100, y=3900000),
        Coordinate2D(x=500100, y=3900100),
        Coordinate2D(x=500000, y=3900100),
    ]
    result = gis.roof_polygon_from_points(
        RoofPolygonRequest(
            points=points,
            crs="EPSG:32639",
            source=_source(),
        )
    )
    ring = result.geometry["coordinates"][0]
    assert ring[0] == ring[-1]
    assert result.area_m2 == pytest.approx(10000.0)
    assert result.perimeter_m == pytest.approx(400.0)
    assert result.source.source == "pytest"
    assert result.working_crs == "EPSG:32639"


def test_measure_polygon_distance_and_local_xy():
    metrics = gis.measure_polygon(_projected_square(), "EPSG:32639")
    assert metrics.area_m2 == pytest.approx(10000.0)

    distance = gis.measure_distance(
        DistanceMeasureRequest(
            left={"type": "Point", "coordinates": [500000, 3900000]},
            right={"type": "Point", "coordinates": [500100, 3900000]},
            crs="EPSG:32639",
        )
    )
    assert distance.distance_m == pytest.approx(100.0)

    local = gis.coordinate_to_local_xy(
        LocalXYRequest(
            coordinate=Coordinate2D(x=500100, y=3900000),
            origin=Coordinate2D(x=500000, y=3900000),
            crs="EPSG:32639",
        )
    )
    assert local.x_east_m == pytest.approx(100.0, abs=0.2)
    assert local.y_north_m == pytest.approx(0.0, abs=0.2)
    assert "+proj=aeqd" in local.working_crs


@given(
    ax=st.floats(-500, 500, allow_nan=False, allow_infinity=False),
    ay=st.floats(-500, 500, allow_nan=False, allow_infinity=False),
    bx=st.floats(-500, 500, allow_nan=False, allow_infinity=False),
    by=st.floats(-500, 500, allow_nan=False, allow_infinity=False),
)
def test_distance_is_nonnegative_and_symmetric(ax, ay, bx, by):
    left = {"type": "Point", "coordinates": [500000 + ax, 3900000 + ay]}
    right = {"type": "Point", "coordinates": [500000 + bx, 3900000 + by]}
    ab = gis.measure_distance(
        DistanceMeasureRequest(left=left, right=right, crs="EPSG:32639")
    )
    ba = gis.measure_distance(
        DistanceMeasureRequest(left=right, right=left, crs="EPSG:32639")
    )
    assert ab.distance_m >= 0
    assert ba.distance_m >= 0
    assert ab.distance_m == pytest.approx(ba.distance_m, abs=1e-8)


def test_kml_export_transforms_projected_geometry_to_wgs84():
    kml = gis.export_kml(
        KMLExportRequest(
            name="test-point",
            geometry={"type": "Point", "coordinates": [500000, 3900000]},
            crs="EPSG:32639",
        )
    )
    assert "<kml " in kml
    assert "<Point>" in kml
    assert "500000.00000000" not in kml


def test_true_scale_layout_reuses_existing_packing_engine_deterministically():
    req = TrueScaleLayoutRequest(
        boundary=_projected_square(20.2),
        crs="EPSG:32639",
        module_width_m=2.0,
        module_height_m=1.0,
        gap_x_m=0.1,
        gap_y_m=0.1,
        setback_m=0.0,
        orientation_deg=0.0,
        max_module_count=500,
    )
    first = gis.true_scale_layout(req)
    second = gis.true_scale_layout(req)
    assert first.module_count == second.module_count
    assert first.module_polygons == second.module_polygons
    assert first.module_count > 0
    assert first.gross_area_m2 == pytest.approx(20.2 * 20.2, rel=1e-9)
    assert 0 <= first.coverage_fraction <= 1
    assert first.packed_module_area_m2 <= first.usable_area_m2 + 1e-6
    assert first.input_crs == "EPSG:32639"


def test_geospatial_rest_facade_routes_are_registered():
    paths = {getattr(route, "path", None) for route in app.routes}
    assert {
        "/v1/gis/geocode",
        "/v1/gis/reverse-geocode",
        "/v1/gis/map-bbox",
        "/v1/gis/roof-polygon",
        "/v1/gis/measure-polygon",
        "/v1/gis/measure-distance",
        "/v1/gis/local-xy",
        "/v1/gis/export-kml",
        "/v1/gis/true-scale-layout",
    } <= paths
