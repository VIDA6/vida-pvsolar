"""Visual asset lineage services over canonical evidence/report references."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from ..platform.graph import Edge, KnowledgeGraph, Node
from ..platform.visual_assets import (
    CanonicalVisualReferenceIndex,
    EngineeringAnnotation,
    VisualAsset,
    VisualAssetIndex,
    VisualTransformation,
)


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def validate_visual_asset(
    asset: VisualAsset,
    *,
    references: CanonicalVisualReferenceIndex,
    asset_index: VisualAssetIndex | None = None,
) -> None:
    if asset.tenant_id != references.tenant_id:
        raise ValueError("VISUAL_ASSET_TENANT_CONTEXT_MISMATCH")
    if asset.project_id != references.project_id:
        raise ValueError("VISUAL_ASSET_PROJECT_CONTEXT_MISMATCH")
    if asset.site_id != references.site_id:
        raise ValueError("VISUAL_ASSET_SITE_CONTEXT_MISMATCH")

    source = references.require(asset.source_reference_id)

    if asset.evidence_role == "ENGINEERING_EVIDENCE" and source.kind != "EVIDENCE":
        raise ValueError("ENGINEERING_EVIDENCE_REQUIRES_EVIDENCE_REFERENCE")

    for report_id in asset.report_reference_ids:
        references.require(report_id, kind="REPORT")

    if asset.source_type != "ORIGINAL":
        if asset_index is None:
            raise ValueError("DERIVED_VISUAL_ASSET_REQUIRES_LINEAGE_INDEX")
        by_id = asset_index.by_id()
        parent = by_id.get(asset.parent_asset_id or "")
        original = by_id.get(asset.original_asset_id or "")
        if parent is None:
            raise ValueError("UNKNOWN_VISUAL_PARENT_ASSET")
        if original is None:
            raise ValueError("UNKNOWN_VISUAL_ORIGINAL_ASSET")
        if original.source_type != "ORIGINAL":
            raise ValueError("VISUAL_ORIGINAL_ASSET_MUST_BE_ORIGINAL")
        if (
            parent.tenant_id != asset.tenant_id
            or parent.project_id != asset.project_id
            or parent.site_id != asset.site_id
        ):
            raise ValueError("VISUAL_PARENT_CONTEXT_MISMATCH")
        if (
            original.tenant_id != asset.tenant_id
            or original.project_id != asset.project_id
            or original.site_id != asset.site_id
        ):
            raise ValueError("VISUAL_ORIGINAL_CONTEXT_MISMATCH")


def create_original_visual_asset(
    *,
    references: CanonicalVisualReferenceIndex,
    source_reference_id: str,
    asset_type: str,
    artifact_class: str,
    mime_type: str,
    file_hash: str,
    evidence_role: str = "NONE",
    width_px: int | None = None,
    height_px: int | None = None,
    dpi: float | None = None,
    color_space: str | None = None,
    engineering_relevance: str | None = None,
    study_id: str | None = None,
    report_reference_ids: list[str] | None = None,
    approved_for_report: bool = False,
    metadata: dict | None = None,
    now: datetime | None = None,
) -> VisualAsset:
    timestamp = now or datetime.now(timezone.utc)
    asset = VisualAsset(
        asset_id=_stable_id(
            "visual",
            references.tenant_id,
            references.project_id,
            references.site_id,
            source_reference_id,
            file_hash,
        ),
        tenant_id=references.tenant_id,
        project_id=references.project_id,
        site_id=references.site_id,
        study_id=study_id,
        asset_type=asset_type,
        artifact_class=artifact_class,
        source_type="ORIGINAL",
        source_reference_id=source_reference_id,
        mime_type=mime_type,
        width_px=width_px,
        height_px=height_px,
        dpi=dpi,
        color_space=color_space,
        file_hash=file_hash,
        created_at=timestamp,
        evidence_role=evidence_role,
        engineering_relevance=engineering_relevance,
        report_reference_ids=list(report_reference_ids or []),
        approved_for_report=approved_for_report,
        metadata=dict(metadata or {}),
    )
    validate_visual_asset(asset, references=references)
    return asset


def derive_visual_asset(
    *,
    parent: VisualAsset,
    original: VisualAsset,
    references: CanonicalVisualReferenceIndex,
    transformation: VisualTransformation,
    source_reference_id: str,
    asset_type: str,
    artifact_class: str,
    source_type: str,
    mime_type: str,
    file_hash: str,
    evidence_role: str,
    report_reference_ids: list[str] | None = None,
    approved_for_report: bool = False,
    width_px: int | None = None,
    height_px: int | None = None,
    dpi: float | None = None,
    color_space: str | None = None,
    engineering_relevance: str | None = None,
    metadata: dict | None = None,
    now: datetime | None = None,
) -> VisualAsset:
    if transformation.parent_asset_id != parent.asset_id:
        raise ValueError("VISUAL_TRANSFORMATION_PARENT_MISMATCH")
    timestamp = now or datetime.now(timezone.utc)
    history = [*parent.transformation_history, transformation]
    asset = VisualAsset(
        asset_id=_stable_id(
            "visual",
            parent.asset_id,
            transformation.operation,
            file_hash,
        ),
        tenant_id=parent.tenant_id,
        project_id=parent.project_id,
        site_id=parent.site_id,
        study_id=parent.study_id,
        asset_type=asset_type,
        artifact_class=artifact_class,
        source_type=source_type,
        source_reference_id=source_reference_id,
        mime_type=mime_type,
        width_px=width_px,
        height_px=height_px,
        dpi=dpi,
        color_space=color_space,
        file_hash=file_hash,
        created_at=timestamp,
        original_asset_id=original.asset_id,
        parent_asset_id=parent.asset_id,
        transformation_history=history,
        evidence_role=evidence_role,
        engineering_relevance=engineering_relevance,
        report_reference_ids=list(report_reference_ids or []),
        approved_for_report=approved_for_report,
        metadata=dict(metadata or {}),
    )
    index = VisualAssetIndex(
        tenant_id=parent.tenant_id,
        project_id=parent.project_id,
        site_id=parent.site_id,
        assets=[original] if parent.asset_id == original.asset_id else [original, parent],
    )
    validate_visual_asset(
        asset,
        references=references,
        asset_index=index,
    )
    return asset


def validate_annotation(
    annotation: EngineeringAnnotation,
    *,
    assets: VisualAssetIndex,
    references: CanonicalVisualReferenceIndex,
) -> None:
    if annotation.tenant_id != assets.tenant_id:
        raise ValueError("VISUAL_ANNOTATION_TENANT_CONTEXT_MISMATCH")
    if annotation.project_id != assets.project_id:
        raise ValueError("VISUAL_ANNOTATION_PROJECT_CONTEXT_MISMATCH")
    if annotation.site_id != assets.site_id:
        raise ValueError("VISUAL_ANNOTATION_SITE_CONTEXT_MISMATCH")
    if annotation.asset_id not in assets.by_id():
        raise ValueError("VISUAL_ANNOTATION_UNKNOWN_ASSET")
    if annotation.source_reference_id is not None:
        references.require(annotation.source_reference_id)
    if annotation.geometry.reference_id is not None:
        references.require(annotation.geometry.reference_id)


_VISUAL_REFERENCE_NODE_TYPE = {
    "EVIDENCE": "EVIDENCE",
    "REPORT": "REPORT",
    "DOCUMENT": "DOCUMENT",
    "DRAWING": "DRAWING",
    "ASSET": "ASSET",
    "SITE": "SITE",
    "STUDY": "STUDY",
    "CAD_DOCUMENT": "CAD_DOCUMENT",
}


def _ensure_reference_node(
    existing_nodes: dict[str, Node],
    new_nodes: list[Node],
    *,
    reference,
) -> None:
    node_type = _VISUAL_REFERENCE_NODE_TYPE[reference.kind]
    existing = existing_nodes.get(reference.reference_id)
    if existing is not None:
        if existing.type != node_type:
            raise ValueError("VISUAL_GRAPH_REFERENCE_NODE_TYPE_MISMATCH")
        if reference.revision is not None and existing.revision != reference.revision:
            raise ValueError("VISUAL_GRAPH_REFERENCE_REVISION_MISMATCH")
        if (
            reference.content_hash is not None
            and existing.input_hash is not None
            and existing.input_hash != reference.content_hash
        ):
            raise ValueError("VISUAL_GRAPH_REFERENCE_HASH_MISMATCH")
        return

    node = Node(
        node_id=reference.reference_id,
        type=node_type,
        revision=reference.revision or 1,
        input_hash=reference.content_hash,
    )
    existing_nodes[node.node_id] = node
    new_nodes.append(node)


def _ensure_visual_node(
    existing_nodes: dict[str, Node],
    new_nodes: list[Node],
    asset: VisualAsset,
) -> None:
    node = Node(
        node_id=asset.asset_id,
        type="VISUAL_ASSET",
        revision=asset.revision,
        input_hash=asset.semantic_hash(),
    )
    existing = existing_nodes.get(asset.asset_id)
    if existing is not None:
        if (
            existing.type != "VISUAL_ASSET"
            or existing.revision != asset.revision
            or existing.input_hash != node.input_hash
        ):
            raise ValueError("VISUAL_GRAPH_NODE_CONFLICT")
        return
    existing_nodes[node.node_id] = node
    new_nodes.append(node)


def integrate_visual_asset_with_knowledge_graph(
    graph: KnowledgeGraph,
    *,
    asset: VisualAsset,
    references: CanonicalVisualReferenceIndex,
    asset_index: VisualAssetIndex | None = None,
) -> KnowledgeGraph:
    """Attach visual provenance to the existing KnowledgeGraph.

    Dependency direction:
      VISUAL_ASSET -> canonical source
      DERIVED VISUAL_ASSET -> parent/original visual lineage
      REPORT -> approved visual asset

    Report consumption never makes presentation art an engineering source.
    """
    validate_visual_asset(
        asset,
        references=references,
        asset_index=asset_index,
    )

    if asset.source_reference_id in set(asset.report_reference_ids):
        raise ValueError("VISUAL_GRAPH_REPORT_SOURCE_CYCLE")

    existing_nodes = {node.node_id: node for node in graph.nodes}
    new_nodes = list(graph.nodes)

    source_reference = references.require(asset.source_reference_id)
    _ensure_reference_node(
        existing_nodes,
        new_nodes,
        reference=source_reference,
    )

    for report_id in asset.report_reference_ids:
        report_reference = references.require(report_id, kind="REPORT")
        _ensure_reference_node(
            existing_nodes,
            new_nodes,
            reference=report_reference,
        )

    if asset.source_type != "ORIGINAL":
        if asset_index is None:
            raise ValueError("DERIVED_VISUAL_ASSET_REQUIRES_LINEAGE_INDEX")
        lineage = asset_index.by_id()
        parent = lineage.get(asset.parent_asset_id or "")
        original = lineage.get(asset.original_asset_id or "")
        if parent is None:
            raise ValueError("UNKNOWN_VISUAL_PARENT_ASSET")
        if original is None:
            raise ValueError("UNKNOWN_VISUAL_ORIGINAL_ASSET")
        _ensure_visual_node(existing_nodes, new_nodes, parent)
        _ensure_visual_node(existing_nodes, new_nodes, original)

    _ensure_visual_node(existing_nodes, new_nodes, asset)

    edge_keys = {
        (edge.source, edge.target, edge.relation)
        for edge in graph.edges
    }
    new_edges = list(graph.edges)

    def add_edge(source: str, target: str, relation: str = "DEPENDS_ON") -> None:
        key = (source, target, relation)
        if key not in edge_keys:
            new_edges.append(
                Edge(source=source, target=target, relation=relation)
            )
            edge_keys.add(key)

    add_edge(asset.asset_id, asset.source_reference_id)

    if asset.source_type != "ORIGINAL":
        add_edge(asset.asset_id, asset.parent_asset_id or "")
        if asset.original_asset_id != asset.parent_asset_id:
            add_edge(asset.asset_id, asset.original_asset_id or "")

    for report_id in asset.report_reference_ids:
        add_edge(report_id, asset.asset_id)

    return KnowledgeGraph(nodes=new_nodes, edges=new_edges)


def integrate_annotation_with_knowledge_graph(
    graph: KnowledgeGraph,
    *,
    annotation: EngineeringAnnotation,
    assets: VisualAssetIndex,
    references: CanonicalVisualReferenceIndex,
) -> KnowledgeGraph:
    """Attach engineering annotation traceability without mutating visual evidence."""
    validate_annotation(
        annotation,
        assets=assets,
        references=references,
    )

    existing_nodes = {node.node_id: node for node in graph.nodes}
    new_nodes = list(graph.nodes)

    asset = assets.by_id()[annotation.asset_id]
    _ensure_visual_node(existing_nodes, new_nodes, asset)

    reference_ids: list[str] = []
    if annotation.source_reference_id is not None:
        reference_ids.append(annotation.source_reference_id)
    if annotation.geometry.reference_id is not None:
        reference_ids.append(annotation.geometry.reference_id)

    for reference_id in sorted(set(reference_ids)):
        reference = references.require(reference_id)
        _ensure_reference_node(
            existing_nodes,
            new_nodes,
            reference=reference,
        )

    annotation_hash = hashlib.sha256(
        annotation.model_dump_json().encode("utf-8")
    ).hexdigest()
    annotation_node = Node(
        node_id=annotation.annotation_id,
        type="VISUAL_ANNOTATION",
        revision=annotation.revision,
        input_hash=annotation_hash,
    )
    existing_annotation = existing_nodes.get(annotation.annotation_id)
    if existing_annotation is not None:
        if (
            existing_annotation.type != "VISUAL_ANNOTATION"
            or existing_annotation.revision != annotation.revision
            or existing_annotation.input_hash != annotation_hash
        ):
            raise ValueError("VISUAL_ANNOTATION_GRAPH_NODE_CONFLICT")
    else:
        existing_nodes[annotation_node.node_id] = annotation_node
        new_nodes.append(annotation_node)

    edge_keys = {
        (edge.source, edge.target, edge.relation)
        for edge in graph.edges
    }
    new_edges = list(graph.edges)

    def add_edge(source: str, target: str) -> None:
        key = (source, target, "DEPENDS_ON")
        if key not in edge_keys:
            new_edges.append(
                Edge(source=source, target=target, relation="DEPENDS_ON")
            )
            edge_keys.add(key)

    add_edge(annotation.annotation_id, annotation.asset_id)
    for reference_id in sorted(set(reference_ids)):
        add_edge(annotation.annotation_id, reference_id)

    return KnowledgeGraph(nodes=new_nodes, edges=new_edges)
