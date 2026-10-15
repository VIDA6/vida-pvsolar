from __future__ import annotations

from datetime import datetime, timezone
import math

import pytest
from pydantic import ValidationError

from app.adapters import dxf_ezdxf
from app.platform.cad import (
    CADCoordinateSystem,
    CADDocument,
    CADLayer,
    CADLine,
    CADPoint,
    CADPolygon,
    CADText,
    CADTitleBlock,
    CanonicalCADReference,
    CanonicalCADReferenceIndex,
    default_layer_registry,
)
from app.platform.lifecycle_records import ControlledDocument
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.services import cad, cad_preview, cad_validation, project_delivery_storage


NOW = datetime(2026, 10, 5, 22, 30, tzinfo=timezone.utc)


def _controlled_document(*, revision="A", status="DRAFT", document_type="DRAWING"):
    return ControlledDocument(
        document_id="drawing.pv.001",
        document_type=document_type,
        title="PV Layout",
        discipline="PV",
        revision=revision,
        status=status,
        source="engineering",
        evidence_ids=["file.drawing.pv.001"] if status == "ISSUED" else [],
    )


def _ref(reference_id: str, kind: str):
    return CanonicalCADReference(
        reference_id=reference_id,
        kind=kind,
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        study_id="study.1",
    )


def _references() -> CanonicalCADReferenceIndex:
    return CanonicalCADReferenceIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        study_id="study.1",
        references=[
            _ref("drawing.pv.001", "DOCUMENT"),
            _ref("site.1", "SITE"),
            _ref("topology.pv.1", "TOPOLOGY"),
            _ref("asset.cable.dc.1", "ASSET"),
            _ref("asset.inv.1", "ASSET"),
            _ref("calc.layout.1", "CALCULATION"),
        ],
    )


def _entities():
    return [
        CADPolygon(
            entity_id="site.boundary.1",
            layer="VIDA-SITE-BOUNDARY",
            engineering_role="SITE_BOUNDARY",
            engineering_reference_id="site.1",
            points=[
                CADPoint(x=0, y=0),
                CADPoint(x=20, y=0),
                CADPoint(x=20, y=10),
                CADPoint(x=0, y=10),
            ],
        ),
        CADLine(
            entity_id="cable.dc.1",
            layer="VIDA-ELEC-DC-CABLE",
            engineering_role="DC_CABLE",
            engineering_reference_id="asset.cable.dc.1",
            start=CADPoint(x=1, y=1),
            end=CADPoint(x=10, y=1),
        ),
        CADText(
            entity_id="label.1",
            layer="VIDA-ANNOTATION",
            engineering_role="ANNOTATION",
            insert=CADPoint(x=2, y=2),
            text="INV-01",
            height=0.25,
        ),
    ]


def _cad_document(*, controlled_document=None):
    controlled_document = controlled_document or _controlled_document()
    return cad.create_cad_document(
        controlled_document=controlled_document,
        references=_references(),
        coordinate_system=CADCoordinateSystem(
            kind="LOCAL_METRIC",
            drawing_unit="M",
            source_reference_id="site.1",
        ),
        layers=default_layer_registry(),
        entities=_entities(),
        title_block=CADTitleBlock(
            drawing_number="PV-001",
            drawing_title="PV Layout",
            units="M",
            scale="1:100",
        ),
        source_reference_ids=["topology.pv.1", "calc.layout.1"],
        study_id="study.1",
        now=NOW,
    )


def test_cad_reuses_controlled_document_and_canonical_context():
    document = _cad_document()
    assert document.tenant_id == "tenant.a"
    assert document.project_id == "project.1"
    assert document.site_id == "site.1"
    assert document.study_id == "study.1"
    assert document.controlled_document_id == "drawing.pv.001"
    assert document.controlled_document_revision == "A"
    assert document.revision == 1


def test_engineering_entity_requires_canonical_reference():
    with pytest.raises(
        ValidationError,
        match="ENGINEERING_CAD_ENTITY_REQUIRES_REFERENCE",
    ):
        CADLine(
            entity_id="bad.line",
            layer="VIDA-ELEC-DC-CABLE",
            engineering_role="DC_CABLE",
            start=CADPoint(x=0, y=0),
            end=CADPoint(x=1, y=1),
        )


