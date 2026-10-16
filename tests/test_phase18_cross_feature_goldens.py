from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.datasheets import DatasheetDocument, DocumentTextBundle
from app.platform.gis import GeometrySource, GeometryTransformRequest
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridGenerator,
    GridLine,
    GridLoad,
    GridNetwork,
    GridStorage,
)
from app.platform.models import DesignRequirements
from app.platform.rooftop import (
    ExplicitRooftopModule,
    RooftopObstacle,
    RooftopStudyRequest,
    RooftopXYZPoint,
)
from app.services import gis
from app.services.datasheet_parameters import RegexDatasheetParameterExtractor
from app.services.datasheet_pipeline import build_structured_extraction
from app.services.diagram import diagram_from_grid_network, diagram_json, diagram_mermaid
from app.services.engineering_pipeline import run_engineering_pipeline
from app.services.rooftop_intelligence import analyze_rooftop
from app.platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
from test_platform_workflow import rooftop_requirements


def _source(source_type: str, source: str, confidence: float = 0.95) -> GeometrySource:
    return GeometrySource(
        source_type=source_type,
        source=source,
        confidence=confidence,
    )


def _square(size: float = 20.0) -> dict:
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


def _network(reverse_order: bool = False) -> GridNetwork:
    buses = [
        GridBus(bus_id="mv", nominal_voltage_kv=20),
        GridBus(bus_id="lv", nominal_voltage_kv=0.4),
    ]
    loads = [GridLoad(load_id="load.1", bus_id="lv", p_mw=0.08)]
    generators = [
        GridGenerator(
            generator_id="gen.1",
            bus_id="lv",
            p_mw=0.05,
            kind="STATIC_GENERATOR",
        )
    ]
    storage = [
        GridStorage(
            storage_id="storage.1",
            bus_id="lv",
            p_mw=0.01,
            energy_capacity_mwh=0.1,
            soc_fraction=0.5,
        )
    ]
    if reverse_order:
        buses.reverse()
        loads.reverse()
        generators.reverse()
        storage.reverse()
    return GridNetwork(
        network_id="grid.phase18",
        buses=buses,
        lines=[
            GridLine(
                line_id="line.1",
                from_bus="mv",
                to_bus="lv",
                length_km=0.2,
                r_ohm_per_km=0.2,
                x_ohm_per_km=0.08,
                max_current_ka=0.3,
            )
        ],
        loads=loads,
        generators=generators,
        storage=storage,
        external_grids=[
            GridExternalGrid(external_grid_id="utility", bus_id="mv")
        ],
        source="phase18 golden fixture",
    )


def test_golden_a_rooftop_geometry_plane_layout_and_dc_capacity():
    obstacle = RooftopObstacle(
        obstacle_id="obs.golden",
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
        exclusion_buffer_m=0.0,
        hard_exclusion=True,
        source=_source("SURVEY", "survey-obstacle"),
    )
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="roof.phase18.golden",
            roof_geometry=_square(20.0),
            roof_crs="EPSG:32639",
            roof_source=_source("SURVEY", "survey-roof"),
            edge_setback_m=1.0,
            obstacles=[obstacle],
            explicit_module=ExplicitRooftopModule(
                width_m=1.0,
                height_m=2.0,
                pmax_w=500.0,
                source=_source("USER_DRAWN", "module-user", 0.8),
                confidence="MEDIUM",
            ),
            layout_reference_deg=0.0,
            gap_x_m=0.1,
            gap_y_m=0.1,
            plane_points=[
                RooftopXYZPoint(x=500000, y=3900000, z=10),
                RooftopXYZPoint(x=500020, y=3900000, z=12),
                RooftopXYZPoint(x=500000, y=3900020, z=10),
                RooftopXYZPoint(x=500020, y=3900020, z=12),
            ],
            plane_source=_source("SURVEY", "survey-plane"),
        )
    )

    assert result.state == "READY"
    assert result.gross_area_m2 == pytest.approx(400.0, abs=1e-8)
    assert 0.0 < result.usable_area_m2 < 400.0
    assert result.plane.status == "PASS"
    assert result.plane.tilt_deg == pytest.approx(5.710593, rel=1e-5)
    assert result.plane.azimuth_deg == pytest.approx(270.0, abs=1e-6)
    assert result.selected_module_count == result.selected_layout.module_count
    assert result.selected_dc_capacity_kw == pytest.approx(
        result.selected_module_count * 0.5
    )
    assert result.dc_capacity_status == "CALCULATED"


def test_golden_b_crs_equivalence_preserves_physical_area():
    projected = _square(100.0)
    geographic = gis.transform_geometry(
        GeometryTransformRequest(
            geometry=projected,
            source_crs="EPSG:32639",
            target_crs="EPSG:4326",
        )
    )

    metric_projected = gis.measure_polygon(projected, "EPSG:32639")
    metric_geographic = gis.measure_polygon(geographic, "EPSG:4326")

    assert metric_projected.area_m2 == pytest.approx(10000.0, abs=1e-6)
    assert metric_geographic.area_m2 == pytest.approx(
        metric_projected.area_m2,
        rel=5e-4,
    )
    assert metric_geographic.perimeter_m == pytest.approx(
        metric_projected.perimeter_m,
        rel=5e-4,
    )


