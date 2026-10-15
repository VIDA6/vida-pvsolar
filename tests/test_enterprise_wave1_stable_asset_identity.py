from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.adapters import dxf_ezdxf
from app.platform.asset_registry import AssetHierarchyReference, CanonicalAssetIndex
from app.platform.cad import (
    CADCircle,
    CADCoordinateSystem,
    CADPoint,
    CanonicalCADReference,
    CanonicalCADReferenceIndex,
    default_layer_registry,
)
from app.platform.digital_twin import (
    CanonicalTwinIndex,
    CanonicalTwinReference,
    DigitalProjectTwin,
    TwinLayerReference,
)
from app.platform.evidence import Evidence
from app.platform.foundations import Connection, Topology, TopologyComponent
from app.platform.graph import KnowledgeGraph
from app.platform.lifecycle_records import AssetRegisterItem, ControlledDocument
from app.platform.package import EngineeringPackage, traceable_boq
from app.platform.visual_assets import (
    CanonicalVisualReference,
    CanonicalVisualReferenceIndex,
    VisualAssetIndex,
    VisualTransformation,
)
from app.services import asset_registry, cad, digital_twin, visual_assets
from app.services.diagram import diagram_from_topology
from app.services.electrical_analysis import build_electrical_schedule
from app.services.report_studio import build_engineering_report


NOW = datetime(2026, 10, 6, 10, 0, tzinfo=timezone.utc)
TENANT = "tenant.enterprise"
PROJECT = "project.enterprise"
SITE = "site.enterprise"
STUDY = "study.enterprise"
ASSET_ID = "INV-03"


