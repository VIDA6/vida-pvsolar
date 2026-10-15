from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.graph import KnowledgeGraph, Node
from app.platform.visual_assets import (
    AnnotationGeometry,
    CanonicalVisualReference,
    CanonicalVisualReferenceIndex,
    EngineeringAnnotation,
    VisualAsset,
    VisualAssetIndex,
    VisualTransformation,
)
from app.services import project_delivery_storage, visual_assets


NOW = datetime(2026, 10, 5, 23, 30, tzinfo=timezone.utc)
HASH_A = "a" * 64
HASH_B = "b" * 64


def _ref(reference_id: str, kind: str):
    return CanonicalVisualReference(
        reference_id=reference_id,
        kind=kind,
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
    )


def _references():
    return CanonicalVisualReferenceIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        references=[
            _ref("evidence.site-photo.1", "EVIDENCE"),
            _ref("evidence.review.1", "EVIDENCE"),
            _ref("report.engineering.1", "REPORT"),
            _ref("document.sld.1", "DOCUMENT"),
            _ref("asset.inv.1", "ASSET"),
        ],
    )


def _original(**updates):
    data = dict(
        references=_references(),
        source_reference_id="evidence.site-photo.1",
        asset_type="SITE_PHOTO",
        artifact_class="ENGINEERING",
        mime_type="image/jpeg",
        file_hash=HASH_A,
        evidence_role="ENGINEERING_EVIDENCE",
        width_px=4000,
        height_px=3000,
        engineering_relevance="Original site evidence",
        now=NOW,
    )
    data.update(updates)
    return visual_assets.create_original_visual_asset(**data)


def _safe_transform(**updates):
    data = dict(
        operation="CROP",
        provider="VIDA_NATIVE",
        timestamp=NOW,
        parent_asset_id=_original().asset_id,
        generative=False,
        destructive=False,
        parameters={"crop": "bounded"},
    )
    data.update(updates)
    return VisualTransformation(**data)


def test_original_engineering_evidence_uses_canonical_evidence_reference():
    asset = _original()
    assert asset.source_type == "ORIGINAL"
    assert asset.evidence_role == "ENGINEERING_EVIDENCE"
    assert asset.transformation_history == []
    assert asset.parent_asset_id is None

    refs = CanonicalVisualReferenceIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        references=[
            _ref("document.sld.1", "DOCUMENT"),
        ],
    )
    with pytest.raises(
        ValueError,
        match="ENGINEERING_EVIDENCE_REQUIRES_EVIDENCE_REFERENCE",
    ):
        visual_assets.create_original_visual_asset(
            references=refs,
            source_reference_id="document.sld.1",
            asset_type="SITE_PHOTO",
            artifact_class="ENGINEERING",
            mime_type="image/jpeg",
            file_hash=HASH_A,
            evidence_role="ENGINEERING_EVIDENCE",
            now=NOW,
        )


def test_original_visual_asset_accepts_report_approval_references():
    asset = _original(
        report_reference_ids=["report.engineering.1"],
        approved_for_report=True,
    )
    assert asset.report_reference_ids == ["report.engineering.1"]
    assert asset.approved_for_report is True


def test_original_visual_asset_cannot_claim_transform_lineage():
    original = _original()
    with pytest.raises(
        ValidationError,
        match="ORIGINAL_VISUAL_ASSET_CANNOT_HAVE_TRANSFORM_HISTORY",
    ):
        VisualAsset(
            **{
                **original.model_dump(mode="python"),
                "parent_asset_id": "visual.parent",
                "transformation_history": [_safe_transform()],
            }
        )


