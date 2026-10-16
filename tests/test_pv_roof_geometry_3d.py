from app.services.pv_roof_geometry_3d import module_fully_inside_roof
import pytest

from app.services.pv_roof_geometry_3d import (
    intersect_shadow_ray_with_roof,
    project_module_shadow_on_roof,
)


def test_vertical_ray_intersects_flat_roof():
    result = intersect_shadow_ray_with_roof(
        point=(2.0, 3.0, 2.0),
        ray_direction=(0.0, 0.0, -1.0),
        roof_origin=(0.0, 0.0, 0.0),
        roof_normal=(0.0, 0.0, 1.0),
    )
    assert result == pytest.approx((2.0, 3.0, 0.0))


def test_oblique_ray_intersects_flat_roof():
    result = intersect_shadow_ray_with_roof(
        point=(0.0, 0.0, 2.0),
        ray_direction=(1.0, 0.0, -1.0),
        roof_origin=(0.0, 0.0, 0.0),
        roof_normal=(0.0, 0.0, 1.0),
    )
    assert result == pytest.approx((2.0, 0.0, 0.0))


def test_ray_pointing_away_from_roof_returns_none():
    result = intersect_shadow_ray_with_roof(
        point=(0.0, 0.0, 2.0),
        ray_direction=(0.0, 0.0, 1.0),
        roof_origin=(0.0, 0.0, 0.0),
        roof_normal=(0.0, 0.0, 1.0),
    )
    assert result is None


def test_parallel_ray_returns_none():
    result = intersect_shadow_ray_with_roof(
        point=(0.0, 0.0, 2.0),
        ray_direction=(1.0, 0.0, 0.0),
        roof_origin=(0.0, 0.0, 0.0),
        roof_normal=(0.0, 0.0, 1.0),
    )
    assert result is None


def test_zero_roof_normal_rejected():
    with pytest.raises(ValueError, match="INVALID_ROOF_NORMAL"):
        intersect_shadow_ray_with_roof(
            point=(0.0, 0.0, 2.0),
            ray_direction=(0.0, 0.0, -1.0),
            roof_origin=(0.0, 0.0, 0.0),
            roof_normal=(0.0, 0.0, 0.0),
        )


def module_corners():
    return (
        (0.0, 0.0, 2.0),
        (2.0, 0.0, 2.0),
        (2.0, 1.0, 2.0),
        (0.0, 1.0, 2.0),
    )


def test_module_shadow_flat_roof():
    result = project_module_shadow_on_roof(
        module_corners=module_corners(),
        ray_direction=(0.0, 0.0, -1.0),
        roof_origin=(0.0, 0.0, 0.0),
        roof_normal=(0.0, 0.0, 1.0),
    )

    expected = (
        (0.0, 0.0, 0.0),
        (2.0, 0.0, 0.0),
        (2.0, 1.0, 0.0),
        (0.0, 1.0, 0.0),
    )

    for actual, target in zip(result, expected):
        assert actual == pytest.approx(target)


def test_module_shadow_oblique_sun():
    result = project_module_shadow_on_roof(
        module_corners=module_corners(),
        ray_direction=(1.0, 0.0, -1.0),
        roof_origin=(0.0, 0.0, 0.0),
        roof_normal=(0.0, 0.0, 1.0),
    )

    assert result[0] == pytest.approx((2.0, 0.0, 0.0))
    assert result[1] == pytest.approx((4.0, 0.0, 0.0))


def test_module_shadow_pitched_roof():
    result = project_module_shadow_on_roof(
        module_corners=module_corners(),
        ray_direction=(0.0, 0.0, -1.0),
        roof_origin=(0.0, 0.0, 0.0),
        roof_normal=(-0.5, 0.0, 1.0),
    )

    expected = (
        (0.0, 0.0, 0.0),
        (2.0, 0.0, 1.0),
        (2.0, 1.0, 1.0),
        (0.0, 1.0, 0.0),
    )

    for actual, target in zip(result, expected):
        assert actual == pytest.approx(target)

from app.services.pv_roof_geometry_3d import point_inside_polygon_2d


def test_point_inside_roof():
    roof = ((0, 0), (10, 0), (10, 8), (0, 8))
    assert point_inside_polygon_2d((5, 4), roof) is True


def test_point_outside_roof():
    roof = ((0, 0), (10, 0), (10, 8), (0, 8))
    assert point_inside_polygon_2d((12, 4), roof) is False


def test_point_on_roof_edge():
    roof = ((0, 0), (10, 0), (10, 8), (0, 8))
    assert point_inside_polygon_2d((5, 0), roof) is True


def test_point_on_roof_corner():
    roof = ((0, 0), (10, 0), (10, 8), (0, 8))
    assert point_inside_polygon_2d((0, 0), roof) is True


