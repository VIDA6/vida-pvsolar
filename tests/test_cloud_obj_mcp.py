"""Verify the headless OBJ MCP tool and authorization policy."""
from app.auth import MCP_TOOL_POLICIES, SCOPE_ENGINEERING
from app.mcp_server import export_layout_obj


def test_obj_tool_is_engineering_scoped():
    assert MCP_TOOL_POLICIES["export_layout_obj"].required_scope == SCOPE_ENGINEERING


def test_obj_tool_exports_without_desktop():
    geometry = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[
            [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 0]
        ]]}}
    ]}
    output = export_layout_obj(geometry)
    assert output["cloud_native"] is True
    assert output["filename"].endswith(".obj")
    assert "f 1 2 3 4" in output["content"]
