from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.solar_geometry_3d import (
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
from app.services.shading_3d import (
    evaluate_shading,
    extrude_obstacle,
    select_layout,
    sun_vector_to_sun,
)


def p(x, y, z):
    return Point3D(x_m=x, y_m=y, z_m=z)


def horizontal_module(module_id="m1", x0=0.0):
    return ModuleSurface3D(
        module_id=module_id,
        source="synthetic golden",
        corners=(
            p(x0, 0, 0),
            p(x0 + 1, 0, 0),
            p(x0 + 1, 1, 0),
            p(x0, 1, 0),
        ),
    )


def rectangular_mesh(mesh_id, xmin, xmax, ymin, ymax, z, category="OBSTACLE"):
    return Mesh3D(
        mesh_id=mesh_id,
        category=category,
        source="synthetic golden",
        triangles=[
            Triangle3D(
                triangle_id=f"{mesh_id}.1",
                a=p(xmin, ymin, z),
                b=p(xmax, ymin, z),
                c=p(xmax, ymax, z),
            ),
            Triangle3D(
                triangle_id=f"{mesh_id}.2",
                a=p(xmin, ymin, z),
                b=p(xmax, ymax, z),
                c=p(xmin, ymax, z),
            ),
        ],
    )


def overhead(weight=1):
    return SunPosition3D(
        solar_azimuth_deg=180,
        solar_elevation_deg=90,
        timestamp=datetime(2026, 6, 21, 12, tzinfo=timezone.utc),
        weight=weight,
    )


def test_enu_sun_vector_cardinal_geometry():
    east = sun_vector_to_sun(90, 0)
    north = sun_vector_to_sun(0, 0)
    up = sun_vector_to_sun(180, 90)
    assert east.tolist() == pytest.approx([1, 0, 0], abs=1e-12)
    assert north.tolist() == pytest.approx([0, 1, 0], abs=1e-12)
    assert up.tolist() == pytest.approx([0, 0, 1], abs=1e-12)


def test_clear_and_fully_blocked_module_golden():
    receiver = horizontal_module()
    clear = evaluate_shading(
        Shading3DRequest(receivers=[receiver], sun_positions=[overhead()])
    )
    row = clear["rows"][0]
    assert row["state"] == "CLEAR"
    assert row["geometric_shaded_fraction"] == 0
    assert row["front_direct_beam_multiplier"] == 1

    roof = rectangular_mesh("roof", 0, 1, 0, 1, 1, category="ROOF")
    blocked = evaluate_shading(
        Shading3DRequest(
            receivers=[receiver],
            occluders=[roof],
            sun_positions=[overhead()],
            sample_grid_u=5,
            sample_grid_v=5,
        )
    )
    row = blocked["rows"][0]
    assert row["state"] == "SHADED"
    assert row["blocked_sample_count"] == 25
    assert row["geometric_shaded_fraction"] == 1
    assert row["front_direct_beam_multiplier"] == 0
    assert row["occluder_category_hits"] == {"ROOF": 25}


def test_half_cover_gives_half_sampled_shade_fraction():
    receiver = horizontal_module()
    half = rectangular_mesh("half", 0, 0.5, 0, 1, 1)
    out = evaluate_shading(
        Shading3DRequest(
            receivers=[receiver],
            occluders=[half],
            sun_positions=[overhead()],
            sample_grid_u=10,
            sample_grid_v=10,
        )
    )
    row = out["rows"][0]
    assert row["blocked_sample_count"] == 50
    assert row["geometric_shaded_fraction"] == pytest.approx(0.5)
    assert row["front_direct_beam_multiplier"] == pytest.approx(0.5)


def test_horizon_blocking_is_separate_from_near_mesh_hits():
    receiver = horizontal_module()
    horizon = HorizonProfile(
        azimuth_deg=[0, 180],
        elevation_deg=[20, 20],
        source="survey horizon",
    )
    sun = SunPosition3D(solar_azimuth_deg=180, solar_elevation_deg=10)
    out = evaluate_shading(
        Shading3DRequest(
            receivers=[receiver],
            sun_positions=[sun],
            horizon=horizon,
        )
    )
    row = out["rows"][0]
    assert row["state"] == "HORIZON_BLOCKED"
    assert row["horizon_blocked"] is True
    assert row["blocked_sample_count"] == 0
    assert row["effective_direct_shaded_fraction"] == 1
    assert row["front_direct_beam_multiplier"] == 0


def test_back_facing_and_night_are_not_mislabeled_as_obstacle_shading():
    downward_front = ModuleSurface3D(
        module_id="down",
        source="synthetic",
        corners=(p(0, 0, 0), p(0, 1, 0), p(1, 1, 0), p(1, 0, 0)),
    )
    day = evaluate_shading(
        Shading3DRequest(
            receivers=[downward_front],
            sun_positions=[overhead()],
        )
    )["rows"][0]
    assert day["state"] == "FRONT_NOT_ILLUMINATED"
    assert day["effective_direct_shaded_fraction"] is None
    assert day["front_direct_beam_multiplier"] == 0

    night = evaluate_shading(
        Shading3DRequest(
            receivers=[horizontal_module()],
            sun_positions=[
                SunPosition3D(
                    solar_azimuth_deg=180,
                    solar_elevation_deg=-10,
                )
            ],
        )
    )["rows"][0]
    assert night["state"] == "SUN_BELOW_HORIZON"
    assert night["geometric_shaded_fraction"] == 0


def test_shading_constrained_layout_selects_clear_candidate():
    blocked = horizontal_module("blocked", 0)
    clear = horizontal_module("clear", 2)
    obstacle = rectangular_mesh("obstacle", 0, 1, 0, 1, 1)
    out = select_layout(
        ShadingLayoutSelectionRequest(
            receivers=[blocked, clear],
            occluders=[obstacle],
            sun_positions=[overhead()],
            sample_grid_u=5,
            sample_grid_v=5,
            minimum_weighted_unshaded_fraction=0.9,
        )
    )
    assert out["selection"]["accepted_module_ids"] == ["clear"]
    assert out["selection"]["rejected"][0]["module_id"] == "blocked"


def test_obstacle_extrusion_produces_top_and_side_triangles():
    mesh = extrude_obstacle(
        ObstacleExtrusionRequest(
            obstacle_id="box1",
            footprint_geojson={
                "type": "Polygon",
                "coordinates": [[[0, 0], [2, 0], [2, 1], [0, 1], [0, 0]]],
            },
            height_m=3,
            base_elevation_m=1,
            source="survey",
        )
    )
    assert mesh.category == "OBSTACLE"
    assert len(mesh.triangles) == 10
    assert max(
        point.z_m
        for triangle in mesh.triangles
        for point in (triangle.a, triangle.b, triangle.c)
    ) == 4


def test_invalid_nonplanar_module_and_degenerate_triangle_rejected():
    with pytest.raises(ValidationError, match="coplanar"):
        ModuleSurface3D(
            module_id="bad",
            source="test",
            corners=(p(0, 0, 0), p(1, 0, 0), p(1, 1, 1), p(0, 1, 0)),
        )
    with pytest.raises(ValidationError, match="nonzero area"):
        Triangle3D(
            triangle_id="t",
            a=p(0, 0, 0),
            b=p(1, 0, 0),
            c=p(2, 0, 0),
        )