def test_unknown_engineering_reference_fails_closed():
    entities = _entities()
    entities[1] = CADLine(
        entity_id="cable.dc.1",
        layer="VIDA-ELEC-DC-CABLE",
        engineering_role="DC_CABLE",
        engineering_reference_id="asset.missing",
        start=CADPoint(x=1, y=1),
        end=CADPoint(x=10, y=1),
    )
    with pytest.raises(ValueError, match="UNKNOWN_CANONICAL_CAD_REFERENCE"):
        cad.create_cad_document(
            controlled_document=_controlled_document(),
            references=_references(),
            coordinate_system=CADCoordinateSystem(
                kind="LOCAL_METRIC",
                drawing_unit="M",
            ),
            layers=default_layer_registry(),
            entities=entities,
            source_reference_ids=["topology.pv.1"],
            now=NOW,
        )


def test_nonfinite_zero_length_and_crs_constraints_are_fail_closed():
    with pytest.raises(ValidationError):
        CADPoint(x=math.nan, y=0)
    with pytest.raises(ValidationError, match="ZERO_LENGTH_LINE"):
        CADLine(
            entity_id="bad.zero",
            layer="VIDA-ANNOTATION",
            start=CADPoint(x=1, y=1),
            end=CADPoint(x=1, y=1),
        )
    with pytest.raises(ValidationError, match="EPSG"):
        CADCoordinateSystem(kind="EPSG", drawing_unit="M")


def test_cad_does_not_duplicate_document_lifecycle_state():
    data = _cad_document().model_dump(mode="python")
    data["status"] = "ISSUED"
    data["approved_by"] = "human.1"
    with pytest.raises(ValidationError):
        CADDocument(**data)


def test_issued_controlled_document_requires_title_block():
    issued = _controlled_document(status="ISSUED")
    with pytest.raises(ValueError, match="ISSUED_CAD_REQUIRES_TITLE_BLOCK"):
        cad.create_cad_document(
            controlled_document=issued,
            references=_references(),
            coordinate_system=CADCoordinateSystem(
                kind="LOCAL_METRIC",
                drawing_unit="M",
            ),
            layers=default_layer_registry(),
            entities=_entities(),
            title_block=None,
            source_reference_ids=["topology.pv.1"],
            now=NOW,
        )


def test_titleblock_units_must_match_drawing_units():
    with pytest.raises(ValidationError, match="CAD_TITLEBLOCK_UNIT_MISMATCH"):
        CADDocument(
            **{
                **_cad_document().model_dump(mode="python"),
                "title_block": CADTitleBlock(
                    drawing_number="PV-001",
                    drawing_title="PV Layout",
                    units="MM",
                ),
            }
        )


def test_cad_hashes_are_deterministic_across_ordering():
    left = _cad_document()
    right = CADDocument(
        **{
            **left.model_dump(mode="python"),
            "layers": list(reversed(left.layers)),
            "entities": list(reversed(left.entities)),
            "source_reference_ids": list(reversed(left.source_reference_ids)),
        }
    )
    assert left.geometry_hash() == right.geometry_hash()
    assert left.semantic_hash() == right.semantic_hash()


def test_semantic_diff_uses_stable_entity_ids():
    before = _cad_document()
    changed_entities = _entities()
    changed_entities[1] = CADLine(
        entity_id="cable.dc.1",
        layer="VIDA-ELEC-DC-CABLE",
        engineering_role="DC_CABLE",
        engineering_reference_id="asset.cable.dc.1",
        start=CADPoint(x=1, y=1),
        end=CADPoint(x=12, y=1),
    )
    after = cad.revise_cad_document(
        before,
        controlled_document=_controlled_document(revision="B"),
        references=_references(),
        entities=changed_entities,
        now=NOW,
    )
    diff = cad.compare_semantic_revisions(before, after)
    assert diff["changed_entity_ids"] == ["cable.dc.1"]
    assert diff["same_geometry_hash"] is False


def test_svg_preview_is_script_free_and_contains_stable_ids():
    svg = cad_preview.render_svg_preview(_cad_document())
    assert "<script" not in svg.lower()
    assert "site.boundary.1" in svg
    assert "cable.dc.1" in svg


