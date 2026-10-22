"""Headless, fail-closed layout -> direct shading -> OBJ pipeline.

All coordinates are caller-supplied local metric ENU. No desktop dependencies.
"""
from __future__ import annotations

from ..platform.layout3d import Layout3DProjectionRequest, project_layout_to_plane
from ..platform.shading3d import ShadingSnapshotRequest, evaluate_direct_shading
from .cloud_3d_export import layout_to_obj


def run_cloud_3d_pipeline(*, layout: dict, scene: dict,
                          solar_azimuth_deg: float, solar_elevation_deg: float) -> dict:
    """Return geometry, direct shading, export, and evidence-aware QA together."""
    request = Layout3DProjectionRequest.model_validate(layout)
    projected = project_layout_to_plane(request)
    features = projected["features"]
    if not features:
        raise ValueError("EMPTY_LAYOUT: no modules to export")
    samples = projected["shade_samples"]
    if not samples:
        raise ValueError("NO_SHADE_SAMPLES")
    shade_request = ShadingSnapshotRequest.model_validate({
        "scene": scene,
        "samples": samples,
        "solar_azimuth_deg": solar_azimuth_deg,
        "solar_elevation_deg": solar_elevation_deg,
    })
    shading = evaluate_direct_shading(shade_request).model_dump(mode="json")
    obj = layout_to_obj({"type": "FeatureCollection", "features": features})
    vertex_count = sum(1 for line in obj.splitlines() if line.startswith("v "))
    face_count = sum(1 for line in obj.splitlines() if line.startswith("f "))
    if face_count != len(features) or vertex_count < 3 * len(features):
        raise ValueError("OBJ_GEOMETRY_COUNT_MISMATCH")
    qa = {
        "status": "PASS_WITH_LIMITATIONS",
        "module_count": len(features),
        "obj_face_count": face_count,
        "obj_vertex_count": vertex_count,
        "shade_sample_count": len(samples),
        "coordinate_system": "LOCAL_METRIC_ENU",
        "checks": {
            "module_faces_match": face_count == len(features),
            "shade_samples_present": len(samples) > 0,
            "direct_shading_computed": True,
        },
        "limitations": [
            "Only direct-beam shading for the supplied sun position is evaluated.",
            "Not an annual energy yield or PVsyst simulation.",
            "Geometry, obstacles, solar position and roof plane must be independently verified.",
            "No structural, wind, electrical, diffuse irradiance or construction certification.",
            "OBJ is a mesh interchange format; SketchUp was not executed.",
        ],
    }
    return {
        "layout": projected,
        "shading": shading,
        "obj": {"format": "obj", "filename": "vida_cloud_layout.obj",
                "content": obj, "cloud_native": True},
        "qa": qa,
    }