def test_derived_visual_asset_requires_known_parent_original_and_history():
    original = _original()
    transform = VisualTransformation(
        operation="CROP",
        provider="VIDA_NATIVE",
        timestamp=NOW,
        parent_asset_id=original.asset_id,
    )
    derived = visual_assets.derive_visual_asset(
        parent=original,
        original=original,
        references=_references(),
        transformation=transform,
        source_reference_id="evidence.site-photo.1",
        asset_type="SITE_PHOTO",
        artifact_class="ENGINEERING",
        source_type="DERIVED",
        mime_type="image/jpeg",
        file_hash=HASH_B,
        evidence_role="ENGINEERING_EVIDENCE",
        now=NOW,
    )
    assert derived.parent_asset_id == original.asset_id
    assert derived.original_asset_id == original.asset_id
    assert derived.transformation_history[-1].operation == "CROP"


@pytest.mark.parametrize("operation", ["BACKGROUND", "COMPOSITION"])
def test_engineering_evidence_rejects_compositional_change(operation):
    original = _original()
    transform = VisualTransformation(
        operation=operation,
        provider="ADOBE_CONNECTOR",
        timestamp=NOW,
        parent_asset_id=original.asset_id,
    )
    with pytest.raises(
        ValidationError,
        match="ENGINEERING_EVIDENCE_TRANSFORMATION_FORBIDDEN",
    ):
        visual_assets.derive_visual_asset(
            parent=original,
            original=original,
            references=_references(),
            transformation=transform,
            source_reference_id="evidence.site-photo.1",
            asset_type="SITE_PHOTO",
            artifact_class="ENGINEERING",
            source_type="DERIVED",
            mime_type="image/jpeg",
            file_hash=HASH_B,
            evidence_role="ENGINEERING_EVIDENCE",
            now=NOW,
        )


def test_engineering_evidence_rejects_generative_transformation():
    original = _original()
    transform = VisualTransformation(
        operation="CROP",
        provider="ADOBE_CONNECTOR",
        timestamp=NOW,
        parent_asset_id=original.asset_id,
        generative=True,
    )
    with pytest.raises(
        ValidationError,
        match="ENGINEERING_EVIDENCE_TRANSFORMATION_FORBIDDEN",
    ):
        visual_assets.derive_visual_asset(
            parent=original,
            original=original,
            references=_references(),
            transformation=transform,
            source_reference_id="evidence.site-photo.1",
            asset_type="SITE_PHOTO",
            artifact_class="ENGINEERING",
            source_type="DERIVED",
            mime_type="image/jpeg",
            file_hash=HASH_B,
            evidence_role="ENGINEERING_EVIDENCE",
            now=NOW,
        )


def test_presentation_art_is_distinct_from_engineering_evidence():
    original = _original()
    transform = VisualTransformation(
        operation="COMPOSITION",
        provider="ADOBE_CONNECTOR",
        timestamp=NOW,
        parent_asset_id=original.asset_id,
    )
    cover = visual_assets.derive_visual_asset(
        parent=original,
        original=original,
        references=_references(),
        transformation=transform,
        source_reference_id="evidence.site-photo.1",
        asset_type="REPORT_COVER",
        artifact_class="MARKETING",
        source_type="PRESENTATION_ONLY",
        mime_type="image/png",
        file_hash=HASH_B,
        evidence_role="PRESENTATION_ART",
        report_reference_ids=["report.engineering.1"],
        approved_for_report=True,
        now=NOW,
    )
    assert cover.evidence_role == "PRESENTATION_ART"
    assert cover.approved_for_report is True

    with pytest.raises(ValidationError):
        VisualAsset(
            **{
                **cover.model_dump(mode="python"),
                "artifact_class": "ENGINEERING",
            }
        )


def test_report_approval_requires_canonical_report_reference():
    original = _original()
    transform = VisualTransformation(
        operation="RESIZE",
        provider="VIDA_NATIVE",
        timestamp=NOW,
        parent_asset_id=original.asset_id,
    )

    with pytest.raises(ValueError, match="CANONICAL_VISUAL_REFERENCE_KIND_MISMATCH"):
        visual_assets.derive_visual_asset(
            parent=original,
            original=original,
            references=_references(),
            transformation=transform,
            source_reference_id="evidence.site-photo.1",
            asset_type="REPORT_COVER",
            artifact_class="MARKETING",
            source_type="DERIVED",
            mime_type="image/png",
            file_hash=HASH_B,
            evidence_role="PRESENTATION_ART",
            report_reference_ids=["document.sld.1"],
            approved_for_report=True,
            now=NOW,
        )