def test_independent_validation_reports_hashes():
    result = cad_validation.validate_cad_document(_cad_document())
    assert result["valid"] is True
    assert len(result["geometry_hash"]) == 64
    assert len(result["semantic_hash"]) == 64
    assert result["engineering_validation"].startswith("SEPARATE_")


def test_dxf_adapter_is_optional_and_never_claims_native_dwg():
    status = dxf_ezdxf.dxf_adapter_status()
    assert status["native_dwg_support"] is False
    assert status["autocad_desktop_required_for_native_dwg"] is True

    if not status["dependency_installed"]:
        with pytest.raises(
            RuntimeError,
            match="DXF_ADAPTER_DEPENDENCY_NOT_INSTALLED",
        ):
            dxf_ezdxf.export_dxf(_cad_document())
    else:
        roundtrip = dxf_ezdxf.roundtrip_identity(_cad_document())
        assert roundtrip["entity_count_match"] is True
        assert roundtrip["entity_ids_match"] is True
        assert roundtrip["native_dwg_support"] is False


def test_cad_revision_persistence_is_immutable_and_tenant_scoped(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _cad_document()
    assert project_delivery_storage.save_cad_revision(
        db,
        first,
        actor_id="designer.1",
    ) == first
    assert project_delivery_storage.save_cad_revision(
        db,
        first,
        actor_id="designer.1",
    ) == first

    changed_entities = _entities()
    changed_entities[1] = CADLine(
        entity_id="cable.dc.1",
        layer="VIDA-ELEC-DC-CABLE",
        engineering_role="DC_CABLE",
        engineering_reference_id="asset.cable.dc.1",
        start=CADPoint(x=1, y=1),
        end=CADPoint(x=14, y=1),
    )
    second = cad.revise_cad_document(
        first,
        controlled_document=_controlled_document(revision="B"),
        references=_references(),
        entities=changed_entities,
        now=NOW,
    )
    project_delivery_storage.save_cad_revision(
        db,
        second,
        actor_id="designer.2",
    )

    history = project_delivery_storage.list_cad_revisions(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        cad_document_id=first.cad_document_id,
    )
    assert [item.revision for item in history] == [1, 2]
    assert history[0].controlled_document_revision == "A"
    assert history[1].controlled_document_revision == "B"

    audit = project_delivery_storage.list_cad_audit_events(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        cad_document_id=first.cad_document_id,
    )
    assert [item.revision for item in audit] == [1, 2]
    assert audit[0].geometry_hash == first.geometry_hash()
    assert audit[1].semantic_hash == second.semantic_hash()

    assert project_delivery_storage.get_cad_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        cad_document_id=first.cad_document_id,
        revision=1,
    ) is None

    conflict = first.model_copy(
        update={"source_reference_ids": ["calc.layout.1"]}
    )
    with pytest.raises(ValueError, match="CAD_REVISION_CONFLICT"):
        project_delivery_storage.save_cad_revision(
            db,
            conflict,
            actor_id="designer.3",
        )


def test_cad_persistence_rejects_context_mutation(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _cad_document()
    project_delivery_storage.save_cad_revision(
        db,
        first,
        actor_id="designer.1",
    )

    changed = first.model_copy(
        update={
            "revision": 2,
            "supersedes_revision": 1,
            "site_id": "site.other",
        }
    )
    with pytest.raises(ValueError, match="CAD_CANONICAL_CONTEXT_IMMUTABLE"):
        project_delivery_storage.save_cad_revision(
            db,
            changed,
            actor_id="designer.2",
        )


def test_cad_integrates_with_existing_knowledge_graph():
    document = _cad_document()
    graph = cad.integrate_cad_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        document=document,
        controlled_document=_controlled_document(),
        references=_references(),
    )

    nodes = {node.node_id: node for node in graph.nodes}
    assert nodes[document.cad_document_id].type == "CAD_DOCUMENT"
    assert nodes[document.cad_document_id].revision == 1
    assert nodes[document.cad_document_id].input_hash == document.semantic_hash()
    assert nodes["drawing.pv.001"].type == "DOCUMENT"
    assert nodes["site.1"].type == "SITE"
    assert nodes["topology.pv.1"].type == "TOPOLOGY"
    assert nodes["asset.cable.dc.1"].type == "ASSET"
    assert nodes["calc.layout.1"].type == "CALCULATION"

    edges = {(edge.source, edge.target, edge.relation) for edge in graph.edges}
    assert (
        document.cad_document_id,
        "drawing.pv.001",
        "DEPENDS_ON",
    ) in edges
    assert (
        document.cad_document_id,
        "topology.pv.1",
        "DEPENDS_ON",
    ) in edges
    assert (
        document.cad_document_id,
        "asset.cable.dc.1",
        "DEPENDS_ON",
    ) in edges


