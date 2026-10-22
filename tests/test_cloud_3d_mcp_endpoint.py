"""MCP cloud 3D orchestration wiring regression tests."""
from app.auth import MCP_TOOL_POLICIES, SCOPE_ENGINEERING
from app.platform.capabilities import ADDED_TOOLS
from app.mcp_server import run_cloud_3d_pipeline


def test_cloud_pipeline_mcp_discovery_and_scope():
    assert "run_cloud_3d_pipeline" in ADDED_TOOLS
    assert MCP_TOOL_POLICIES["run_cloud_3d_pipeline"].required_scope == SCOPE_ENGINEERING


def test_cloud_pipeline_mcp_smoke():
    data = {
        "layout": {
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
        },
        "scene": {
            "scene_id": "smoke",
            "crs": "LOCAL_METRIC",
            "source": "synthetic regression geometry",
            "triangles": [],
        },
        "solar_azimuth_deg": 180,
        "solar_elevation_deg": 45,
    }
    result = run_cloud_3d_pipeline(data)
    assert result["qa"]["module_count"] == 1
    assert result["qa"]["obj_face_count"] == 1
    assert result["shading"]["direct_shade_fraction"] == 0
