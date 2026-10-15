"""Deterministic local-metric 3D direct-beam near-shading engine."""
from __future__ import annotations

import math
from collections import Counter
from typing import Iterable

import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon, shape

from ..platform.ray3d import (
    ray_triangle_distance as _kernel_ray_triangle_distance,
    sun_vector_enu as _kernel_sun_vector_enu,
    unit as _kernel_unit,
)
from ..platform.shading3d import point_to_enu
from ..platform.solar_geometry_3d import (
    HorizonProfile,
    Mesh3D,
    ModuleSurface3D,
    ObstacleExtrusionRequest,
    Point3D,
    Shading3DRequest,
    ShadingLayoutSelectionRequest,
    SunPosition3D,
    Triangle3D,
)


METHOD = "vida_moller_trumbore_direct_beam_v1"
COORDINATE_CONVENTION = "LOCAL_METRIC_ENU_X_EAST_Y_NORTH_Z_UP"


def _unit(vector: np.ndarray) -> np.ndarray:
    return _kernel_unit(vector)


def sun_vector_to_sun(
    solar_azimuth_deg: float,
    solar_elevation_deg: float,
) -> np.ndarray:
    """Return ENU unit vector from receiver toward the sun."""
    return _kernel_sun_vector_enu(
        solar_azimuth_deg,
        solar_elevation_deg,
    )


def _front_normal(receiver: ModuleSurface3D) -> np.ndarray:
    p0, p1, _, p3 = (point_to_enu(p) for p in receiver.corners)
    return _unit(np.cross(p1 - p0, p3 - p0))


def _sample_points(receiver: ModuleSurface3D, nu: int, nv: int) -> list[np.ndarray]:
    p0, p1, p2, p3 = (point_to_enu(p) for p in receiver.corners)
    points: list[np.ndarray] = []
    for iv in range(nv):
        v = (iv + 0.5) / nv
        for iu in range(nu):
            u = (iu + 0.5) / nu
            point = (
                (1 - u) * (1 - v) * p0
                + u * (1 - v) * p1
                + u * v * p2
                + (1 - u) * v * p3
            )
            points.append(point)
    return points


def _ray_triangle_distance(
    origin: np.ndarray,
    direction: np.ndarray,
    triangle: Triangle3D,
    epsilon: float,
) -> float | None:
    """Möller–Trumbore ray/triangle intersection distance."""
    v0, v1, v2 = (
        point_to_enu(p)
        for p in (triangle.a, triangle.b, triangle.c)
    )
    return _kernel_ray_triangle_distance(
        origin,
        direction,
        v0,
        v1,
        v2,
        epsilon,
    )


def _horizon_elevation(profile: HorizonProfile, azimuth_deg: float) -> float:
    az = profile.azimuth_deg
    el = profile.elevation_deg
    extended_az = [az[-1] - 360.0, *az, az[0] + 360.0]
    extended_el = [el[-1], *el, el[0]]
    target = azimuth_deg
    for left, right, e0, e1 in zip(
        extended_az,
        extended_az[1:],
        extended_el,
        extended_el[1:],
    ):
        if left <= target <= right:
            if math.isclose(right, left):
                return float(e0)
            ratio = (target - left) / (right - left)
            return float(e0 + ratio * (e1 - e0))
    # target is always in [0, 360), so circular extension should cover it.
    raise RuntimeError("HORIZON_INTERPOLATION_FAILED")


def _flatten_triangles(
    meshes: Iterable[Mesh3D],
) -> list[tuple[str, str, Triangle3D]]:
    return [
        (mesh.mesh_id, mesh.category, triangle)
        for mesh in meshes
        for triangle in mesh.triangles
    ]