def test_visual_asset_index_rejects_unknown_lineage():
    original = _original()
    transform = VisualTransformation(
        operation="CROP",
        provider="VIDA_NATIVE",
        timestamp=NOW,
        parent_asset_id="visual.missing",
    )
    derived = VisualAsset(
        asset_id="visual.derived.missing",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        asset_type="SITE_PHOTO",
        artifact_class="ENGINEERING",
        source_type="DERIVED",
        source_reference_id="evidence.site-photo.1",
        mime_type="image/jpeg",
        file_hash=HASH_B,
        created_at=NOW,
        original_asset_id=original.asset_id,
        parent_asset_id="visual.missing",
        transformation_history=[transform],
        evidence_role="ENGINEERING_VISUALIZATION",
    )
    with pytest.raises(ValidationError, match="UNKNOWN_VISUAL_PARENT_ASSET"):
        VisualAssetIndex(
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            assets=[original, derived],
        )


def test_annotation_requires_known_visual_asset_and_canonical_reference():
    original = _original()
    index = VisualAssetIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        assets=[original],
    )
    annotation = EngineeringAnnotation(
        annotation_id="annotation.inv.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        asset_id=original.asset_id,
        type="EQUIPMENT_ID",
        geometry=AnnotationGeometry(
            coordinate_space="NORMALIZED_IMAGE",
            points=[(0.25, 0.5)],
            reference_id="asset.inv.1",
        ),
        label="INV-01",
        equipment_id="asset.inv.1",
        created_at=NOW,
        source_reference_id="evidence.review.1",
    )
    visual_assets.validate_annotation(
        annotation,
        assets=index,
        references=_references(),
    )

    missing = annotation.model_copy(update={"asset_id": "visual.missing"})
    with pytest.raises(ValueError, match="VISUAL_ANNOTATION_UNKNOWN_ASSET"):
        visual_assets.validate_annotation(
            missing,
            assets=index,
            references=_references(),
        )


def test_visual_asset_semantic_hash_is_deterministic():
    original = _original()
    left = original.model_copy(
        update={
            "report_reference_ids": ["report.engineering.1"],
            "approved_for_report": True,
        }
    )
    right = VisualAsset(
        **{
            **left.model_dump(mode="python"),
            "report_reference_ids": list(reversed(left.report_reference_ids)),
        }
    )
    assert left.semantic_payload() == right.semantic_payload()
    assert left.semantic_hash() == right.semantic_hash()


def test_visual_asset_persistence_is_immutable_and_tenant_scoped(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _original()
    assert project_delivery_storage.save_visual_asset_revision(
        db,
        first,
        actor_id="engineer.1",
    ) == first
    assert project_delivery_storage.save_visual_asset_revision(
        db,
        first,
        actor_id="engineer.1",
    ) == first

    second = VisualAsset(
        **{
            **first.model_dump(mode="python"),
            "revision": 2,
            "supersedes_revision": 1,
            "engineering_relevance": "Reviewed original evidence",
        }
    )
    project_delivery_storage.save_visual_asset_revision(
        db,
        second,
        actor_id="reviewer.1",
    )

    history = project_delivery_storage.list_visual_asset_revisions(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        asset_id=first.asset_id,
    )
    assert [item.revision for item in history] == [1, 2]
    assert history[0].engineering_relevance == "Original site evidence"
    assert history[1].engineering_relevance == "Reviewed original evidence"

    audit = project_delivery_storage.list_visual_asset_audit_events(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        asset_id=first.asset_id,
    )
    assert [item.revision for item in audit] == [1, 2]
    assert audit[1].semantic_hash == second.semantic_hash()

    assert project_delivery_storage.get_visual_asset_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        asset_id=first.asset_id,
        revision=1,
    ) is None

    conflict = first.model_copy(update={"engineering_relevance": "conflict"})
    with pytest.raises(ValueError, match="VISUAL_ASSET_REVISION_CONFLICT"):
        project_delivery_storage.save_visual_asset_revision(
            db,
            conflict,
            actor_id="engineer.2",
        )


