from __future__ import annotations

import pytest

from app.platform.equipment import EquipmentProvenance, PVModuleCatalogRecord
from app.platform.gis import GeometrySource
from app.platform.rooftop import (
    ExplicitRooftopModule,
    RooftopObstacle,
    RooftopStudyRequest,
    RooftopXYZPoint,
)
from app.services.rooftop_intelligence import analyze_rooftop


def _source(name: str = "pytest") -> GeometrySource:
    return GeometrySource(
        source_type="USER_DRAWN",
        source=name,
        confidence=0.95,
    )


def _roof(size: float = 20.0) -> dict:
    x0, y0 = 500000.0, 3900000.0
    return {
        "type": "Polygon",
        "coordinates": [[
            [x0, y0],
            [x0 + size, y0],
            [x0 + size, y0 + size],
            [x0, y0 + size],
            [x0, y0],
        ]],
    }


def _plane_points():
    # z = 0.1 * (x - 500000) + 10 -> ~5.71 degree tilt, downslope west.
    return [
        RooftopXYZPoint(x=500000, y=3900000, z=10),
        RooftopXYZPoint(x=500020, y=3900000, z=12),
        RooftopXYZPoint(x=500000, y=3900020, z=10),
        RooftopXYZPoint(x=500020, y=3900020, z=12),
    ]


def _explicit_module(pmax_w: float | None = 500.0):
    return ExplicitRooftopModule(
        width_m=1.0,
        height_m=2.0,
        pmax_w=pmax_w,
        source=_source("module-user"),
        confidence="MEDIUM",
    )


def test_complete_rooftop_study_reuses_plane_usable_area_and_layout_engines():
    obstacle = RooftopObstacle(
        obstacle_id="obs.1",
        footprint={
            "type": "Polygon",
            "coordinates": [[
                [500008, 3900008],
                [500012, 3900008],
                [500012, 3900012],
                [500008, 3900012],
                [500008, 3900008],
            ]],
        },
        crs="EPSG:32639",
        height_m=1.5,
        hard_exclusion=True,
        source=_source("survey-obstacle"),
    )
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="roof.study.1",
            roof_geometry=_roof(),
            roof_crs="EPSG:32639",
            roof_source=_source("survey-roof"),
            edge_setback_m=1.0,
            obstacles=[obstacle],
            explicit_module=_explicit_module(),
            layout_reference_deg=0,
            gap_x_m=0.1,
            gap_y_m=0.1,
            plane_points=_plane_points(),
            plane_source=_source("survey-plane"),
        )
    )

    assert result.state == "READY"
    assert result.plane.status == "PASS"
    assert result.plane.tilt_deg == pytest.approx(5.710593, rel=1e-5)
    assert result.plane.azimuth_deg == pytest.approx(270.0, abs=1e-6)
    assert result.gross_area_m2 == pytest.approx(400.0)
    assert 0 < result.usable_area_m2 < result.gross_area_m2
    assert result.obstacle_count == 1
    assert result.portrait is not None
    assert result.landscape is not None
    assert result.selected_layout is not None
    assert result.selected_module_count == result.selected_layout.module_count
    assert result.selected_dc_capacity_kw == pytest.approx(
        result.selected_module_count * 0.5
    )
    assert result.dc_capacity_status == "CALCULATED"
    assert result.evidence.roof_geometry_source.source == "survey-roof"
    assert result.evidence.explicit_module_source.source == "module-user"
    assert result.evidence.obstacle_sources[0].source == "survey-obstacle"


def test_missing_pmax_keeps_layout_but_blocks_dc_capacity_calculation():
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="roof.study.no-pmax",
            roof_geometry=_roof(),
            roof_crs="EPSG:32639",
            roof_source=_source(),
            edge_setback_m=0,
            explicit_module=_explicit_module(pmax_w=None),
            layout_reference_deg=0,
            plane_points=_plane_points(),
            plane_source=_source("plane"),
        )
    )
    assert result.state == "PARTIAL"
    assert result.selected_module_count is not None
    assert result.selected_module_count > 0
    assert result.selected_dc_capacity_kw is None
    assert result.dc_capacity_status == "NOT_CHECKED"
    assert "MODULE_PMAX_REQUIRED_FOR_DC_CAPACITY" in result.blockers


def test_missing_3d_points_does_not_infer_roof_plane():
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="roof.study.2d",
            roof_geometry=_roof(),
            roof_crs="EPSG:32639",
            roof_source=_source(),
            edge_setback_m=0,
            explicit_module=_explicit_module(),
            layout_reference_deg=0,
        )
    )
    assert result.state == "PARTIAL"
    assert result.plane.status == "NOT_CHECKED"
    assert result.plane.tilt_deg is None
    assert result.plane.azimuth_deg is None
    assert "ROOF_PLANE_NOT_CHECKED_NO_3D_POINTS" in result.warnings


def test_catalog_module_without_dimensions_fails_closed_instead_of_guessing():
    source = EquipmentProvenance(
        source_id="source.1",
        source_type="USER_SUPPLIED",
        source_reference="pytest",
    )
    module = PVModuleCatalogRecord(
        catalog_id="pv.test.1",
        revision=1,
        manufacturer="Test",
        model="NoDimensions",
        pmax_w=500,
        sources=[source],
    )
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="roof.study.no-dimensions",
            roof_geometry=_roof(),
            roof_crs="EPSG:32639",
            roof_source=_source(),
            edge_setback_m=0,
            module_record=module,
            layout_reference_deg=0,
            plane_points=_plane_points(),
            plane_source=_source("plane"),
        )
    )
    assert result.state == "BLOCKED"
    assert result.portrait is None
    assert result.landscape is None
    assert "MODULE_DIMENSIONS_REQUIRED" in result.blockers
    assert result.evidence.module_catalog_id == "pv.test.1"


def test_portrait_landscape_selection_is_deterministic_and_explainable():
    request = RooftopStudyRequest(
        rooftop_study_id="roof.study.selection",
        roof_geometry=_roof(),
        roof_crs="EPSG:32639",
        roof_source=_source(),
        edge_setback_m=0,
        explicit_module=_explicit_module(),
        layout_reference_deg=0,
        gap_x_m=0,
        gap_y_m=0,
        plane_points=_plane_points(),
        plane_source=_source("plane"),
    )
    first = analyze_rooftop(request)
    second = analyze_rooftop(request)
    assert first.selected_orientation == second.selected_orientation
    assert first.selected_module_count == second.selected_module_count
    assert first.selection_reason == second.selection_reason
    assert first.selected_orientation in {"PORTRAIT", "LANDSCAPE"}
    assert first.selection_reason
    if first.portrait.module_count == first.landscape.module_count:
        assert first.selected_orientation == "PORTRAIT"
