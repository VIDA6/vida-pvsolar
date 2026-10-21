"""Cloud-side Wavefront OBJ export for VIDA's existing XYZ layout output.

Does not depend on SketchUp, Windows, or a local tunnel.
"""
from __future__ import annotations

import math


def layout_to_obj(feature_collection: dict) -> str:
    if feature_collection.get("type") != "FeatureCollection":
        raise ValueError("Expected GeoJSON FeatureCollection")
    features = feature_collection.get("features")
    if not isinstance(features, list) or len(features) > 50000:
        raise ValueError("Invalid feature list or too many modules")
    lines = ["# VIDA cloud 3D module geometry", "o vida_pv_layout"]
    offset = 0
    for feature in features:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError("Expected GeoJSON Feature")
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Polygon":
            raise ValueError("Only Polygon module footprints are supported")
        rings = geometry.get("coordinates")
        if not isinstance(rings, list) or len(rings) != 1:
            raise ValueError("Exactly one exterior polygon ring is required")
        ring = rings[0]
        if not isinstance(ring, list) or len(ring) < 4 or len(ring) > 1000:
            raise ValueError("Invalid module polygon ring")
        if ring[0] != ring[-1]:
            raise ValueError("Polygon ring must be closed")
        vertices = ring[:-1]
        if len(vertices) < 3:
            raise ValueError("At least three unique vertices required")
        for vertex in vertices:
            if not isinstance(vertex, (list, tuple)) or len(vertex) != 3:
                raise ValueError("Expected XYZ coordinates")
            if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in vertex):
                raise ValueError("Coordinates must be finite numbers")
            lines.append("v " + " ".join(format(float(v), ".9g") for v in vertex))
        lines.append("f " + " ".join(str(offset + i) for i in range(1, len(vertices) + 1)))
        offset += len(vertices)
    return "\n".join(lines) + "\n"
