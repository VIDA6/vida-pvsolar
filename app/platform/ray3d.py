"""Shared numerical kernel for local-metric solar ray geometry."""
from __future__ import annotations

import math

import numpy as np


def unit(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    if not math.isfinite(norm) or norm <= 0:
        raise ValueError("Vector must have finite nonzero length")
    return np.asarray(vector, dtype=float) / norm


def sun_vector_enu(
    solar_azimuth_deg: float,
    solar_elevation_deg: float,
) -> np.ndarray:
    az = math.radians(float(solar_azimuth_deg))
    el = math.radians(float(solar_elevation_deg))
    horizontal = math.cos(el)
    return unit(
        np.array(
            [
                math.sin(az) * horizontal,
                math.cos(az) * horizontal,
                math.sin(el),
            ],
            dtype=float,
        )
    )


def ray_triangle_distance(
    origin: np.ndarray,
    direction: np.ndarray,
    v0: np.ndarray,
    v1: np.ndarray,
    v2: np.ndarray,
    epsilon: float,
) -> float | None:
    """Möller-Trumbore ray/triangle intersection distance."""
    edge1 = v1 - v0
    edge2 = v2 - v0
    h = np.cross(direction, edge2)
    determinant = float(np.dot(edge1, h))
    if abs(determinant) <= epsilon:
        return None
    inv = 1.0 / determinant
    s = origin - v0
    u = inv * float(np.dot(s, h))
    if u < -epsilon or u > 1.0 + epsilon:
        return None
    q = np.cross(s, edge1)
    v = inv * float(np.dot(direction, q))
    if v < -epsilon or u + v > 1.0 + epsilon:
        return None
    distance = inv * float(np.dot(edge2, q))
    if distance <= epsilon or not math.isfinite(distance):
        return None
    return distance
