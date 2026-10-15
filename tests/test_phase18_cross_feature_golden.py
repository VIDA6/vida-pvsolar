from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.platform.datasheets import DatasheetDocument, DocumentTextBundle
from app.platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
from app.platform.equipment import EquipmentProvenance, PVModuleCatalogRecord
from app.platform.foundations import Connection, Topology, TopologyComponent
from app.platform.gis import (
    DistanceMeasureRequest,
    ExclusionZone,
    GeometrySource,
    GeometryTransformRequest,
    TrueScaleLayoutRequest,
)
from app.platform.models import DesignRequirements
from app.platform.package import EngineeringPackage, boq
from app.platform.rooftop import (
    ExplicitRooftopModule,
    RooftopObstacle,
    RooftopStudyRequest,
    RooftopXYZPoint,
)
from app.services import gis
from app.services.datasheet_parameters import RegexDatasheetParameterExtractor
from app.services.datasheet_pipeline import build_structured_extraction
from app.services.diagram import diagram_from_topology, diagram_json, diagram_mermaid
from app.services.document_intelligence import analyze_document
from app.services.engineering_pipeline import run_engineering_pipeline
from app.services.rooftop_intelligence import analyze_rooftop
from test_document_intelligence_v2 import text_pdf
from test_platform_simulation import BATTERY
from test_platform_workflow import rooftop_requirements


def _source(kind: str, name: str) -> GeometrySource:
    return GeometrySource(
        source_type=kind,
        source=name,
        confidence=0.95,
    )


def _projected_square(size: float, x0: float = 500000.0, y0: float = 3900000.0):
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


def test_golden_a_rooftop_known_geometry_preserves_area_layout_and_dc_consistency():
    roof = _projected_square(6.0)
    exclusion = ExclusionZone(
        exclusion_id="ex.center",
        geometry={
            "type": "Polygon",
            "coordinates": [[
                [500002.0, 3900002.0],
                [500004.0, 3900002.0],
                [500004.0, 3900004.0],
                [500002.0, 3900004.0],
                [500002.0, 3900002.0],
            ]],
        },
        crs="EPSG:32639",
        reason="known-central-exclusion",
        source=_source("USER_DRAWN", "golden-exclusion"),
        hard_or_soft="HARD",
    )
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="golden.rooftop.a",
            roof_geometry=roof,
            roof_crs="EPSG:32639",
            roof_source=_source("USER_DRAWN", "golden-roof"),
            edge_setback_m=1.0,
            exclusions=[exclusion],
            explicit_module=ExplicitRooftopModule(
                width_m=1.0,
                height_m=1.0,
                pmax_w=500.0,
                source=_source("USER_DRAWN", "golden-module"),
                confidence="HIGH",
            ),
            layout_reference_deg=0.0,
            gap_x_m=0.0,
            gap_y_m=0.0,
            max_module_count=100,
        )
    )

    # 6x6 roof -> 1 m perimeter setback => 4x4 = 16 m2.
    # Central 2x2 hard exclusion removes exactly 4 m2.
    # Module packing is a bounded grid heuristic, not an area/module-area quotient
    # or proof of globally optimal packing, so the golden locks consistency rather
    # than inventing an exact theoretical module count.
    assert result.gross_area_m2 == pytest.approx(36.0)
    assert result.usable_area_m2 == pytest.approx(12.0)
    assert result.selected_layout is not None
    assert result.selected_module_count == result.selected_layout.module_count
    assert 0 < result.selected_module_count <= 12
    assert result.selected_layout.packed_module_area_m2 <= result.usable_area_m2 + 1e-6
    assert result.selected_dc_capacity_kw == pytest.approx(
        result.selected_module_count * 0.5
    )
    assert result.dc_capacity_status == "CALCULATED"
    assert result.selected_orientation == "PORTRAIT"


