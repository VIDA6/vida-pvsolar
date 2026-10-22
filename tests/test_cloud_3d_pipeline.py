"""Regression tests for cloud-only layout, direct shading and OBJ export."""
import pytest

from app.services.cloud_3d_pipeline import run_cloud_3d_pipeline


def _layout():
    return {
        "feature_collection": {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": {"panel_id": "pv-1"},
                "geometry": {"type": "Polygon", "coordinates": [[
                    [0, 0], [1.3, 0], [1.3, 2.4], [0, 2.4], [0, 0]
                ]]},
            }],
        },
        "plane": {"a": 0, "b": 0, "c": 0},
    }


def _scene(triangles=None):
    return {
        "scene_id": "cloud-qa",
        "crs": "LOCAL_METRIC",
        "source": "explicit synthetic test geometry",
        "triangles": triangles or [],
    }


def test_cloud_pipeline_clear_sky_exports_valid_obj():
    result = run_cloud_3d_pipeline(
        layout=_layout(), scene=_scene(),
        solar_azimuth_deg=180, solar_elevation_deg=45,
    )
    assert result["qa"]["module_count"] == 1
    assert result["qa"]["obj_face_count"] == 1
    assert result["qa"]["shade_sample_count"] >= 1
    assert "f 1 2 3 4" in result["obj"]["content"]
    assert result["shading"]["direct_shade_fraction"] == 0
    assert any("PVsyst" in x for x in result["qa"]["limitations"])


def test_cloud_pipeline_south_obstacle_blocks_direct_beam():
    # Sun at 180 degrees azimuth is south; a wall at y=-1 blocks rays.
    wall = [
        {"triangle_id": "wall-a", "source": "synthetic measured wall",
         "vertices": [
             {"x_m": -10, "y_m": -1, "z_m": 0},
             {"x_m": 10, "y_m": -1, "z_m": 0},
             {"x_m": 10, "y_m": -1, "z_m": 20}]},
        {"triangle_id": "wall-b", "source": "synthetic measured wall",
         "vertices": [
             {"x_m": -10, "y_m": -1, "z_m": 0},
             {"x_m": 10, "y_m": -1, "z_m": 20},
             {"x_m": -10, "y_m": -1, "z_m": 20}]},
    ]
    result = run_cloud_3d_pipeline(
        layout=_layout(), scene=_scene(wall),
        solar_azimuth_deg=180, solar_elevation_deg=45,
    )
    assert result["shading"]["direct_shade_fraction"] > 0


def test_cloud_pipeline_rejects_empty_layout():
    layout = _layout()
    layout["feature_collection"]["features"] = []
    with pytest.raises(ValueError, match="EMPTY_LAYOUT"):
        run_cloud_3d_pipeline(
            layout=layout, scene=_scene(),
            solar_azimuth_deg=180, solar_elevation_deg=45,
        )
