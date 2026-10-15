"""Bounded 3D near-shading engine for local metric geometry.

Coordinate convention:
- x = east [m]
- y = north [m]
- z = up [m]
- azimuth = clockwise from true north
- elevation = degrees above the horizontal

This module calculates direct-beam geometric occlusion only. It does not invent
diffuse-sky obstruction, electrical mismatch, IAM, spectral effects or terrain
irradiance. Those effects remain separate model boundaries.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Annotated, Literal

import numpy as np
from pydantic import Field, model_validator
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon, MultiPolygon, shape

from .foundations import Scene
from .models import Identifier, Model
from .ray3d import (
    ray_triangle_distance as _kernel_ray_triangle_distance,
    sun_vector_enu as _kernel_sun_vector_enu,
)


FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class Point3D(Model):
    x_m: FiniteFloat
    y_m: FiniteFloat
    z_m: FiniteFloat


class Triangle3D(Model):
    triangle_id: Identifier
    vertices: tuple[Point3D, Point3D, Point3D]
    source: str

    @model_validator(mode="after")
    def nondegenerate(self):
        a, b, c = (_vector(v) for v in self.vertices)
        area2 = np.linalg.norm(np.cross(b - a, c - a))
        if not math.isfinite(float(area2)) or area2 <= 1e-10:
            raise ValueError("Triangle must have nonzero area")
        return self


class Scene3D(Model):
    scene_id: Identifier
    crs: Literal["LOCAL_METRIC"] = "LOCAL_METRIC"
    triangles: list[Triangle3D] = Field(default_factory=list, max_length=20000)
    horizon_azimuth_deg: list[float] | None = Field(default=None, max_length=1440)
    horizon_elevation_deg: list[float] | None = Field(default=None, max_length=1440)
    source: str

    @model_validator(mode="after")
    def horizon_contract(self):
        if (self.horizon_azimuth_deg is None) != (
            self.horizon_elevation_deg is None
        ):
            raise ValueError("Both horizon arrays are required")
        if self.horizon_azimuth_deg is None:
            return self
        if len(self.horizon_azimuth_deg) != len(self.horizon_elevation_deg):
            raise ValueError("Horizon arrays must align")
        if len(self.horizon_azimuth_deg) < 2:
            raise ValueError("Horizon requires at least two azimuth samples")
        normalized = [float(x) % 360.0 for x in self.horizon_azimuth_deg]
        if len(set(round(x, 9) for x in normalized)) != len(normalized):
            raise ValueError("Horizon azimuth samples must be unique modulo 360")
        if any(not -90 <= float(x) <= 90 for x in self.horizon_elevation_deg):
            raise ValueError("Horizon elevation must be between -90 and 90")
        return self


class ShadeSample(Model):
    sample_id: Identifier
    surface_id: Identifier
    point: Point3D


class ShadingSnapshotRequest(Model):
    scene: Scene3D
    samples: list[ShadeSample] = Field(min_length=1, max_length=5000)
    solar_azimuth_deg: Annotated[float, Field(ge=0, lt=360)]
    solar_elevation_deg: Annotated[float, Field(ge=-90, le=90)]
    ray_epsilon_m: Annotated[float, Field(gt=0, le=0.1)] = 1e-5

    @model_validator(mode="after")
    def workload(self):
        # Deliberate bounded O(samples * triangles) implementation.
        work = len(self.samples) * max(1, len(self.scene.triangles))
        if work > 5_000_000:
            raise ValueError(
                "3D shading workload exceeds 5,000,000 sample-triangle tests"
            )
        return self


class ShadeSampleResult(Model):
    sample_id: Identifier
    surface_id: Identifier
    blocked_direct: bool
    blocker: str | None = None
    blocker_distance_m: float | None = Field(default=None, ge=0)


class ShadingSnapshotResult(Model):
    scene_id: Identifier
    state: Literal["SUN_VISIBLE", "SUN_BELOW_HORIZON", "HORIZON_BLOCKED"]
    sun_vector_enu: tuple[float, float, float]
    horizon_elevation_deg: float | None = None
    direct_shade_fraction: Annotated[float, Field(ge=0, le=1)]
    surface_direct_shade_fraction: dict[str, float]
    samples: list[ShadeSampleResult]
    method: str
    limitations: list[str]


def point_to_enu(point) -> np.ndarray:
    """Return any x_m/y_m/z_m point-like object as a finite ENU vector."""
    vector = np.asarray(
        (float(point.x_m), float(point.y_m), float(point.z_m)),
        dtype=np.float64,
    )
    if vector.shape != (3,) or not np.isfinite(vector).all():
        raise ValueError("3D point coordinates must be finite")
    return vector


def _vector(point: Point3D) -> np.ndarray:
    return point_to_enu(point)


def sun_vector_enu(
    solar_azimuth_deg: float,
    solar_elevation_deg: float,
) -> np.ndarray:
    return _kernel_sun_vector_enu(
        solar_azimuth_deg,
        solar_elevation_deg,
    )


def horizon_elevation_at(
    azimuth_deg: float,
    horizon_azimuth_deg: list[float] | None,
    horizon_elevation_deg: list[float] | None,
) -> float | None:
    if horizon_azimuth_deg is None or horizon_elevation_deg is None:
        return None
    pairs = sorted(
        (float(az) % 360.0, float(el))
        for az, el in zip(horizon_azimuth_deg, horizon_elevation_deg)
    )
    target = float(azimuth_deg) % 360.0
    extended = [(pairs[-1][0] - 360.0, pairs[-1][1]), *pairs]
    extended.append((pairs[0][0] + 360.0, pairs[0][1]))
    for (a0, e0), (a1, e1) in zip(extended, extended[1:]):
        candidate = target
        if candidate < a0:
            candidate += 360.0
        if a0 <= candidate <= a1:
            if abs(a1 - a0) < 1e-12:
                return e0
            f = (candidate - a0) / (a1 - a0)
            return e0 + f * (e1 - e0)
    raise RuntimeError("Horizon interpolation failed")


def _ray_triangle_distance(
    origin: np.ndarray,
    direction: np.ndarray,
    triangle: Triangle3D,
    epsilon: float,
) -> float | None:
    v0, v1, v2 = (_vector(v) for v in triangle.vertices)
    return _kernel_ray_triangle_distance(
        origin,
        direction,
        v0,
        v1,
        v2,
        epsilon,
    )


def evaluate_direct_shading(req: ShadingSnapshotRequest) -> ShadingSnapshotResult:
    direction = sun_vector_enu(
        req.solar_azimuth_deg,
        req.solar_elevation_deg,
    )
    horizon = horizon_elevation_at(
        req.solar_azimuth_deg,
        req.scene.horizon_azimuth_deg,
        req.scene.horizon_elevation_deg,
    )

    if req.solar_elevation_deg <= 0:
        state = "SUN_BELOW_HORIZON"
        global_blocker = "SUN_BELOW_HORIZON"
    elif horizon is not None and req.solar_elevation_deg <= horizon:
        state = "HORIZON_BLOCKED"
        global_blocker = "HORIZON"
    else:
        state = "SUN_VISIBLE"
        global_blocker = None

    results: list[ShadeSampleResult] = []
    by_surface: dict[str, list[bool]] = defaultdict(list)

    for sample in req.samples:
        blocker = global_blocker
        nearest = None
        if blocker is None:
            origin = _vector(sample.point) + direction * req.ray_epsilon_m
            for triangle in req.scene.triangles:
                distance = _ray_triangle_distance(
                    origin,
                    direction,
                    triangle,
                    req.ray_epsilon_m,
                )
                if distance is not None and (
                    nearest is None or distance < nearest
                ):
                    nearest = distance
                    blocker = triangle.triangle_id
        blocked = blocker is not None
        by_surface[sample.surface_id].append(blocked)
        results.append(
            ShadeSampleResult(
                sample_id=sample.sample_id,
                surface_id=sample.surface_id,
                blocked_direct=blocked,
                blocker=blocker,
                blocker_distance_m=nearest,
            )
        )

    surface_fraction = {
        surface_id: sum(values) / len(values)
        for surface_id, values in by_surface.items()
    }
    shade_fraction = sum(x.blocked_direct for x in results) / len(results)
    return ShadingSnapshotResult(
        scene_id=req.scene.scene_id,
        state=state,
        sun_vector_enu=tuple(float(x) for x in direction),
        horizon_elevation_deg=horizon,
        direct_shade_fraction=shade_fraction,
        surface_direct_shade_fraction=surface_fraction,
        samples=results,
        method="vida_ray_triangle_direct_shading_v1",
        limitations=[
            "Direct-beam geometric occlusion only.",
            "Diffuse-sky obstruction, ground-view factors, IAM and electrical mismatch are not included.",
            "Coordinates must be local metric x=east, y=north, z=up.",
            "Obstacle/terrain accuracy cannot exceed the supplied geometry and height evidence.",
        ],
    )


def _ring_side_triangles(
    coords: list[tuple[float, float]],
    *,
    base_z_m: float,
    top_z_m: float,
    prefix: str,
    source: str,
) -> list[Triangle3D]:
    out: list[Triangle3D] = []
    for idx, (p0, p1) in enumerate(zip(coords, coords[1:]), start=1):
        if p0 == p1:
            continue
        a = Point3D(x_m=p0[0], y_m=p0[1], z_m=base_z_m)
        b = Point3D(x_m=p1[0], y_m=p1[1], z_m=base_z_m)
        c = Point3D(x_m=p1[0], y_m=p1[1], z_m=top_z_m)
        d = Point3D(x_m=p0[0], y_m=p0[1], z_m=top_z_m)
        out.extend(
            [
                Triangle3D(
                    triangle_id=f"{prefix}.side.{idx}.a",
                    vertices=(a, b, c),
                    source=source,
                ),
                Triangle3D(
                    triangle_id=f"{prefix}.side.{idx}.b",
                    vertices=(a, c, d),
                    source=source,
                ),
            ]
        )
    return out


def _polygon_extrusion_triangles(
    polygon: Polygon,
    *,
    base_z_m: float,
    top_z_m: float,
    prefix: str,
    source: str,
) -> list[Triangle3D]:
    if polygon.is_empty or not polygon.is_valid:
        raise ValueError("Obstacle footprint must be a valid nonempty polygon")
    out: list[Triangle3D] = []

    top_mesh = constrained_delaunay_triangles(polygon)
    for idx, tri in enumerate(top_mesh.geoms, start=1):
        coords = list(tri.exterior.coords)[:3]
        points = tuple(
            Point3D(x_m=float(x), y_m=float(y), z_m=top_z_m)
            for x, y in coords
        )
        out.append(
            Triangle3D(
                triangle_id=f"{prefix}.top.{idx}",
                vertices=points,
                source=source,
            )
        )

    out.extend(
        _ring_side_triangles(
            [(float(x), float(y)) for x, y in polygon.exterior.coords],
            base_z_m=base_z_m,
            top_z_m=top_z_m,
            prefix=f"{prefix}.exterior",
            source=source,
        )
    )
    for hole_idx, ring in enumerate(polygon.interiors, start=1):
        out.extend(
            _ring_side_triangles(
                [(float(x), float(y)) for x, y in ring.coords],
                base_z_m=base_z_m,
                top_z_m=top_z_m,
                prefix=f"{prefix}.hole.{hole_idx}",
                source=source,
            )
        )
    return out


def scene3d_from_foundation(
    scene: Scene,
    *,
    scene_z_offset_m: float = 0.0,
) -> Scene3D:
    if not math.isfinite(scene_z_offset_m):
        raise ValueError("scene_z_offset_m must be finite")
    triangles: list[Triangle3D] = []

    for obstacle in scene.obstacles:
        if obstacle.crs.upper() not in {"METRIC", "LOCAL_METRIC"}:
            raise ValueError(
                f"Obstacle {obstacle.obstacle_id} must be transformed to LOCAL_METRIC first"
            )
        geom = shape(obstacle.footprint_geojson)
        polygons: list[Polygon]
        if isinstance(geom, Polygon):
            polygons = [geom]
        elif isinstance(geom, MultiPolygon):
            polygons = list(geom.geoms)
        else:
            raise ValueError("Obstacle footprint must be Polygon or MultiPolygon")

        base_z = scene_z_offset_m + float(obstacle.base_elevation_m)
        top_z = base_z + float(obstacle.height_m)
        for part_idx, polygon in enumerate(polygons, start=1):
            triangles.extend(
                _polygon_extrusion_triangles(
                    polygon,
                    base_z_m=base_z,
                    top_z_m=top_z,
                    prefix=f"{obstacle.obstacle_id}.part.{part_idx}",
                    source=obstacle.source,
                )
            )

    return Scene3D(
        scene_id=scene.scene_id,
        triangles=triangles,
        horizon_azimuth_deg=scene.horizon_azimuth_deg,
        horizon_elevation_deg=scene.horizon_elevation_deg,
        source="Vida Scene obstacle extrusion; local metric only",
    )


class FoundationSceneShadingRequest(Model):
    scene: Scene
    samples: list[ShadeSample] = Field(min_length=1, max_length=5000)
    solar_azimuth_deg: Annotated[float, Field(ge=0, lt=360)]
    solar_elevation_deg: Annotated[float, Field(ge=-90, le=90)]
    scene_z_offset_m: FiniteFloat = 0.0
    ray_epsilon_m: Annotated[float, Field(gt=0, le=0.1)] = 1e-5


def evaluate_foundation_scene_shading(
    req: FoundationSceneShadingRequest,
) -> ShadingSnapshotResult:
    scene3d = scene3d_from_foundation(
        req.scene,
        scene_z_offset_m=req.scene_z_offset_m,
    )
    return evaluate_direct_shading(
        ShadingSnapshotRequest(
            scene=scene3d,
            samples=req.samples,
            solar_azimuth_deg=req.solar_azimuth_deg,
            solar_elevation_deg=req.solar_elevation_deg,
            ray_epsilon_m=req.ray_epsilon_m,
        )
    )