def test_golden_b_crs_equivalence_for_area_distance_and_layout():
    projected = _projected_square(20.2)
    wgs = gis.transform_geometry(
        GeometryTransformRequest(
            geometry=projected,
            source_crs="EPSG:32639",
            target_crs="EPSG:4326",
        )
    )

    area_projected = gis.measure_polygon(projected, "EPSG:32639")
    area_wgs = gis.measure_polygon(wgs, "EPSG:4326")
    assert area_wgs.area_m2 == pytest.approx(area_projected.area_m2, rel=2e-6)

    p1 = {"type": "Point", "coordinates": [500000.0, 3900000.0]}
    p2 = {"type": "Point", "coordinates": [500100.0, 3900000.0]}
    p1_wgs = gis.transform_geometry(
        GeometryTransformRequest(
            geometry=p1,
            source_crs="EPSG:32639",
            target_crs="EPSG:4326",
        )
    )
    p2_wgs = gis.transform_geometry(
        GeometryTransformRequest(
            geometry=p2,
            source_crs="EPSG:32639",
            target_crs="EPSG:4326",
        )
    )
    d_projected = gis.measure_distance(
        DistanceMeasureRequest(left=p1, right=p2, crs="EPSG:32639")
    )
    d_wgs = gis.measure_distance(
        DistanceMeasureRequest(left=p1_wgs, right=p2_wgs, crs="EPSG:4326")
    )
    assert d_projected.distance_m == pytest.approx(100.0)
    assert d_wgs.distance_m == pytest.approx(d_projected.distance_m, abs=0.05)

    layout_projected = gis.true_scale_layout(
        TrueScaleLayoutRequest(
            boundary=projected,
            crs="EPSG:32639",
            module_width_m=2.0,
            module_height_m=1.0,
            orientation_deg=0.0,
            max_module_count=1000,
        )
    )
    layout_wgs = gis.true_scale_layout(
        TrueScaleLayoutRequest(
            boundary=wgs,
            crs="EPSG:4326",
            module_width_m=2.0,
            module_height_m=1.0,
            orientation_deg=0.0,
            max_module_count=1000,
        )
    )
    assert layout_wgs.module_count == layout_projected.module_count
    assert layout_wgs.usable_area_m2 == pytest.approx(
        layout_projected.usable_area_m2,
        rel=2e-6,
    )


def test_golden_c_rooftop_preserves_all_required_evidence_origins():
    provenance = EquipmentProvenance(
        source_id="src.module.manufacturer",
        source_type="MANUFACTURER_DATASHEET",
        source_reference="https://manufacturer.example/golden-module.pdf",
    )
    module = PVModuleCatalogRecord(
        catalog_id="pv.golden.500",
        revision=1,
        manufacturer="Golden Solar",
        model="G-500",
        pmax_w=500.0,
        width_m=1.0,
        height_m=2.0,
        sources=[provenance],
    )
    unknown_obstacle = RooftopObstacle(
        obstacle_id="unknown.1",
        footprint={
            "type": "Polygon",
            "coordinates": [[
                [500008.0, 3900008.0],
                [500009.0, 3900008.0],
                [500009.0, 3900009.0],
                [500008.0, 3900009.0],
                [500008.0, 3900008.0],
            ]],
        },
        crs="EPSG:32639",
        height_m=None,
        exclusion_buffer_m=0.0,
        hard_exclusion=False,
        source=_source("UNKNOWN", "unvalidated-obstacle"),
    )
    plane_points = [
        RooftopXYZPoint(x=500000, y=3900000, z=10),
        RooftopXYZPoint(x=500020, y=3900000, z=12),
        RooftopXYZPoint(x=500000, y=3900020, z=10),
        RooftopXYZPoint(x=500020, y=3900020, z=12),
    ]
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="golden.evidence.c",
            roof_geometry=_projected_square(20.0),
            roof_crs="EPSG:32639",
            roof_source=_source("USER_DRAWN", "user-roof"),
            edge_setback_m=0.0,
            obstacles=[unknown_obstacle],
            module_record=module,
            layout_reference_deg=0.0,
            plane_points=plane_points,
            plane_source=_source("SURVEY", "survey-plane"),
        )
    )

    origins = {record.origin for record in result.canonical_evidence}
    assert {
        "USER_PROVIDED",
        "DERIVED",
        "EXTERNAL_SOURCE",
        "MEASURED",
        "NOT_CHECKED",
    } <= origins

    by_source = {record.source: record for record in result.canonical_evidence}
    assert by_source["user-roof"].origin == "USER_PROVIDED"
    assert by_source["survey-plane"].origin == "MEASURED"
    assert by_source["MANUFACTURER_DATASHEET"].origin == "EXTERNAL_SOURCE"
    assert by_source["unvalidated-obstacle"].origin == "NOT_CHECKED"


