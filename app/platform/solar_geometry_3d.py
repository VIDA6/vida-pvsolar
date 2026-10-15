"""Typed contracts for local-metric 3D solar geometry and near-shading."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Fraction, Identifier, Model, Positive


MeshCategory = Literal["ROOF", "TERRAIN", "OBSTACLE", "ARRAY_ROW"]


class Point3D(Model):
    x_m: float
    y_m: float
    z_m: float


def _vec(a: Point3D, b: Point3D) -> tuple[float, float, float]:
    return (b.x_m - a.x_m, b.y_m - a.y_m, b.z_m - a.z_m)


def _cross(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v: tuple[float, float, float]) -> float:
    return math.sqrt(sum(x * x for x in v))


class Triangle3D(Model):
    triangle_id: Identifier
    a: Point3D
    b: Point3D
    c: Point3D

    @model_validator(mode="after")
    def nondegenerate(self):
        if _norm(_cross(_vec(self.a, self.b), _vec(self.a, self.c))) <= 1e-10:
            raise ValueError("Triangle must have nonzero area")
        return self


class Mesh3D(Model):
    mesh_id: Identifier
    category: MeshCategory
    source: str = Field(min_length=1, max_length=1024)
    triangles: list[Triangle3D] = Field(min_length=1, max_length=20000)


class ModuleSurface3D(Model):
    module_id: Identifier
    corners: tuple[Point3D, Point3D, Point3D, Point3D]
    source: str = Field(min_length=1, max_length=1024)

    @model_validator(mode="after")
    def planar_front_face(self):
        p0, p1, p2, p3 = self.corners
        normal = _cross(_vec(p0, p1), _vec(p0, p3))
        if _norm(normal) <= 1e-10:
            raise ValueError("Module surface must have nonzero area")
        diagonal = _vec(p0, p2)
        plane_error = abs(sum(a * b for a, b in zip(normal, diagonal)))
        scale = max(1.0, _norm(normal) * max(1.0, _norm(diagonal)))
        if plane_error > 1e-7 * scale:
            raise ValueError("Module corners must be coplanar")
        return self


class HorizonProfile(Model):
    azimuth_deg: list[float] = Field(min_length=2, max_length=1441)
    elevation_deg: list[float] = Field(min_length=2, max_length=1441)
    source: str = Field(min_length=1, max_length=1024)

    @model_validator(mode="after")
    def aligned_sorted(self):
        if len(self.azimuth_deg) != len(self.elevation_deg):
            raise ValueError("Horizon arrays must have equal length")
        if any(not 0 <= value < 360 for value in self.azimuth_deg):
            raise ValueError("Horizon azimuth must be in [0, 360)")
        if any(not -90 <= value <= 90 for value in self.elevation_deg):
            raise ValueError("Horizon elevation must be in [-90, 90]")
        if any(b <= a for a, b in zip(self.azimuth_deg, self.azimuth_deg[1:])):
            raise ValueError("Horizon azimuth values must be strictly increasing")
        return self


class SunPosition3D(Model):
    solar_azimuth_deg: float = Field(ge=0, lt=360)
    solar_elevation_deg: float = Field(ge=-90, le=90)
    timestamp: datetime | None = None
    weight: Positive = 1.0

    @model_validator(mode="after")
    def aware_timestamp(self):
        if self.timestamp is not None and (
            self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None
        ):
            raise ValueError("Sun-position timestamp must be timezone-aware")
        return self


class Shading3DRequest(Model):
    receivers: list[ModuleSurface3D] = Field(min_length=1, max_length=2000)
    occluders: list[Mesh3D] = Field(default_factory=list, max_length=200)
    sun_positions: list[SunPosition3D] = Field(min_length=1, max_length=10000)
    horizon: HorizonProfile | None = None
    sample_grid_u: int = Field(default=5, ge=1, le=30, strict=True)
    sample_grid_v: int = Field(default=5, ge=1, le=30, strict=True)
    ray_epsilon_m: float = Field(default=1e-6, gt=0, le=0.01)

    @model_validator(mode="after")
    def bounded_work(self):
        triangles = sum(len(mesh.triangles) for mesh in self.occluders)
        samples = (
            len(self.receivers)
            * len(self.sun_positions)
            * self.sample_grid_u
            * self.sample_grid_v
        )
        # Ray-triangle checks are O(samples * triangles). Keep the synchronous
        # endpoint bounded; larger scenes belong in a future job executor.
        if triangles and samples * triangles > 25_000_000:
            raise ValueError(
                "3D shading request exceeds 25,000,000 ray-triangle checks"
            )
        return self


class ShadingLayoutSelectionRequest(Shading3DRequest):
    minimum_weighted_unshaded_fraction: Fraction = 0.8


class ObstacleExtrusionRequest(Model):
    obstacle_id: Identifier
    footprint_geojson: dict
    height_m: Positive
    base_elevation_m: float = 0.0
    source: str = Field(min_length=1, max_length=1024)