def test_golden_c_evidence_origins_survive_cross_feature_rooftop_derivation():
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="roof.phase18.evidence",
            roof_geometry=_square(10.0),
            roof_crs="EPSG:32639",
            roof_source=_source("USER_DRAWN", "roof-user", 0.9),
            edge_setback_m=0.0,
            explicit_module=ExplicitRooftopModule(
                width_m=1.0,
                height_m=2.0,
                pmax_w=500.0,
                source=_source("USER_DRAWN", "module-user", 0.8),
                confidence="MEDIUM",
            ),
            layout_reference_deg=0.0,
            plane_points=[
                RooftopXYZPoint(x=500000, y=3900000, z=10),
                RooftopXYZPoint(x=500010, y=3900000, z=11),
                RooftopXYZPoint(x=500000, y=3900010, z=10),
            ],
            plane_source=_source("SURVEY", "survey-plane"),
        )
    )
    origins = {record.origin for record in result.canonical_evidence}
    assert {"USER_PROVIDED", "MEASURED", "DERIVED"} <= origins

    dc = [
        record
        for record in result.canonical_evidence
        if record.evidence_type == "CALCULATION" and record.unit == "kW"
    ]
    assert len(dc) == 1
    assert dc[0].origin == "DERIVED"
    assert dc[0].value == pytest.approx(result.selected_dc_capacity_kw)
    assert "module_pmax_w" in (dc[0].method or "")


def test_golden_d_datasheet_extraction_preserves_values_units_and_raw_provenance():
    document = DatasheetDocument(
        document_id="doc.phase18.module",
        equipment_type="PV_MODULE",
        manufacturer="Demo Solar",
        model="D-620",
        source_type="MANUFACTURER_DATASHEET",
        source_reference="https://manufacturer.example/d620.pdf",
        sha256="a" * 64,
        downloaded_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
        page_count=1,
        pages=["placeholder"],
    )
    text = DocumentTextBundle(
        pages=[(
            "Demo Solar D-620\n"
            "Maximum Power at STC: 620 W\n"
            "Open Circuit Voltage: 50.2 V\n"
            "Maximum Power Voltage: 42.1 V\n"
            "Short Circuit Current: 15.4 A\n"
            "Maximum Power Current: 14.73 A\n"
            "Module Dimensions (L x W x H): 2384 x 1303 x 35 mm\n"
            "Module Weight: 33.5 kg"
        )],
        tables=[],
        native_text_used=True,
        table_parser_used=False,
        ocr_used=False,
        text_method="NATIVE_TEXT",
    )
    result = build_structured_extraction(
        document,
        text,
        RegexDatasheetParameterExtractor(),
        parser_version="phase18-regex-v2",
    )
    params = {item.parameter_name: item for item in result.parameters}

    assert result.status == "EXTRACTED"
    assert result.conflicts == {}
    assert result.source_reference == document.source_reference
    assert result.source_priority == 2
    assert params["pmax_w"].value == pytest.approx(620.0)
    assert params["voc_v"].value == pytest.approx(50.2)
    assert params["height_m"].value == pytest.approx(2.384)
    assert params["width_m"].value == pytest.approx(1.303)
    assert params["weight_kg"].value == pytest.approx(33.5)
    assert params["pmax_w"].page == 1
    assert params["pmax_w"].raw_value == "620 W"
    assert params["pmax_w"].extraction_method == "NATIVE_TEXT_REGEX_V1"
    assert params["pmax_w"].verification_status == "UNVERIFIED"


def test_golden_e_diagram_is_deterministic_and_never_invents_devices():
    first = diagram_from_grid_network(_network(False))
    second = diagram_from_grid_network(_network(True))

    assert diagram_json(first) == diagram_json(second)
    assert diagram_mermaid(first) == diagram_mermaid(second)

    node_types = {node.type for node in first.nodes}
    assert {"BUS", "GRID_SOURCE", "LOAD", "GENERATOR", "BESS"} <= node_types
    assert not {
        "BREAKER",
        "SWITCH",
        "METER",
        "INVERTER",
        "PV_ARRAY",
    } & node_types
    assert {
        node.engineering_reference
        for node in first.nodes
        if node.type in {"GENERATOR", "BESS"}
    } == {"GridGenerator:gen.1", "GridStorage:storage.1"}


def test_golden_f_end_to_end_pipeline_keeps_package_report_diagram_and_manifest_consistent():
    design = DesignRequirements(**rooftop_requirements())
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.phase18.pipeline",
            project_id=design.project_id,
            site_reference="site:phase18-roof",
            design=design,
            grid_network=_network(),
        )
    )

    assert result.state == "REPORT_READY"
    assert result.engineering_package is not None
    assert result.engineering_package_reference is not None
    assert result.report_reference is not None
    assert result.report_reference.media_type == "text/markdown"
    assert result.diagram_references
    assert result.financial_summary is not None
    assert result.simulation_summary is None
    assert any(
        stage.stage == "SIMULATION" and stage.status == "NOT_CHECKED"
        for stage in result.stages
    )

    manifest_artifacts = {
        item.artifact.artifact_id
        for item in result.study_manifest.results
    }
    assert result.engineering_package_reference.artifact_id in manifest_artifacts
    assert result.report_reference.artifact_id in manifest_artifacts
    assert {ref.artifact_id for ref in result.diagram_references} <= manifest_artifacts
    assert (
        result.study_manifest.input_hashes["design_requirements"]
        == result.engineering_package["input_hash"]
    )

    # Cross-feature invariant: diagram/report artifacts may summarize the package,
    # but they do not upgrade unchecked engineering domains.
    assert "21_financial_analysis" in result.engineering_package["sections"]
    assert "15_hourly_simulation" not in result.engineering_package["sections"]