def _asset_hash(asset: AssetRegisterItem) -> str:
    payload = json.dumps(
        asset.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _canonical_assets() -> CanonicalAssetIndex:
    return CanonicalAssetIndex(
        tenant_id=TENANT,
        project_id=PROJECT,
        site_id=SITE,
        assets=[
            AssetRegisterItem(
                asset_id="SYS-AC",
                tag="SYS-AC",
                asset_type="AC_SYSTEM",
                baseline_id="baseline.enterprise.r1",
                status="DESIGN",
            ),
            AssetRegisterItem(
                asset_id=ASSET_ID,
                tag=ASSET_ID,
                asset_type="INVERTER",
                equipment_model_id="INV-MODEL-A",
                datasheet_revision="A",
                baseline_id="baseline.enterprise.r1",
                location="PV Field A",
                status="DESIGN",
            ),
        ],
    )


def _twin_and_index() -> tuple[DigitalProjectTwin, CanonicalTwinIndex]:
    inverter = _canonical_assets().require(ASSET_ID)
    index = CanonicalTwinIndex(
        tenant_id=TENANT,
        project_id=PROJECT,
        site_id=SITE,
        study_id=STUDY,
        references=[
            CanonicalTwinReference(
                reference_id=PROJECT,
                kind="PROJECT",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                study_id=STUDY,
            ),
            CanonicalTwinReference(
                reference_id=SITE,
                kind="SITE",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                study_id=STUDY,
            ),
            CanonicalTwinReference(
                reference_id=STUDY,
                kind="STUDY",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                study_id=STUDY,
            ),
            CanonicalTwinReference(
                reference_id=ASSET_ID,
                kind="ASSET",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                study_id=STUDY,
                revision=1,
                content_hash=_asset_hash(inverter),
            ),
        ],
    )
    twin = DigitalProjectTwin(
        twin_id="digital-twin.enterprise",
        tenant_id=TENANT,
        project_id=PROJECT,
        site_id=SITE,
        study_id=STUDY,
        activation_id="activation.enterprise",
        revision=1,
        lifecycle_state="DESIGN",
        layers=[
            TwinLayerReference(
                layer="ASSETS",
                reference_ids=[ASSET_ID],
            )
        ],
        created_at=NOW,
        updated_at=NOW,
    )
    digital_twin.validate_twin_references(twin, index)
    return twin, index


def _registry(twin: DigitalProjectTwin):
    return asset_registry.create_asset_registry(
        twin=twin,
        canonical_assets=_canonical_assets(),
        assets=[
            AssetHierarchyReference(
                asset_id="SYS-AC",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                hierarchy_level="SYSTEM",
            ),
            AssetHierarchyReference(
                asset_id=ASSET_ID,
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                hierarchy_level="EQUIPMENT",
                parent_asset_id="SYS-AC",
                drawing_reference="drawing.enterprise.sld",
                document_references=["datasheet.inv03.A"],
            ),
        ],
        now=NOW,
    )


def _topology() -> Topology:
    return Topology(
        components=[
            TopologyComponent(
                instance_id="PV-MODULE-BANK-01",
                kind="MODULE",
                quantity=24,
                power_kw=13.2,
            ),
            TopologyComponent(
                instance_id=ASSET_ID,
                kind="INVERTER",
                catalog_id="INV-MODEL-A",
                catalog_revision=1,
                quantity=1,
                power_kw=10.0,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="CAB-AC-03",
                kind="CABLE",
                quantity=1,
                length_m=18.0,
            ),
            TopologyComponent(
                instance_id="TR-01",
                kind="TRANSFORMER",
                quantity=1,
                power_kw=630.0,
            ),
            TopologyComponent(
                instance_id="BESS-01",
                kind="BATTERY",
                quantity=1,
                power_kw=5.0,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="PCS-01",
                kind="PCS",
                quantity=1,
                power_kw=5.0,
                voltage_v=400.0,
            ),
        ],
        connections=[
            Connection(
                from_id="PV-MODULE-BANK-01",
                to_id=ASSET_ID,
                circuit="DC",
            ),
            Connection(
                from_id=ASSET_ID,
                to_id="CAB-AC-03",
                circuit="LV_AC",
            ),
            Connection(
                from_id="CAB-AC-03",
                to_id="TR-01",
                circuit="LV_AC",
            ),
            Connection(
                from_id="BESS-01",
                to_id="PCS-01",
                circuit="DC",
            ),
            Connection(
                from_id="PCS-01",
                to_id="TR-01",
                circuit="LV_AC",
            ),
        ],
    )


def _cad_document():
    controlled = ControlledDocument(
        document_id="drawing.enterprise.sld",
        document_type="SLD",
        title="Enterprise PV+BESS SLD",
        discipline="ELECTRICAL",
        revision="A",
        status="DRAFT",
        source="enterprise-wave1-golden",
    )
    references = CanonicalCADReferenceIndex(
        tenant_id=TENANT,
        project_id=PROJECT,
        site_id=SITE,
        study_id=STUDY,
        references=[
            CanonicalCADReference(
                reference_id=controlled.document_id,
                kind="DOCUMENT",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                study_id=STUDY,
            ),
            CanonicalCADReference(
                reference_id=ASSET_ID,
                kind="ASSET",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                study_id=STUDY,
            ),
        ],
    )
    document = cad.create_cad_document(
        controlled_document=controlled,
        references=references,
        coordinate_system=CADCoordinateSystem(
            kind="LOCAL_METRIC",
            drawing_unit="M",
        ),
        layers=default_layer_registry(),
        entities=[
            CADCircle(
                entity_id="cad.entity.inv03",
                layer="VIDA-ELEC-INVERTER",
                engineering_role="INVERTER",
                engineering_reference_id=ASSET_ID,
                center=CADPoint(x=10.0, y=5.0),
                radius=0.5,
            )
        ],
        source_reference_ids=[ASSET_ID],
        study_id=STUDY,
        now=NOW,
    )
    return controlled, references, document


def _package(topology: Topology, graph: KnowledgeGraph) -> EngineeringPackage:
    schedule = build_electrical_schedule(topology)
    return EngineeringPackage(
        project_id=PROJECT,
        revision=1,
        software_version="enterprise-wave1-golden",
        generated_at=NOW,
        input_hash="1" * 64,
        normalized_inputs={
            "project_id": PROJECT,
            "study_id": STUDY,
            "stable_asset_id": ASSET_ID,
        },
        status="PARTIAL",
        sections={
            "08_inverter_selection": {
                "asset_id": ASSET_ID,
                "catalog_id": "INV-MODEL-A",
            },
            "12_electrical_schedule": [
                row.model_dump(mode="json")
                for row in schedule.rows
            ],
            "31_traceable_boq": traceable_boq(topology),
        },
        calculation_register=[
            {
                "calculation_id": "calc.enterprise.electrical.schedule",
                "source_reference_ids": [ASSET_ID],
                "method": "CANONICAL_TOPOLOGY_PROJECTION",
            }
        ],
        evidence=[
            Evidence(
                evidence_id="evidence.enterprise.inv03",
                type="USER_INPUT",
                source="synthetic enterprise closure fixture",
                source_reference=ASSET_ID,
                revision=1,
                quality="VERIFIED",
            )
        ],
        graph=graph,
        topology=topology,
        qa=[
            {
                "category": "enterprise_identity",
                "status": "PASS",
                "reference": ASSET_ID,
            }
        ],
        blockers=[],
        limitations=[
            "Synthetic Wave 1 closure fixture; no construction approval.",
        ],
        construction_ready=False,
    )


def test_inv03_stable_identity_survives_enterprise_artifact_chain():
    twin, twin_index = _twin_and_index()
    registry = _registry(twin)
    topology = _topology()

    # Asset Registry and Twin use the same canonical equipment identity.
    assert _canonical_assets().require(ASSET_ID).asset_id == ASSET_ID
    registry_ref = next(item for item in registry.assets if item.asset_id == ASSET_ID)
    assert registry_ref.asset_id == ASSET_ID
    assert ASSET_ID in twin.reference_ids()

    # Electrical/topology result preserves the exact identity.
    schedule = build_electrical_schedule(topology)
    schedule_by_id = {row.instance_id: row for row in schedule.rows}
    assert schedule_by_id[ASSET_ID].kind == "INVERTER"
    assert schedule_by_id[ASSET_ID].catalog_id == "INV-MODEL-A"

    # Diagram may use a local node ID, but must preserve the same engineering identity.
    diagram = diagram_from_topology(
        topology,
        diagram_id="diagram.enterprise.sld",
        source_reference="topology:enterprise-pv-bess",
        title="Enterprise PV+BESS SLD",
    )
    inv_node = next(node for node in diagram.nodes if node.label == ASSET_ID)
    assert inv_node.node_id == f"topology.{ASSET_ID}"
    assert inv_node.engineering_reference == f"TopologyComponent:{ASSET_ID}"
    assert inv_node.metadata["catalog_id"] == "INV-MODEL-A"

    # CAD uses the canonical engineering asset reference, while entity_id remains drawing-local.
    controlled, cad_refs, cad_document = _cad_document()
    cad_entity = cad_document.entities[0]
    assert cad_entity.entity_id == "cad.entity.inv03"
    assert cad_entity.engineering_reference_id == ASSET_ID

    # DXF XDATA round-trip preserves both the local entity ID and canonical engineering reference.
    parsed = dxf_ezdxf.import_dxf(dxf_ezdxf.export_dxf(cad_document))
    imported = next(row for row in parsed["entities"] if row["entity_id"] == "cad.entity.inv03")
    assert imported["engineering_reference_id"] == ASSET_ID

    # Traceable BOQ does not replace equipment identity with an anonymous row.
    boq_rows = {row["instance_id"]: row for row in traceable_boq(topology)}
    assert boq_rows[ASSET_ID] == {
        "instance_id": ASSET_ID,
        "kind": "INVERTER",
        "quantity": 1,
        "unit": "each",
    }

    # Build the canonical graph using existing Twin, Registry and CAD integrations.
    graph = digital_twin.integrate_twin_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        twin=twin,
        index=twin_index,
    )
    graph = asset_registry.integrate_asset_registry_with_knowledge_graph(
        graph,
        registry=registry,
        twin=twin,
        canonical_assets=_canonical_assets(),
    )
    graph = cad.integrate_cad_with_knowledge_graph(
        graph,
        document=cad_document,
        controlled_document=controlled,
        references=cad_refs,
    )

    package = _package(topology, graph)
    report = build_engineering_report(
        package,
        title="Enterprise Wave 1 Stable Asset Identity",
    )

    assert report.metadata.project_id == PROJECT
    assert ASSET_ID in report.source_references

    report_cells = [
        cell
        for section in report.sections
        for table in section.tables
        for row in table.rows
        for cell in row
    ]
    assert ASSET_ID in report_cells

    # Visual lineage is report-linked but remains engineering visualization, not evidence.
    visual_refs = CanonicalVisualReferenceIndex(
        tenant_id=TENANT,
        project_id=PROJECT,
        site_id=SITE,
        references=[
            CanonicalVisualReference(
                reference_id=ASSET_ID,
                kind="ASSET",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
            ),
            CanonicalVisualReference(
                reference_id=cad_document.cad_document_id,
                kind="CAD_DOCUMENT",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
            ),
            CanonicalVisualReference(
                reference_id=report.metadata.report_id,
                kind="REPORT",
                tenant_id=TENANT,
                project_id=PROJECT,
                site_id=SITE,
                revision=report.metadata.revision,
            ),
        ],
    )
    original = visual_assets.create_original_visual_asset(
        references=visual_refs,
        source_reference_id=ASSET_ID,
        asset_type="SLD",
        artifact_class="ENGINEERING",
        mime_type="image/svg+xml",
        file_hash="a" * 64,
        evidence_role="ENGINEERING_VISUALIZATION",
        engineering_relevance="Canonical INV-03 engineering visualization",
        study_id=STUDY,
        now=NOW,
    )
    derived = visual_assets.derive_visual_asset(
        parent=original,
        original=original,
        references=visual_refs,
        transformation=VisualTransformation(
            operation="FORMAT_CONVERSION",
            provider="VIDA_NATIVE",
            timestamp=NOW,
            parent_asset_id=original.asset_id,
        ),
        source_reference_id=cad_document.cad_document_id,
        asset_type="SLD",
        artifact_class="ENGINEERING",
        source_type="DERIVED",
        mime_type="image/png",
        file_hash="b" * 64,
        evidence_role="ENGINEERING_VISUALIZATION",
        report_reference_ids=[report.metadata.report_id],
        approved_for_report=True,
        engineering_relevance="Report visualization derived from canonical CAD",
        now=NOW,
    )

    graph = visual_assets.integrate_visual_asset_with_knowledge_graph(
        graph,
        asset=original,
        references=visual_refs,
    )
    graph = visual_assets.integrate_visual_asset_with_knowledge_graph(
        graph,
        asset=derived,
        references=visual_refs,
        asset_index=VisualAssetIndex(
            tenant_id=TENANT,
            project_id=PROJECT,
            site_id=SITE,
            assets=[original],
        ),
    )

    # Final report trace reaches the same canonical INV-03 through visual/CAD lineage.
    report_trace = graph.trace(report.metadata.report_id)
    assert report.metadata.report_id in report_trace
    assert derived.asset_id in report_trace
    assert original.asset_id in report_trace
    assert cad_document.cad_document_id in report_trace
    assert ASSET_ID in report_trace

    # There is exactly one canonical ASSET node for INV-03 in the graph.
    inv_nodes = [
        node
        for node in graph.nodes
        if node.node_id == ASSET_ID and node.type == "ASSET"
    ]
    assert len(inv_nodes) == 1
