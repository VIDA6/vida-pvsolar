from __future__ import annotations
import math
from typing import Any
import numpy as np
from shapely.geometry import shape, mapping, box
from shapely.affinity import rotate
from shapely.ops import transform
from pyproj import CRS, Transformer


def fit_plane(points: list[dict[str, float]]) -> dict[str, float]:
    if not 3 <= len(points) <= 100000:
        raise ValueError('Plane fit requires 3 to 100000 points')
    xyz = np.array([[p["x"], p["y"], p["z"]] for p in points], dtype=float)
    if not np.isfinite(xyz).all():
        raise ValueError('Plane coordinates must be finite')
    A = np.c_[xyz[:, 0], xyz[:, 1], np.ones(len(xyz))]
    if np.linalg.matrix_rank(A) < 3:
        raise ValueError('Plane points must span two horizontal dimensions')
    coeff, *_ = np.linalg.lstsq(A, xyz[:, 2], rcond=None)
    a, b, c = map(float, coeff)
    pred = A @ coeff
    rmse = float(np.sqrt(np.mean((pred - xyz[:, 2]) ** 2)))
    slope = math.hypot(a, b)
    tilt = math.degrees(math.atan(slope))
    # x=east, y=north. Downslope vector is (-a, -b).
    azimuth = (math.degrees(math.atan2(-a, -b)) + 360.0) % 360.0
    return {
        "a": a, "b": b, "c": c,
        "tilt_deg": tilt,
        "downslope_azimuth_deg": azimuth,
        "rmse_z": rmse,
        "point_count": len(points),
        "convention": "x=east, y=north, azimuth clockwise from true north",
    }


def _utm_epsg(lon: float, lat: float) -> int:
    if not -180 <= lon <= 180 or not -80 <= lat <= 84:
        raise ValueError('Local UTM projection requires valid longitude and latitude between -80 and 84')
    zone = min(60, int((lon + 180) // 6) + 1)
    return (32600 if lat >= 0 else 32700) + zone


def _project_geometry(geom, crs: str):
    if crs == "metric":
        return geom, lambda g: g, {"input_crs": "metric", "working_crs": "metric"}
    centroid = geom.centroid
    lon, lat = centroid.x, centroid.y
    epsg = _utm_epsg(lon, lat)
    fwd = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True).transform
    inv = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True).transform
    return transform(fwd, geom), lambda g: transform(inv, g), {"input_crs": "EPSG:4326", "working_crs": f"EPSG:{epsg}"}


def pack_modules(boundary_geojson: dict[str, Any], exclusions_geojson: list[dict[str, Any]], crs: str,
                 width_m: float, height_m: float, gap_x_m: float, gap_y_m: float,
                 rotation_deg: float, setback_m: float, max_panels: int) -> dict[str, Any]:
    if crs not in {'metric', 'EPSG:4326'}:
        raise ValueError('Unsupported CRS; supply metric local coordinates or EPSG:4326')
    if not all(math.isfinite(v) for v in (width_m, height_m, gap_x_m, gap_y_m, rotation_deg, setback_m)):
        raise ValueError('Layout quantities must be finite')
    if width_m <= 0 or height_m <= 0 or min(gap_x_m, gap_y_m, setback_m) < 0:
        raise ValueError('Dimensions must be positive and gaps/setback nonnegative')
    if isinstance(max_panels, bool) or not isinstance(max_panels, int) or not 1 <= max_panels <= 50000:
        raise ValueError('max_panels must be an integer from 1 to 50000')
    boundary = shape(boundary_geojson)
    if boundary.geom_type not in {'Polygon', 'MultiPolygon'} or boundary.is_empty:
        raise ValueError('Nonempty polygon boundary required')
    if not all(math.isfinite(v) for v in boundary.bounds):
        raise ValueError('Boundary coordinates must be finite')
    if not boundary.is_valid:
        boundary = boundary.buffer(0)
    work_boundary, back, crs_meta = _project_geometry(boundary, crs)

    # Project exclusions through the same CRS by deriving transforms from boundary.
    if crs == "metric":
        ex_work = [shape(x) for x in exclusions_geojson]
    else:
        epsg = int(crs_meta["working_crs"].split(":")[1])
        fwd = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True).transform
        ex_work = [transform(fwd, shape(x)) for x in exclusions_geojson]
    if any(ex.geom_type not in {'Polygon', 'MultiPolygon'} or not ex.is_valid for ex in ex_work):
        raise ValueError('Exclusions must be valid polygons')

    usable = work_boundary.buffer(-setback_m) if setback_m > 0 else work_boundary
    for ex in ex_work:
        usable = usable.difference(ex)
    if usable.is_empty:
        return {"type": "FeatureCollection", "features": [], "summary": {"panel_count": 0, **crs_meta, "usable_area_m2": 0.0}}

    # footprint_rotation_deg is the long-axis orientation, clockwise from north.
    math_angle = 90.0 - rotation_deg
    origin = usable.centroid
    rotated = rotate(usable, -math_angle, origin=origin, use_radians=False)
    minx, miny, maxx, maxy = rotated.bounds
    sx, sy = width_m + gap_x_m, height_m + gap_y_m
    if math.ceil((maxx - minx) / sx) * math.ceil((maxy - miny) / sy) > 2000000:
        raise ValueError('Layout search exceeds 2000000 grid positions; reduce boundary or use coarser spacing')

    panels_rot = []
    y = miny
    count = 0
    # One-micrometre containment tolerance absorbs floating-point noise from
    # CRS transforms and affine rotation at mathematically coincident edges.
    # This is six orders of magnitude below one metre and does not relax any
    # engineering setback/exclusion distance at a meaningful scale.
    eps = 1e-6
    while y + height_m <= maxy + eps and count < max_panels:
        x = minx
        while x + width_m <= maxx + eps and count < max_panels:
            candidate = box(x, y, x + width_m, y + height_m)
            if rotated.buffer(eps).covers(candidate):
                panels_rot.append(candidate)
                count += 1
            x += sx
        y += sy

    panels_metric = [rotate(p, math_angle, origin=origin, use_radians=False) for p in panels_rot]
    features = []
    for idx, p in enumerate(panels_metric, start=1):
        out = back(p)
        features.append({
            "type": "Feature",
            "properties": {"panel_id": idx, "width_m": width_m, "height_m": height_m, "rotation_deg": rotation_deg},
            "geometry": mapping(out),
        })
    return {
        "type": "FeatureCollection",
        "features": features,
        "summary": {
            "panel_count": len(features),
            "usable_area_m2": float(usable.area),
            "module_area_m2": width_m * height_m,
            "packed_module_area_m2": len(features) * width_m * height_m,
            "setback_m": setback_m,
            **crs_meta,
            "accuracy_note": "Output accuracy is limited by input geometry/georeferencing; this is not survey certification.",
        },
    }