def test_golden_d_document_detection_and_datasheet_parameter_provenance():
    text = """
    Golden Solar G-620 Photovoltaic Module
    Maximum Power at STC: 620 W
    Open Circuit Voltage: 50.2 V
    Maximum Power Voltage: 42.1 V
    Short Circuit Current: 15.4 A
    Maximum Power Current: 14.73 A
    Module Efficiency: 22.4 %
    Module Dimensions (L x W x H): 2384 x 1303 x 35 mm
    Module Weight: 33.5 kg
    """
    analysis = analyze_document(
        text_pdf(text),
        filename="golden-module.pdf",
        mime_type="application/pdf",
        manufacturer_candidates=["Golden Solar"],
        model_candidates=["G-620"],
        min_native_text_chars=20,
    )
    detection = analysis.datasheet_detection
    assert detection.is_likely_datasheet is True
    assert detection.equipment_type == "PV_MODULE"
    assert detection.manufacturer == "Golden Solar"
    assert detection.model == "G-620"

    document = DatasheetDocument(
        document_id="doc.golden.g620",
        equipment_type="PV_MODULE",
        manufacturer=detection.manufacturer,
        model=detection.model,
        source_type="MANUFACTURER_DATASHEET",
        source_reference="https://manufacturer.example/g620.pdf",
        sha256=analysis.extraction.document.sha256,
        downloaded_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
        page_count=len(analysis.extraction.pages),
        pages=[f"page:{page.page}" for page in analysis.extraction.pages],
    )
    bundle = DocumentTextBundle(
        pages=[page.text for page in analysis.extraction.pages],
        tables=[],
        native_text_used=True,
        table_parser_used=False,
        ocr_used=False,
        text_method="NATIVE_TEXT",
    )
    extracted = build_structured_extraction(
        document,
        bundle,
        RegexDatasheetParameterExtractor(),
        parser_version="golden-regex-v2",
    )
    params = {p.parameter_name: p for p in extracted.parameters}
    assert params["pmax_w"].value == pytest.approx(620)
    assert params["voc_v"].value == pytest.approx(50.2)
    assert params["vmp_v"].value == pytest.approx(42.1)
    assert params["isc_a"].value == pytest.approx(15.4)
    assert params["imp_a"].value == pytest.approx(14.73)
    assert params["height_m"].value == pytest.approx(2.384)
    assert params["width_m"].value == pytest.approx(1.303)
    assert params["weight_kg"].value == pytest.approx(33.5)
    assert params["efficiency_fraction"].value == pytest.approx(0.224)
    for name in ("pmax_w", "voc_v", "vmp_v", "isc_a", "imp_a"):
        assert params[name].page == 1
        assert params[name].raw_label
        assert params[name].raw_value
        assert params[name].extraction_method == "NATIVE_TEXT_REGEX_V1"