def evaluate_shading(request: Shading3DRequest) -> dict:
    triangles = _flatten_triangles(request.occluders)
    receiver_points = {
        receiver.module_id: _sample_points(
            receiver,
            request.sample_grid_u,
            request.sample_grid_v,
        )
        for receiver in request.receivers
    }
    receiver_normals = {
        receiver.module_id: _front_normal(receiver)
        for receiver in request.receivers
    }

    rows: list[dict] = []
    aggregate: dict[str, dict[str, float]] = {
        receiver.module_id: {
            "shade_weight": 0.0,
            "eligible_weight": 0.0,
        }
        for receiver in request.receivers
    }

    for sun_index, sun in enumerate(request.sun_positions):
        sun_up = sun.solar_elevation_deg > 0
        direction = (
            sun_vector_to_sun(sun.solar_azimuth_deg, sun.solar_elevation_deg)
            if sun_up
            else None
        )
        horizon_elevation = (
            _horizon_elevation(request.horizon, sun.solar_azimuth_deg)
            if request.horizon is not None
            else None
        )
        horizon_blocked = bool(
            sun_up
            and horizon_elevation is not None
            and sun.solar_elevation_deg <= horizon_elevation
        )

        for receiver in request.receivers:
            normal = receiver_normals[receiver.module_id]
            front_incident = bool(
                sun_up
                and direction is not None
                and float(np.dot(normal, direction)) > 1e-10
            )

            blocked = 0
            hit_meshes: Counter[str] = Counter()
            hit_categories: Counter[str] = Counter()
            distances: list[float] = []

            if front_incident and not horizon_blocked and direction is not None:
                for point in receiver_points[receiver.module_id]:
                    origin = point + direction * request.ray_epsilon_m
                    nearest: tuple[float, str, str] | None = None
                    for mesh_id, category, triangle in triangles:
                        distance = _ray_triangle_distance(
                            origin,
                            direction,
                            triangle,
                            request.ray_epsilon_m,
                        )
                        if distance is None:
                            continue
                        if nearest is None or distance < nearest[0]:
                            nearest = (distance, mesh_id, category)
                    if nearest is not None:
                        blocked += 1
                        distances.append(nearest[0])
                        hit_meshes[nearest[1]] += 1
                        hit_categories[nearest[2]] += 1

            sample_count = request.sample_grid_u * request.sample_grid_v
            geometric_fraction = blocked / sample_count
            effective_fraction = (
                1.0
                if front_incident and horizon_blocked
                else geometric_fraction
            )
            direct_multiplier = (
                max(0.0, 1.0 - effective_fraction)
                if front_incident
                else 0.0
            )

            if front_incident:
                state = (
                    "HORIZON_BLOCKED"
                    if horizon_blocked
                    else ("SHADED" if blocked else "CLEAR")
                )
                aggregate[receiver.module_id]["eligible_weight"] += float(sun.weight)
                aggregate[receiver.module_id]["shade_weight"] += (
                    float(sun.weight) * effective_fraction
                )
            elif not sun_up:
                state = "SUN_BELOW_HORIZON"
            else:
                state = "FRONT_NOT_ILLUMINATED"

            rows.append(
                {
                    "sun_index": sun_index,
                    "timestamp": (
                        sun.timestamp.isoformat()
                        if sun.timestamp is not None
                        else None
                    ),
                    "module_id": receiver.module_id,
                    "state": state,
                    "solar_azimuth_deg": sun.solar_azimuth_deg,
                    "solar_elevation_deg": sun.solar_elevation_deg,
                    "front_incident": front_incident,
                    "horizon_elevation_deg": horizon_elevation,
                    "horizon_blocked": horizon_blocked,
                    "sample_count": sample_count,
                    "blocked_sample_count": blocked,
                    "geometric_shaded_fraction": geometric_fraction,
                    "effective_direct_shaded_fraction": (
                        effective_fraction if front_incident else None
                    ),
                    "front_direct_beam_multiplier": direct_multiplier,
                    "nearest_hit_distance_m": (
                        min(distances) if distances else None
                    ),
                    "occluding_mesh_hits": dict(sorted(hit_meshes.items())),
                    "occluder_category_hits": dict(
                        sorted(hit_categories.items())
                    ),
                }
            )

    summary: dict[str, dict] = {}
    for receiver in request.receivers:
        item = aggregate[receiver.module_id]
        if item["eligible_weight"] > 0:
            mean_shade = item["shade_weight"] / item["eligible_weight"]
            mean_unshaded = 1.0 - mean_shade
        else:
            mean_shade = None
            mean_unshaded = None
        summary[receiver.module_id] = {
            "weighted_mean_direct_shaded_fraction": mean_shade,
            "weighted_mean_unshaded_direct_fraction": mean_unshaded,
            "front_incident_weight": item["eligible_weight"],
        }

    return {
        "method": METHOD,
        "coordinate_convention": COORDINATE_CONVENTION,
        "assumptions": [
            "Only direct-beam occlusion is ray-traced; diffuse-sky obstruction is not inferred.",
            "Receiver corner ordering defines the front-face normal by (p1-p0) x (p3-p0).",
            "All coordinates are explicit local metric ENU coordinates in metres.",
            "Occluder meshes are caller-supplied/evidenced; no height or terrain geometry is fabricated.",
        ],
        "rows": rows,
        "module_summary": summary,
    }