def test_point_in_l_shaped_roof_cutout():
    roof = (
        (0, 0), (10, 0), (10, 3),
        (3, 3), (3, 8), (0, 8),
    )
    assert point_inside_polygon_2d((6, 6), roof) is False

def test_all_corners_inside_but_module_crosses_roof_cutout():
    roof = (
        (0, 0), (10, 0), (10, 3),
        (3, 3), (3, 8), (0, 8),
    )

    module = (
        (1, 1), (9, 1),
        (9, 2), (1, 2),
    )

    assert all(
        point_inside_polygon_2d(corner, roof)
        for corner in module
    )

    # This module is entirely inside the lower part of the L-shaped roof.
    # The full-containment evaluator will be tested separately.

def test_module_crosses_concave_roof_boundary():
    roof = (
        (0, 0), (10, 0), (10, 3),
        (3, 3), (3, 8), (0, 8),
    )

    module = (
        (2, 2),
        (8, 2),
        (8, 4),
        (2, 4),
    )

    assert module_fully_inside_roof(module, roof) is False


def test_module_edge_overlaps_concave_cutout_boundary():
    roof = (
        (0, 0), (10, 0), (10, 3),
        (3, 3), (3, 8), (0, 8),
    )

    module = (
        (2, 2), (8, 2),
        (8, 3), (2, 3),
    )

    assert module_fully_inside_roof(module, roof) is True


def test_module_crosses_roof_cutout_with_boundary_contact():
    roof = (
        (0, 0), (10, 0), (10, 3),
        (3, 3), (3, 8), (0, 8),
    )

    module = (
        (2, 2), (8, 2),
        (8, 4), (2, 4),
    )

    assert module_fully_inside_roof(module, roof) is False


def test_module_edge_leaves_and_reenters_concave_roof():
    roof = (
        (0, 0), (12, 0), (12, 10),
        (9, 10), (9, 3), (7, 3),
        (7, 10), (5, 10), (5, 3),
        (3, 3), (3, 10), (0, 10),
    )

    module = (
        (1, 5), (11, 5),
        (11, 6), (1, 6),
    )

    assert all(
        point_inside_polygon_2d(corner, roof)
        for corner in module
    )

    assert module_fully_inside_roof(module, roof) is False

def test_self_intersecting_roof_polygon_rejected():
    roof = (
        (0, 0),
        (10, 10),
        (0, 10),
        (10, 0),
    )

    module = (
        (1, 1),
        (2, 1),
        (2, 2),
        (1, 2),
    )

    with pytest.raises(ValueError, match="INVALID_ROOF_POLYGON"):
        module_fully_inside_roof(module, roof)

def test_self_intersecting_roof_polygon_rejected():
    roof = (
        (0, 0),
        (10, 10),
        (0, 10),
        (10, 0),
    )

    module = (
        (1, 1),
        (2, 1),
        (2, 2),
        (1, 2),
    )

    with pytest.raises(ValueError, match="INVALID_ROOF_POLYGON"):
        module_fully_inside_roof(module, roof)

def test_self_intersecting_module_polygon_rejected():
    roof = (
        (0, 0), (10, 0),
        (10, 10), (0, 10),
    )

    module = (
        (2, 2), (6, 6),
        (2, 6), (6, 2),
    )

    with pytest.raises(ValueError, match="INVALID_MODULE_POLYGON"):
        module_fully_inside_roof(module, roof)

def test_concave_module_polygon_rejected():
    roof = (
        (0, 0), (10, 0),
        (10, 10), (0, 10),
    )

    module = (
        (2, 2),
        (6, 2),
        (4, 3),
        (6, 6),
        (2, 6),
    )

    with pytest.raises(ValueError, match="INVALID_MODULE_POLYGON"):
        module_fully_inside_roof(module, roof)

def test_trapezoid_module_polygon_rejected():
    roof = (
        (0, 0), (10, 0),
        (10, 10), (0, 10),
    )

    module = (
        (2, 2),
        (6, 2),
        (5, 5),
        (2, 5),
    )

    with pytest.raises(ValueError, match="INVALID_MODULE_POLYGON"):
        module_fully_inside_roof(module, roof)



def test_rectangle_corners_inside_but_surface_outside_roof():
    roof = (
        (0, 0),
        (10, 0),
        (10, 10),
        (7, 10),
        (7, 3),
        (3, 3),
        (3, 10),
        (0, 10),
    )

    module = (
        (1, 1),
        (9, 1),
        (9, 5),
        (1, 5),
    )

    assert all(
        point_inside_polygon_2d(corner, roof)
        for corner in module
    )

    assert module_fully_inside_roof(module, roof) is False

def test_nan_roof_coordinate_rejected():
    roof = (
        (0, 0), (10, 0),
        (10, float("nan")), (0, 10),
    )
    module = ((1, 1), (2, 1), (2, 2), (1, 2))

    with pytest.raises(ValueError, match="INVALID_ROOF_POLYGON"):
        module_fully_inside_roof(module, roof)


