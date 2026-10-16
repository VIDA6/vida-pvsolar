"""Asset Registry service over canonical AssetRegisterItem and Digital Project Twin context."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from ..platform.asset_registry import (
    AssetHierarchyReference,
    AssetRegistrySnapshot,
    CanonicalAssetIndex,
)
from ..platform.digital_twin import DigitalProjectTwin
from ..platform.graph import Edge, KnowledgeGraph, Node


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def validate_registry_against_canonical_assets(
    registry: AssetRegistrySnapshot,
    index: CanonicalAssetIndex,
) -> None:
    if registry.tenant_id != index.tenant_id:
        raise ValueError("ASSET_REGISTRY_TENANT_CONTEXT_MISMATCH")
    if registry.project_id != index.project_id:
        raise ValueError("ASSET_REGISTRY_PROJECT_CONTEXT_MISMATCH")
    if registry.site_id != index.site_id:
        raise ValueError("ASSET_REGISTRY_SITE_CONTEXT_MISMATCH")

    for reference in registry.assets:
        index.require(reference.asset_id)


def validate_registry_twin_context(
    registry: AssetRegistrySnapshot,
    twin: DigitalProjectTwin,
) -> None:
    if registry.tenant_id != twin.tenant_id:
        raise ValueError("ASSET_REGISTRY_TWIN_TENANT_MISMATCH")
    if registry.project_id != twin.project_id:
        raise ValueError("ASSET_REGISTRY_TWIN_PROJECT_MISMATCH")
    if registry.site_id != twin.site_id:
        raise ValueError("ASSET_REGISTRY_TWIN_SITE_MISMATCH")
    if registry.twin_id != twin.twin_id:
        raise ValueError("ASSET_REGISTRY_TWIN_ID_MISMATCH")


def create_asset_registry(
    *,
    twin: DigitalProjectTwin,
    canonical_assets: CanonicalAssetIndex,
    assets: list[AssetHierarchyReference],
    now: datetime | None = None,
) -> AssetRegistrySnapshot:
    timestamp = now or datetime.now(timezone.utc)
    registry = AssetRegistrySnapshot(
        registry_id=_stable_id(
            "asset-registry",
            twin.tenant_id,
            twin.project_id,
            twin.site_id,
        ),
        tenant_id=twin.tenant_id,
        project_id=twin.project_id,
        site_id=twin.site_id,
        twin_id=twin.twin_id,
        revision=1,
        assets=list(assets),
        created_at=timestamp,
        updated_at=timestamp,
    )
    validate_registry_twin_context(registry, twin)
    validate_registry_against_canonical_assets(registry, canonical_assets)
    return registry


def revise_asset_registry(
    registry: AssetRegistrySnapshot,
    *,
    twin: DigitalProjectTwin,
    canonical_assets: CanonicalAssetIndex,
    assets: list[AssetHierarchyReference],
    now: datetime | None = None,
) -> AssetRegistrySnapshot:
    """Create a new immutable registry revision.

    Canonical asset status/model/serial/evidence are never copied here.
    """
    next_registry = AssetRegistrySnapshot(
        **{
            **registry.model_dump(mode="python"),
            "revision": registry.revision + 1,
            "supersedes_revision": registry.revision,
            "assets": list(assets),
            "updated_at": now or datetime.now(timezone.utc),
        }
    )
    validate_registry_twin_context(next_registry, twin)
    validate_registry_against_canonical_assets(next_registry, canonical_assets)
    return next_registry


def materialize_registry_view(
    registry: AssetRegistrySnapshot,
    canonical_assets: CanonicalAssetIndex,
) -> list[dict]:
    """Return a read view combining hierarchy metadata with canonical asset truth.

    This is a view only; canonical physical asset fields remain owned by AssetRegisterItem.
    """
    validate_registry_against_canonical_assets(registry, canonical_assets)
    canonical = canonical_assets.by_id()
    rows: list[dict] = []
    for reference in sorted(registry.assets, key=lambda item: item.asset_id):
        asset = canonical[reference.asset_id]
        rows.append(
            {
                "asset_id": asset.asset_id,
                "hierarchy_level": reference.hierarchy_level,
                "parent_asset_id": reference.parent_asset_id,
                "tag": asset.tag,
                "asset_type": asset.asset_type,
                "equipment_model_id": asset.equipment_model_id,
                "datasheet_revision": asset.datasheet_revision,
                "serial_number": asset.serial_number,
                "baseline_id": asset.baseline_id,
                "location": asset.location,
                "status": asset.status,
                "evidence_ids": list(asset.evidence_ids),
                "location_reference": reference.location_reference,
                "drawing_reference": reference.drawing_reference,
                "monitoring_reference": reference.monitoring_reference,
                "document_references": list(reference.document_references),
            }
        )
    return rows


def _canonical_asset_hash(asset) -> str:
    payload = json.dumps(
        asset.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def integrate_asset_registry_with_knowledge_graph(
    graph: KnowledgeGraph,
    *,
    registry: AssetRegistrySnapshot,
    twin: DigitalProjectTwin,
    canonical_assets: CanonicalAssetIndex,
) -> KnowledgeGraph:
    """Attach Asset Registry hierarchy to the existing canonical KnowledgeGraph.

    Dependency direction:
    DIGITAL_TWIN -> ASSET_REGISTRY -> ASSET

    Therefore a changed canonical ASSET marks the registry stale and then
    propagates staleness to the Twin and any downstream dependants.
    """
    validate_registry_twin_context(registry, twin)
    validate_registry_against_canonical_assets(registry, canonical_assets)

    existing_nodes = {node.node_id: node for node in graph.nodes}
    existing_twin = existing_nodes.get(twin.twin_id)
    if existing_twin is None:
        raise ValueError("DIGITAL_TWIN_GRAPH_NODE_REQUIRED")
    if existing_twin.type != "DIGITAL_TWIN":
        raise ValueError("DIGITAL_TWIN_GRAPH_NODE_TYPE_MISMATCH")
    if (
        existing_twin.revision != twin.revision
        or existing_twin.input_hash != twin.semantic_hash()
    ):
        raise ValueError("DIGITAL_TWIN_GRAPH_NODE_CONFLICT")

    new_nodes = list(graph.nodes)
    canonical_by_id = canonical_assets.by_id()

    for reference in registry.assets:
        asset = canonical_by_id[reference.asset_id]
        digest = _canonical_asset_hash(asset)
        existing = existing_nodes.get(reference.asset_id)
        if existing is not None:
            if existing.type != "ASSET":
                raise ValueError("ASSET_REGISTRY_GRAPH_ASSET_TYPE_MISMATCH")
            if existing.input_hash is not None and existing.input_hash != digest:
                raise ValueError("ASSET_REGISTRY_GRAPH_ASSET_HASH_MISMATCH")
            continue

        node = Node(
            node_id=reference.asset_id,
            type="ASSET",
            revision=1,
            input_hash=digest,
        )
        existing_nodes[node.node_id] = node
        new_nodes.append(node)

    registry_node = Node(
        node_id=registry.registry_id,
        type="ASSET_REGISTRY",
        revision=registry.revision,
        input_hash=registry.semantic_hash(),
    )
    existing_registry = existing_nodes.get(registry.registry_id)
    if existing_registry is not None:
        if (
            existing_registry.type != "ASSET_REGISTRY"
            or existing_registry.revision != registry.revision
            or existing_registry.input_hash != registry_node.input_hash
        ):
            raise ValueError("ASSET_REGISTRY_GRAPH_NODE_CONFLICT")
    else:
        existing_nodes[registry_node.node_id] = registry_node
        new_nodes.append(registry_node)

    edge_keys = {(edge.source, edge.target, edge.relation) for edge in graph.edges}
    new_edges = list(graph.edges)

    for reference in registry.assets:
        key = (registry.registry_id, reference.asset_id, "DEPENDS_ON")
        if key not in edge_keys:
            new_edges.append(
                Edge(
                    source=registry.registry_id,
                    target=reference.asset_id,
                    relation="DEPENDS_ON",
                )
            )
            edge_keys.add(key)

    twin_registry_key = (twin.twin_id, registry.registry_id, "DEPENDS_ON")
    if twin_registry_key not in edge_keys:
        new_edges.append(
            Edge(
                source=twin.twin_id,
                target=registry.registry_id,
                relation="DEPENDS_ON",
            )
        )

    return KnowledgeGraph(nodes=new_nodes, edges=new_edges)