def select_layout(request: ShadingLayoutSelectionRequest) -> dict:
    result = evaluate_shading(
        Shading3DRequest(
            receivers=request.receivers,
            occluders=request.occluders,
            sun_positions=request.sun_positions,
            horizon=request.horizon,
            sample_grid_u=request.sample_grid_u,
            sample_grid_v=request.sample_grid_v,
            ray_epsilon_m=request.ray_epsilon_m,
        )
    )
    accepted: list[str] = []
    rejected: list[dict] = []
    threshold = request.minimum_weighted_unshaded_fraction
    for module_id, summary in result["module_summary"].items():
        value = summary["weighted_mean_unshaded_direct_fraction"]
        if value is not None and value >= threshold:
            accepted.append(module_id)
        else:
            rejected.append(
                {
                    "module_id": module_id,
                    "weighted_mean_unshaded_direct_fraction": value,
                    "minimum_required": threshold,
                    "reason": (
                        "NO_FRONT_INCIDENT_SAMPLES"
                        if value is None
                        else "SHADING_THRESHOLD_NOT_MET"
                    ),
                }
            )
    return {
        **result,
        "selection": {
            "minimum_weighted_unshaded_fraction": threshold,
            "accepted_module_ids": accepted,
            "rejected": rejected,
        },
    }


def extrude_obstacle(request: ObstacleExtrusionRequest) -> Mesh3D:
    geometry = shape(request.footprint_geojson)
    if not isinstance(geometry, Polygon) or geometry.is_empty:
        raise ValueError("Obstacle footprint must be one nonempty Polygon")
    if not geometry.is_valid:
        raise ValueError("Obstacle footprint must be valid")
    if geometry.interiors:
        raise ValueError("Obstacle extrusion v1 does not accept polygon holes")
    coords = list(geometry.exterior.coords)
    if len(coords) < 4:
        raise ValueError("Obstacle footprint requires at least three vertices")

    z0 = request.base_elevation_m
    z1 = z0 + request.height_m
    triangles: list[Triangle3D] = []
    sequence = 0

    # Constrained Delaunay triangulation preserves the polygon boundary,
    # including concave footprints, instead of triangulating the convex hull.
    top_mesh = constrained_delaunay_triangles(geometry)
    for tri in top_mesh.geoms:
        pts = list(tri.exterior.coords)[:3]
        sequence += 1
        triangles.append(
            Triangle3D(
                triangle_id=f"{request.obstacle_id}.top.{sequence}",
                a=Point3D(x_m=pts[0][0], y_m=pts[0][1], z_m=z1),
                b=Point3D(x_m=pts[1][0], y_m=pts[1][1], z_m=z1),
                c=Point3D(x_m=pts[2][0], y_m=pts[2][1], z_m=z1),
            )
        )

    # Vertical sides, two triangles per footprint edge.
    for edge_index, (left, right) in enumerate(zip(coords, coords[1:]), start=1):
        l0 = Point3D(x_m=left[0], y_m=left[1], z_m=z0)
        r0 = Point3D(x_m=right[0], y_m=right[1], z_m=z0)
        l1 = Point3D(x_m=left[0], y_m=left[1], z_m=z1)
        r1 = Point3D(x_m=right[0], y_m=right[1], z_m=z1)
        triangles.extend(
            [
                Triangle3D(
                    triangle_id=f"{request.obstacle_id}.side.{edge_index}.a",
                    a=l0,
                    b=r0,
                    c=r1,
                ),
                Triangle3D(
                    triangle_id=f"{request.obstacle_id}.side.{edge_index}.b",
                    a=l0,
                    b=r1,
                    c=l1,
                ),
            ]
        )

    return Mesh3D(
        mesh_id=request.obstacle_id,
        category="OBSTACLE",
        source=request.source,
        triangles=triangles,
    )