def test_infinite_module_coordinate_rejected():
    roof = ((0, 0), (10, 0), (10, 10), (0, 10))
    module = (
        (1, 1), (float("inf"), 1),
        (2, 2), (1, 2),
    )

    with pytest.raises(ValueError, match="INVALID_MODULE_POLYGON"):
        module_fully_inside_roof(module, roof)

def test_module_overlaps_roof_obstacle():
    from app.services.pv_roof_geometry_3d import (
        polygons_overlap_2d,
    )

    module = (
        (2, 2), (6, 2),
        (6, 5), (2, 5),
    )

    obstacle = (
        (4, 3), (8, 3),
        (8, 6), (4, 6),
    )

    assert polygons_overlap_2d(module, obstacle) is True


def test_obstacle_polygon_collision_cases():
    from app.services.pv_roof_geometry_3d import polygons_overlap_2d

    module = ((0, 0), (4, 0), (4, 4), (0, 4))

    cases = [
        ("separate", ((5, 0), (7, 0), (7, 2), (5, 2)), False),
        ("edge_touch", ((4, 1), (6, 1), (6, 3), (4, 3)), True),
        ("corner_touch", ((4, 4), (6, 4), (6, 6), (4, 6)), True),
        ("contained", ((1, 1), (2, 1), (2, 2), (1, 2)), True),
        ("partial", ((3, 2), (6, 2), (6, 5), (3, 5)), True),
    ]

    for name, obstacle, expected in cases:
        assert polygons_overlap_2d(module, obstacle) is expected, name
        assert polygons_overlap_2d(obstacle, module) is expected, name


def test_obstacle_invalid_polygon_rejected():
    from app.services.pv_roof_geometry_3d import polygons_overlap_2d

    module = ((0, 0), (4, 0), (4, 4), (0, 4))

    invalid_obstacles = [
        ((0, 0), (4, 4), (0, 4), (4, 0)),
        ((1, 1), (2, 2), (3, 3), (4, 4)),
    ]

    for obstacle in invalid_obstacles:
        with pytest.raises(ValueError, match="INVALID_POLYGON"):
            polygons_overlap_2d(module, obstacle)


def test_obstacle_floating_point_boundaries():
    from app.services.pv_roof_geometry_3d import polygons_overlap_2d

    module = (
        (0.0, 0.0),
        (4.0, 0.0),
        (4.0, 4.0),
        (0.0, 4.0),
    )

    gap = 1e-9

    separated = (
        (4.0 + gap, 1.0),
        (6.0 + gap, 1.0),
        (6.0 + gap, 3.0),
        (4.0 + gap, 3.0),
    )

    touching = (
        (4.0, 1.0),
        (6.0, 1.0),
        (6.0, 3.0),
        (4.0, 3.0),
    )

    overlapping = (
        (4.0 - gap, 1.0),
        (6.0 - gap, 1.0),
        (6.0 - gap, 3.0),
        (4.0 - gap, 3.0),
    )

    assert polygons_overlap_2d(module, separated) is False
    assert polygons_overlap_2d(module, touching) is True
    assert polygons_overlap_2d(module, overlapping) is True


def test_obstacle_large_coordinates():
    from app.services.pv_roof_geometry_3d import polygons_overlap_2d

    base = 1e9

    module = (
        (base, base),
        (base + 4, base),
        (base + 4, base + 4),
        (base, base + 4),
    )

    separated = (
        (base + 5, base + 1),
        (base + 7, base + 1),
        (base + 7, base + 3),
        (base + 5, base + 3),
    )

    touching = (
        (base + 4, base + 1),
        (base + 6, base + 1),
        (base + 6, base + 3),
        (base + 4, base + 3),
    )

    overlapping = (
        (base + 3, base + 1),
        (base + 6, base + 1),
        (base + 6, base + 3),
        (base + 3, base + 3),
    )

    assert polygons_overlap_2d(module, separated) is False
    assert polygons_overlap_2d(module, touching) is True
    assert polygons_overlap_2d(module, overlapping) is True


def test_obstacle_large_coordinates_small_gap():
    from app.services.pv_roof_geometry_3d import polygons_overlap_2d

    base = 1e9
    gap = 1e-5

    module = (
        (base, base),
        (base + 4, base),
        (base + 4, base + 4),
        (base, base + 4),
    )

    separated = (
        (base + 4 + gap, base + 1),
        (base + 6 + gap, base + 1),
        (base + 6 + gap, base + 3),
        (base + 4 + gap, base + 3),
    )

    overlapping = (
        (base + 4 - gap, base + 1),
        (base + 6 - gap, base + 1),
        (base + 6 - gap, base + 3),
        (base + 4 - gap, base + 3),
    )

    assert polygons_overlap_2d(module, separated) is False
    assert polygons_overlap_2d(module, overlapping) is True
