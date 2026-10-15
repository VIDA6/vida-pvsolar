from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.platform.layout3d import (
    Layout3DProjectionRequest,
    PlaneEquation,
    project_layout_to_plane,
)


client = TestClient(app)


def _feature_collection() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"panel_id": "p1"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [0.0, 0.0],
                        [2.0, 0.0],
                        [2.0, 1.0],
                        [0.0, 1.0],
                        [0.0, 0.0],
                    ]],
                },
            }
        ],
    }


def test_layout_projection_maps_metric_xy_onto_explicit_roof_plane():
    req = Layout3DProjectionRequest(
        feature_collection=_feature_collection(),
        plane=PlaneEquation(a=0.1, b=0.2, c=3.0),
        sample_mode="CENTROID_AND_VERTICES",
        sample_clearance_m=0.01,
    )
    result = project_layout_to_plane(req)

    assert result["summary"]["module_count"] == 1
    assert result["summary"]["sample_count"] == 5
    assert result["summary"]["working_crs"] == "LOCAL_METRIC_XYZ"
    assert result["summary"]["method"] == "vida_roof_plane_projection_v1"

    coords = result["features"][0]["geometry"]["coordinates"][0]
    assert coords[0] == pytest.approx([0.0, 0.0, 3.0])
    assert coords[1] == pytest.approx([2.0, 0.0, 3.2])
    assert coords[2] == pytest.approx([2.0, 1.0, 3.4])
    assert coords[3] == pytest.approx([0.0, 1.0, 3.2])

    centroid = next(
        item for item in result["shade_samples"]
        if item["sample_id"] == "p1.centroid"
    )
    assert centroid["point"]["x_m"] == pytest.approx(1.0)
    assert centroid["point"]["y_m"] == pytest.approx(0.5)
    assert centroid["point"]["z_m"] == pytest.approx(3.21)


def test_layout_projection_centroid_only_has_one_sample_per_module():
    req = Layout3DProjectionRequest(
        feature_collection=_feature_collection(),
        plane=PlaneEquation(a=0.0, b=0.0, c=2.5),
        sample_mode="CENTROID",
    )
    result = project_layout_to_plane(req)
    assert result["summary"]["sample_count"] == 1
    assert result["shade_samples"][0]["surface_id"] == "p1"


def test_layout_projection_rejects_non_feature_collection():
    with pytest.raises(ValidationError, match="FeatureCollection"):
        Layout3DProjectionRequest(
            feature_collection={"type": "Polygon", "coordinates": []},
            plane=PlaneEquation(a=0, b=0, c=0),
        )


def test_layout_projection_rejects_nonpolygon_module_geometry():
    req = Layout3DProjectionRequest(
        feature_collection={
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": {"panel_id": "bad"},
                "geometry": {"type": "Point", "coordinates": [0, 0]},
            }],
        },
        plane=PlaneEquation(a=0, b=0, c=0),
    )
    with pytest.raises(ValueError, match="nonempty Polygon"):
        project_layout_to_plane(req)


def test_layout_projection_rest_route_is_operational():
    response = client.post(
        "/v1/layout/project-3d",
        json={
            "feature_collection": _feature_collection(),
            "plane": {"a": 0.0, "b": 0.0, "c": 1.0},
            "input_crs": "metric",
            "sample_mode": "CENTROID",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["module_count"] == 1
    assert payload["features"][0]["geometry"]["coordinates"][0][0][2] == 1.0