def test_visual_asset_revision_cannot_replace_file_bytes(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _original()
    project_delivery_storage.save_visual_asset_revision(
        db,
        first,
        actor_id="engineer.1",
    )

    replaced = VisualAsset(
        **{
            **first.model_dump(mode="python"),
            "revision": 2,
            "supersedes_revision": 1,
            "file_hash": HASH_B,
        }
    )
    with pytest.raises(
        ValueError,
        match="VISUAL_ASSET_REVISION_CANNOT_REPLACE_FILE_BYTES",
    ):
        project_delivery_storage.save_visual_asset_revision(
            db,
            replaced,
            actor_id="engineer.2",
        )


def test_visual_asset_integrates_with_existing_knowledge_graph():
    asset = _original()
    graph = visual_assets.integrate_visual_asset_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        asset=asset,
        references=_references(),
    )

    nodes = {node.node_id: node for node in graph.nodes}
    assert nodes[asset.asset_id].type == "VISUAL_ASSET"
    assert nodes[asset.asset_id].revision == asset.revision
    assert nodes[asset.asset_id].input_hash == asset.semantic_hash()
    assert nodes["evidence.site-photo.1"].type == "EVIDENCE"

    edges = {
        (edge.source, edge.target, edge.relation)
        for edge in graph.edges
    }
    assert (
        asset.asset_id,
        "evidence.site-photo.1",
        "DEPENDS_ON",
    ) in edges


def test_visual_asset_report_dependency_direction_and_stale_propagation():
    asset = _original().model_copy(
        update={
            "report_reference_ids": ["report.engineering.1"],
            "approved_for_report": True,
        }
    )
    graph = visual_assets.integrate_visual_asset_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        asset=asset,
        references=_references(),
    )

    edges = {
        (edge.source, edge.target, edge.relation)
        for edge in graph.edges
    }
    assert (
        asset.asset_id,
        "evidence.site-photo.1",
        "DEPENDS_ON",
    ) in edges
    assert (
        "report.engineering.1",
        asset.asset_id,
        "DEPENDS_ON",
    ) in edges
    assert (
        asset.asset_id,
        "report.engineering.1",
        "DEPENDS_ON",
    ) not in edges

    impact = graph.impact(["evidence.site-photo.1"])
    assert asset.asset_id in impact["stale_results"]
    assert "report.engineering.1" in impact["stale_results"]


def test_derived_presentation_asset_keeps_lineage_without_becoming_evidence():
    original = _original()
    transform = VisualTransformation(
        operation="COMPOSITION",
        provider="ADOBE_CONNECTOR",
        timestamp=NOW,
        parent_asset_id=original.asset_id,
    )
    cover = visual_assets.derive_visual_asset(
        parent=original,
        original=original,
        references=_references(),
        transformation=transform,
        source_reference_id="evidence.site-photo.1",
        asset_type="REPORT_COVER",
        artifact_class="MARKETING",
        source_type="PRESENTATION_ONLY",
        mime_type="image/png",
        file_hash=HASH_B,
        evidence_role="PRESENTATION_ART",
        report_reference_ids=["report.engineering.1"],
        approved_for_report=True,
        now=NOW,
    )
    index = VisualAssetIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        assets=[original],
    )
    graph = visual_assets.integrate_visual_asset_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        asset=cover,
        references=_references(),
        asset_index=index,
    )

    nodes = {node.node_id: node for node in graph.nodes}
    assert nodes[cover.asset_id].type == "VISUAL_ASSET"
    assert nodes[original.asset_id].type == "VISUAL_ASSET"
    assert nodes["evidence.site-photo.1"].type == "EVIDENCE"

    edges = {
        (edge.source, edge.target, edge.relation)
        for edge in graph.edges
    }
    assert (cover.asset_id, original.asset_id, "DEPENDS_ON") in edges
    assert (
        "report.engineering.1",
        cover.asset_id,
        "DEPENDS_ON",
    ) in edges
    assert cover.evidence_role == "PRESENTATION_ART"