def test_canonical_source_change_stales_cad_and_downstream_report():
    document = _cad_document()
    integrated = cad.integrate_cad_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        document=document,
        controlled_document=_controlled_document(),
        references=_references(),
    )
    graph = KnowledgeGraph(
        nodes=[
            *integrated.nodes,
            Node(node_id="report.cad-package", type="REPORT", revision=1),
        ],
        edges=[
            *integrated.edges,
            Edge(
                source="report.cad-package",
                target=document.cad_document_id,
                relation="DEPENDS_ON",
            ),
        ],
    )

    impact = graph.impact(["calc.layout.1"])
    assert document.cad_document_id in impact["stale_results"]
    assert "report.cad-package" in impact["stale_results"]

    original = {node.node_id: node for node in graph.nodes}
    assert original[document.cad_document_id].stale is False

    impacted = {node["node_id"]: node for node in impact["graph"]["nodes"]}
    assert impacted[document.cad_document_id]["stale"] is True
    assert impacted["report.cad-package"]["stale"] is True


def test_cad_graph_trace_reaches_document_and_engineering_references():
    document = _cad_document()
    graph = cad.integrate_cad_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        document=document,
        controlled_document=_controlled_document(),
        references=_references(),
    )
    traced = graph.trace(document.cad_document_id)
    assert document.cad_document_id in traced
    assert "drawing.pv.001" in traced
    assert "site.1" in traced
    assert "topology.pv.1" in traced
    assert "asset.cable.dc.1" in traced
    assert "calc.layout.1" in traced


def test_cad_graph_reuses_matching_reference_nodes_without_duplication():
    document = _cad_document()
    graph = KnowledgeGraph(
        nodes=[
            Node(node_id="site.1", type="SITE", revision=1),
            Node(node_id="calc.layout.1", type="CALCULATION", revision=1),
        ],
        edges=[],
    )
    integrated = cad.integrate_cad_with_knowledge_graph(
        graph,
        document=document,
        controlled_document=_controlled_document(),
        references=_references(),
    )
    assert [node.node_id for node in integrated.nodes].count("site.1") == 1
    assert [node.node_id for node in integrated.nodes].count("calc.layout.1") == 1


def test_cad_graph_rejects_reference_and_cad_conflicts():
    document = _cad_document()

    reference_conflict = KnowledgeGraph(
        nodes=[
            Node(
                node_id="calc.layout.1",
                type="CALCULATION",
                revision=1,
                input_hash="0" * 64,
            )
        ],
        edges=[],
    )
    refs = _references()
    refs = CanonicalCADReferenceIndex(
        **{
            **refs.model_dump(mode="python"),
            "references": [
                (
                    CanonicalCADReference(
                        **{
                            **item.model_dump(mode="python"),
                            "content_hash": "1" * 64,
                        }
                    )
                    if item.reference_id == "calc.layout.1"
                    else item
                )
                for item in refs.references
            ],
        }
    )
    with pytest.raises(ValueError, match="CAD_GRAPH_REFERENCE_HASH_MISMATCH"):
        cad.integrate_cad_with_knowledge_graph(
            reference_conflict,
            document=document,
            controlled_document=_controlled_document(),
            references=refs,
        )

    cad_conflict = KnowledgeGraph(
        nodes=[
            Node(
                node_id=document.cad_document_id,
                type="CAD_DOCUMENT",
                revision=document.revision,
                input_hash="0" * 64,
            )
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="CAD_GRAPH_NODE_CONFLICT"):
        cad.integrate_cad_with_knowledge_graph(
            cad_conflict,
            document=document,
            controlled_document=_controlled_document(),
            references=_references(),
        )
