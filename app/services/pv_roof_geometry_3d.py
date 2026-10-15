"""Three-dimensional PV roof geometry.

Geometric calculations only. No installation compliance approval.
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

Vector3 = Tuple[float, float, float]


def _validate_vector(name: str, vector: Vector3) -> None:
    if len(vector) != 3 or not all(
        isinstance(v, (int, float)) and math.isfinite(v)
        for v in vector
    ):
        raise ValueError(f"INVALID_{name.upper()}")


def _dot(a: Vector3, b: Vector3) -> float:
    return sum(x * y for x, y in zip(a, b))


def intersect_shadow_ray_with_roof(
    point: Vector3,
    ray_direction: Vector3,
    roof_origin: Vector3,
    roof_normal: Vector3,
) -> Optional[Vector3]:
    """Intersect a forward ray with an infinite roof plane.

    Returns None when the ray is parallel to the plane or when
    the intersection lies behind the ray origin.

    Coordinates must use a consistent Cartesian system in metres.
    This does not check finite roof boundaries or obstacles.
    """

    for name, vector in (
        ("point", point),
        ("ray_direction", ray_direction),
        ("roof_origin", roof_origin),
        ("roof_normal", roof_normal),
    ):
        _validate_vector(name, vector)

    if _dot(roof_normal, roof_normal) <= 1e-24:
        raise ValueError("INVALID_ROOF_NORMAL")

    if _dot(ray_direction, ray_direction) <= 1e-24:
        raise ValueError("INVALID_RAY_DIRECTION")

    denominator = _dot(roof_normal, ray_direction)

    scale = math.sqrt(
        _dot(roof_normal, roof_normal)
        * _dot(ray_direction, ray_direction)
    )

    if abs(denominator) <= 1e-12 * scale:
        return None

    displacement = tuple(
        roof_origin[i] - point[i] for i in range(3)
    )

    t = _dot(roof_normal, displacement) / denominator

    if t < 0:
        return None

    result = tuple(
        point[i] + t * ray_direction[i] for i in range(3)
    )

    if not all(math.isfinite(v) for v in result):
        raise ValueError("NON_FINITE_INTERSECTION")

    return result


def project_module_shadow_on_roof(
    module_corners: tuple[Vector3, Vector3, Vector3, Vector3],
    ray_direction: Vector3,
    roof_origin: Vector3,
    roof_normal: Vector3,
) -> tuple[Vector3, Vector3, Vector3, Vector3] | None:
    """Project four ordered module corners onto an infinite roof plane.

    Returns None if any corner has no forward ray-plane intersection.
    The resulting polygon is geometric only, not an installation approval.
    """
    if len(module_corners) != 4:
        raise ValueError("INVALID_MODULE_CORNERS")

    projected = []

    for corner in module_corners:
        intersection = intersect_shadow_ray_with_roof(
            point=corner,
            ray_direction=ray_direction,
            roof_origin=roof_origin,
            roof_normal=roof_normal,
        )

        if intersection is None:
            return None

        projected.append(intersection)

    return tuple(projected)


def point_inside_polygon_2d(
    point: tuple[float, float],
    polygon: tuple[tuple[float, float], ...],
) -> bool:
    """Check whether a point is inside or on a simple 2D polygon.

    Geometry only. Coordinates must use a consistent metric system.
    """
    if len(polygon) < 3:
        raise ValueError("INVALID_ROOF_POLYGON")

    x, y = point
    inside = False
    tolerance = 1e-9

    for i in range(len(polygon)):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % len(polygon)]

        cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)

        if abs(cross) <= tolerance:
            if (
                min(x1, x2) - tolerance <= x <= max(x1, x2) + tolerance
                and min(y1, y2) - tolerance <= y <= max(y1, y2) + tolerance
            ):
                return True

        if (y1 > y) != (y2 > y):
            intersection_x = x1 + (y - y1) * (x2 - x1) / (y2 - y1)

            if x < intersection_x:
                inside = not inside

    return inside


def module_fully_inside_roof(
    module: tuple[tuple[float, float], ...],
    roof: tuple[tuple[float, float], ...],
) -> bool:
    """Check containment of a convex module polygon in a simple roof polygon.

    Geometry only. Does not enforce installation clearances.
    """
    _validate_simple_roof_polygon(roof)

    try:
        _validate_simple_roof_polygon(module)
        _validate_convex_module_polygon(module)
        _validate_rectangular_module_polygon(module)
    except ValueError as exc:
        raise ValueError("INVALID_MODULE_POLYGON") from exc

    if len(module) < 3 or len(roof) < 3:
        raise ValueError("INVALID_POLYGON")

    for polygon in (module, roof):
        for point in polygon:
            if len(point) != 2 or not all(math.isfinite(v) for v in point):
                raise ValueError("INVALID_POLYGON")

    if not all(point_inside_polygon_2d(p, roof) for p in module):
        return False

    def orientation(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (
            b[1] - a[1]
        ) * (c[0] - a[0])

    def proper_crossing(a, b, c, d):
        o1 = orientation(a, b, c)
        o2 = orientation(a, b, d)
        o3 = orientation(c, d, a)
        o4 = orientation(c, d, b)
        return (o1 * o2 < 0) and (o3 * o4 < 0)

    for i in range(len(module)):
        a = module[i]
        b = module[(i + 1) % len(module)]

        for j in range(len(roof)):
            c = roof[j]
            d = roof[(j + 1) % len(roof)]

            if proper_crossing(a, b, c, d):
                return False

        midpoint = (
            (a[0] + b[0]) / 2,
            (a[1] + b[1]) / 2,
        )
        if not point_inside_polygon_2d(midpoint, roof):
            return False

    return True


def _validate_simple_roof_polygon(roof):
    """Reject degenerate or self-intersecting polygons using Decimal predicates."""
    from decimal import Decimal, InvalidOperation, localcontext

    if len(roof) < 3:
        raise ValueError("INVALID_ROOF_POLYGON")

    try:
        points = []
        for point in roof:
            if len(point) != 2:
                raise ValueError("INVALID_ROOF_POLYGON")

            converted = []
            for value in point:
                if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
                    raise ValueError("INVALID_ROOF_POLYGON")
                if isinstance(value, float) and not math.isfinite(value):
                    raise ValueError("INVALID_ROOF_POLYGON")

                number = Decimal(str(value))
                if not number.is_finite():
                    raise ValueError("INVALID_ROOF_POLYGON")
                converted.append(number)

            points.append(tuple(converted))

        with localcontext() as ctx:
            ctx.prec = 100

            def cross(a, b, c):
                return (
                    (b[0] - a[0]) * (c[1] - a[1])
                    - (b[1] - a[1]) * (c[0] - a[0])
                )

            n = len(points)
            origin = points[0]
            area2 = sum(
                (points[i][0] - origin[0]) * (points[i + 1][1] - origin[1])
                - (points[i + 1][0] - origin[0]) * (points[i][1] - origin[1])
                for i in range(1, n - 1)
            )

            if area2 == 0:
                raise ValueError("INVALID_ROOF_POLYGON")

            def on_segment(a, b, p):
                return (
                    cross(a, b, p) == 0
                    and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
                    and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
                )

            def intersects(a, b, c, d):
                o1, o2 = cross(a, b, c), cross(a, b, d)
                o3, o4 = cross(c, d, a), cross(c, d, b)

                if o1 * o2 < 0 and o3 * o4 < 0:
                    return True

                return (
                    (o1 == 0 and on_segment(a, b, c))
                    or (o2 == 0 and on_segment(a, b, d))
                    or (o3 == 0 and on_segment(c, d, a))
                    or (o4 == 0 and on_segment(c, d, b))
                )

            for i in range(n):
                a, b = points[i], points[(i + 1) % n]
                if a == b:
                    raise ValueError("INVALID_ROOF_POLYGON")

                for j in range(i + 1, n):
                    if j == i + 1 or (i == 0 and j == n - 1):
                        continue
                    c, d = points[j], points[(j + 1) % n]
                    if intersects(a, b, c, d):
                        raise ValueError("INVALID_ROOF_POLYGON")

    except (InvalidOperation, OverflowError) as exc:
        raise ValueError("INVALID_ROOF_POLYGON") from exc


def _validate_convex_module_polygon(module):
    """Reject non-convex or degenerate module polygons."""
    if len(module) < 3:
        raise ValueError("INVALID_MODULE_POLYGON")

    sign = 0

    for i in range(len(module)):
        a = module[i]
        b = module[(i + 1) % len(module)]
        c = module[(i + 2) % len(module)]

        cross = (
            (b[0] - a[0]) * (c[1] - b[1])
            - (b[1] - a[1]) * (c[0] - b[0])
        )

        if not math.isfinite(cross) or abs(cross) <= 1e-12:
            raise ValueError("INVALID_MODULE_POLYGON")

        current_sign = 1 if cross > 0 else -1

        if sign != 0 and current_sign != sign:
            raise ValueError("INVALID_MODULE_POLYGON")

        sign = current_sign



def _validate_rectangular_module_polygon(module):
    """Validate a four-corner rectangular module footprint."""
    if len(module) != 4:
        raise ValueError("INVALID_MODULE_POLYGON")

    edges = [
        (
            module[(i + 1) % 4][0] - module[i][0],
            module[(i + 1) % 4][1] - module[i][1],
        )
        for i in range(4)
    ]

    lengths = [math.hypot(*edge) for edge in edges]

    if not all(math.isfinite(length) and length > 0 for length in lengths):
        raise ValueError("INVALID_MODULE_POLYGON")

    scale = max(lengths)
    tolerance = 1e-9

    for i in range(4):
        a = edges[i]
        b = edges[(i + 1) % 4]

        dot = a[0] * b[0] + a[1] * b[1]

        if abs(dot) > tolerance * lengths[i] * lengths[(i + 1) % 4]:
            raise ValueError("INVALID_MODULE_POLYGON")

    if not math.isclose(lengths[0], lengths[2], rel_tol=tolerance):
        raise ValueError("INVALID_MODULE_POLYGON")

    if not math.isclose(lengths[1], lengths[3], rel_tol=tolerance):
        raise ValueError("INVALID_MODULE_POLYGON")

    diagonal_1 = math.dist(module[0], module[2])
    diagonal_2 = math.dist(module[1], module[3])

    if not math.isclose(
        diagonal_1, diagonal_2, rel_tol=tolerance
    ):
        raise ValueError("INVALID_MODULE_POLYGON")



def polygons_overlap_2d(polygon_a, polygon_b):
    """Return True when two 2D polygons intersect or touch."""

    import math

    def validate_polygon(polygon):
        if not isinstance(polygon, (tuple, list)) or len(polygon) < 3:
            raise ValueError("INVALID_POLYGON")

        for point in polygon:
            if (
                not isinstance(point, (tuple, list))
                or len(point) != 2
                or any(
                    not isinstance(v, (int, float))
                    or isinstance(v, bool)
                    or not math.isfinite(v)
                    for v in point
                )
            ):
                raise ValueError("INVALID_POLYGON")

    validate_polygon(polygon_a)
    validate_polygon(polygon_b)

    try:
        _validate_simple_roof_polygon(polygon_a)
        _validate_simple_roof_polygon(polygon_b)
    except ValueError as exc:
        raise ValueError("INVALID_POLYGON") from exc

    from decimal import Decimal, localcontext

    def orientation(a, b, c):
        # Use decimal arithmetic for the orientation determinant.
        # Convert through str to avoid importing binary float artifacts.
        with localcontext() as ctx:
            ctx.prec = 1000

            ax, ay = Decimal(str(a[0])), Decimal(str(a[1]))
            bx, by = Decimal(str(b[0])), Decimal(str(b[1]))
            cx, cy = Decimal(str(c[0])), Decimal(str(c[1]))

            return (
                (bx - ax) * (cy - ay)
                - (by - ay) * (cx - ax)
            )

    def on_segment(a, b, p):
        return (
            orientation(a, b, p) == 0
            and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
        )

    def segments_intersect(a, b, c, d):
        o1 = orientation(a, b, c)
        o2 = orientation(a, b, d)
        o3 = orientation(c, d, a)
        o4 = orientation(c, d, b)

        if o1 * o2 < 0 and o3 * o4 < 0:
            return True

        return (
            on_segment(a, b, c)
            or on_segment(a, b, d)
            or on_segment(c, d, a)
            or on_segment(c, d, b)
        )

    for i in range(len(polygon_a)):
        a = polygon_a[i]
        b = polygon_a[(i + 1) % len(polygon_a)]

        for j in range(len(polygon_b)):
            c = polygon_b[j]
            d = polygon_b[(j + 1) % len(polygon_b)]

            if segments_intersect(a, b, c, d):
                return True

    return (
        point_inside_polygon_2d(polygon_a[0], polygon_b)
        or point_inside_polygon_2d(polygon_b[0], polygon_a)
    )


