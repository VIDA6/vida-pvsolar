"""Server-side OBJ export tests, no Windows or SketchUp installation."""
import pytest
from app.services.cloud_3d_export import layout_to_obj


def test_obj_export_one_module():
    layout = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"panel_id": "1"},
         "geometry": {"type": "Polygon", "coordinates": [[
             [0, 0, 1], [2, 0, 1], [2, 1, 1], [0, 1, 1], [0, 0, 1]
         ]]}}
    ]}
    result = layout_to_obj(layout)
    assert result.count("\nv ") == 4
    assert "f 1 2 3 4" in result


@pytest.mark.parametrize("ring", [
    [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
    [[0, 0, 0], [1, 0, float("nan")], [0, 1, 0], [0, 0, 0]],
])
def test_reject_invalid_geometry(ring):
    layout = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}}
    ]}
    with pytest.raises(ValueError):
        layout_to_obj(layout)