def test_visual_annotation_integrates_with_existing_graph_and_stales_from_asset():
    original = _original()
    assets = VisualAssetIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        assets=[original],
    )
    annotation = EngineeringAnnotation(
        annotation_id="annotation.inv.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        asset_id=original.asset_id,
        type="EQUIPMENT_ID",
        geometry=AnnotationGeometry(
            coordinate_space="NORMALIZED_IMAGE",
            points=[(0.25, 0.5)],
            reference_id="asset.inv.1",
        ),
        label="INV-01",
        equipment_id="asset.inv.1",
        created_at=NOW,
        source_reference_id="evidence.review.1",
    )
    graph = visual_assets.integrate_annotation_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        annotation=annotation,
        assets=assets,
        references=_references(),
    )

    nodes = {node.node_id: node for node in graph.nodes}
    assert nodes[annotation.annotation_id].type == "VISUAL_ANNOTATION"
    assert nodes[original.asset_id].type == "VISUAL_ASSET"
    assert nodes["asset.inv.1"].type == "ASSET"
    assert nodes["evidence.review.1"].type == "EVIDENCE"

    impact = graph.impact([original.asset_id])
    assert annotation.annotation_id in impact["stale_results"]

    traced = graph.trace(annotation.annotation_id)
    assert annotation.annotation_id in traced
    assert original.asset_id in traced
    assert "asset.inv.1" in traced
    assert "evidence.review.1" in traced


def test_visual_graph_reuses_matching_nodes_and_rejects_conflicts():
    asset = _original()
    graph = KnowledgeGraph(
        nodes=[
            Node(
                node_id="evidence.site-photo.1",
                type="EVIDENCE",
                revision=1,
            )
        ],
        edges=[],
    )
    integrated = visual_assets.integrate_visual_asset_with_knowledge_graph(
        graph,
        asset=asset,
        references=_references(),
    )
    assert [
        node.node_id for node in integrated.nodes
    ].count("evidence.site-photo.1") == 1

    conflict = KnowledgeGraph(
        nodes=[
            Node(
                node_id=asset.asset_id,
                type="VISUAL_ASSET",
                revision=asset.revision,
                input_hash="0" * 64,
            )
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="VISUAL_GRAPH_NODE_CONFLICT"):
        visual_assets.integrate_visual_asset_with_knowledge_graph(
            conflict,
            asset=asset,
            references=_references(),
        )


def test_visual_graph_rejects_report_source_cycle():
    refs = CanonicalVisualReferenceIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        references=[
            _ref("report.engineering.1", "REPORT"),
        ],
    )
    asset = visual_assets.create_original_visual_asset(
        references=refs,
        source_reference_id="report.engineering.1",
        asset_type="REPORT_COVER",
        artifact_class="MARKETING",
        mime_type="image/png",
        file_hash=HASH_A,
        evidence_role="PRESENTATION_ART",
        now=NOW,
    ).model_copy(
        update={
            "report_reference_ids": ["report.engineering.1"],
            "approved_for_report": True,
        }
    )

    with pytest.raises(ValueError, match="VISUAL_GRAPH_REPORT_SOURCE_CYCLE"):
        visual_assets.integrate_visual_asset_with_knowledge_graph(
            KnowledgeGraph(nodes=[], edges=[]),
            asset=asset,
            references=refs,
        )