def test_golden_e_pv_bess_topology_diagram_and_boq_are_deterministic():
    topology = Topology(
        components=[
            TopologyComponent(
                instance_id="pv.array",
                kind="MODULE",
                catalog_id="pv.golden.500",
                catalog_revision=1,
                quantity=10,
                power_kw=5.0,
            ),
            TopologyComponent(
                instance_id="pv.inverter",
                kind="INVERTER",
                catalog_id="inv.golden.5",
                catalog_revision=1,
                quantity=1,
                power_kw=5.0,
            ),
            TopologyComponent(
                instance_id="battery.bank",
                kind="BATTERY",
                catalog_id="bat.golden.10",
                catalog_revision=1,
                quantity=1,
                power_kw=5.0,
            ),
            TopologyComponent(
                instance_id="battery.pcs",
                kind="PCS",
                quantity=1,
                power_kw=5.0,
            ),
            TopologyComponent(instance_id="ac.bus", kind="BUS", quantity=1),
            TopologyComponent(instance_id="load.1", kind="LOAD", quantity=1),
            TopologyComponent(
                instance_id="cable.load",
                kind="CABLE",
                quantity=2,
                length_m=25.0,
            ),
        ],
        connections=[
            Connection(from_id="pv.array", to_id="pv.inverter", circuit="DC"),
            Connection(from_id="battery.bank", to_id="battery.pcs", circuit="DC"),
            Connection(from_id="pv.inverter", to_id="ac.bus", circuit="LV_AC"),
            Connection(from_id="battery.pcs", to_id="ac.bus", circuit="LV_AC"),
            Connection(from_id="ac.bus", to_id="cable.load", circuit="LV_AC"),
            Connection(from_id="cable.load", to_id="load.1", circuit="LV_AC"),
        ],
    )
    diagram = diagram_from_topology(
        topology,
        diagram_id="diagram.golden.pv-bess",
        source_reference="topology:golden.pv-bess",
        title="Golden PV+BESS",
    )
    first_json = diagram_json(diagram)
    first_mermaid = diagram_mermaid(diagram)
    assert first_json == diagram_json(diagram)
    assert first_mermaid == diagram_mermaid(diagram)

    node_types = {node.type for node in diagram.nodes}
    assert {"PV_ARRAY", "INVERTER", "BESS", "BUS", "LOAD"} <= node_types
    assert not {"BREAKER", "SWITCH", "METER"} & node_types
    assert len(diagram.nodes) == len(topology.components)
    assert len(diagram.edges) == len(topology.connections)
    assert boq(topology) == [
        {"instance_id": "cable.load", "quantity": 50.0, "unit": "m"}
    ]


def test_golden_f_8760_pipeline_preserves_lineage_package_finance_and_report():
    raw = rooftop_requirements()
    raw.pop("specific_yield_kwh_per_kwp")
    raw["evidence"].append(
        dict(
            evidence_id="battery-source",
            type="USER_INPUT",
            source="golden battery fixture",
        )
    )
    timestamps = [
        datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        for i in range(8760)
    ]
    raw["simulation"] = dict(
        timestamps=timestamps,
        pv_ac_kw=[10.0 if 8 <= t.hour < 16 else 0.0 for t in timestamps],
        load_kw=[1.0] * 8760,
        critical_load_kw=[0.5] * 8760,
        grid_connected=False,
        strategy="OFF_GRID_LOAD_FOLLOWING",
        battery={**BATTERY, "evidence_ids": ["battery-source"]},
        time_basis="CALENDAR_YEAR",
        timezone="UTC",
        input_source="golden explicit 8760 PV/load profile",
    )
    raw["simulation_reference_dc_kwp"] = 19.8
    design = DesignRequirements(**raw)

    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="golden.pipeline.f",
            project_id=design.project_id,
            site_reference="site:golden-rooftop",
            design=design,
        )
    )

    assert result.state == "REPORT_READY"
    assert result.simulation_summary is not None
    hourly = result.simulation_summary["15_hourly_simulation"]
    assert hourly["interval_count"] == 8760
    assert abs(hourly["annual_balance_residual_kwh"]) < 1e-8
    assert result.financial_summary is not None
    assert result.financial_summary["currency"] == "TOMAN"
    assert result.bom_summary
    # No explicit cable-length input exists in DesignRequirements, so the pipeline must not invent BOQ.
    assert result.boq_summary is None
    assert result.report_reference is not None
    assert result.report_reference.media_type == "text/markdown"
    assert result.engineering_package_reference is not None
    assert result.diagram_references

    package = EngineeringPackage.model_validate(result.engineering_package)
    assert "15_hourly_simulation" in package.sections
    assert "16_energy_flow" in package.sections
    assert "21_financial_analysis" in package.sections
    assert "30_bom" in package.sections
    assert "31_boq" not in package.sections

    candidate_id = package.sections["25_candidate_comparison"][0]["candidate_id"]
    trace = package.graph.trace(candidate_id + ":finance")
    assert "evidence:module-datasheet" in trace
    assert "evidence:inverter-datasheet" in trace

    origins = {record.origin for record in result.evidence}
    assert "USER_PROVIDED" in origins

    manifest_artifacts = {
        item.artifact.artifact_id
        for item in result.study_manifest.results
    }
    assert result.engineering_package_reference.artifact_id in manifest_artifacts
    assert result.report_reference.artifact_id in manifest_artifacts
    assert result.diagram_references[0].artifact_id in manifest_artifacts
