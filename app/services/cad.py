"""Canonical CAD service bound to ControlledDocument and explicit engineering references."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from ..platform.cad import (
    CADBlock,
    CADCoordinateSystem,
    CADDocument,
    CADEntity,
    CADLayer,
    CADTitleBlock,
    CanonicalCADReferenceIndex,
)
from ..platform.lifecycle_records import ControlledDocument
from ..platform.graph import Edge, KnowledgeGraph, Node


_ALLOWED_DOCUMENT_TYPES = {"DRAWING", "SLD", "AS_BUILT"}


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def validate_cad_against_canonical_context(
    document: CADDocument,
    *,
    controlled_document: ControlledDocument,
    references: CanonicalCADReferenceIndex,
) -> None:
    if document.tenant_id != references.tenant_id:
        raise ValueError("CAD_TENANT_CONTEXT_MISMATCH")
    if document.project_id != references.project_id:
        raise ValueError("CAD_PROJECT_CONTEXT_MISMATCH")
    if document.site_id != references.site_id:
        raise ValueError("CAD_SITE_CONTEXT_MISMATCH")
    if (
        document.study_id is not None
        and references.study_id is not None
        and document.study_id != references.study_id
    ):
        raise ValueError("CAD_STUDY_CONTEXT_MISMATCH")

    if controlled_document.document_type not in _ALLOWED_DOCUMENT_TYPES:
        raise ValueError("CONTROLLED_DOCUMENT_NOT_CAD_COMPATIBLE")
    if document.controlled_document_id != controlled_document.document_id:
        raise ValueError("CAD_CONTROLLED_DOCUMENT_ID_MISMATCH")
    if document.controlled_document_revision != controlled_document.revision:
        raise ValueError("CAD_CONTROLLED_DOCUMENT_REVISION_MISMATCH")

    references.require(document.controlled_document_id, kind="DOCUMENT")

    for reference_id in document.source_reference_ids:
        references.require(reference_id)

    if document.coordinate_system.source_reference_id is not None:
        references.require(document.coordinate_system.source_reference_id)

    for entity in document.entities:
        if entity.engineering_reference_id is not None:
            references.require(entity.engineering_reference_id)

    for block in document.blocks:
        for entity in block.entities:
            if entity.engineering_reference_id is not None:
                references.require(entity.engineering_reference_id)

    if controlled_document.status == "ISSUED" and document.title_block is None:
        raise ValueError("ISSUED_CAD_REQUIRES_TITLE_BLOCK")


def create_cad_document(
    *,
    controlled_document: ControlledDocument,
    references: CanonicalCADReferenceIndex,
    coordinate_system: CADCoordinateSystem,
    layers: list[CADLayer],
    entities: list[CADEntity] | None = None,
    blocks: list[CADBlock] | None = None,
    title_block: CADTitleBlock | None = None,
    source_reference_ids: list[str],
    study_id: str | None = None,
    metadata: dict[str, str] | None = None,
    now: datetime | None = None,
) -> CADDocument:
    timestamp = now or datetime.now(timezone.utc)
    document = CADDocument(
        cad_document_id=_stable_id(
            "cad",
            references.tenant_id,
            references.project_id,
            references.site_id,
            controlled_document.document_id,
        ),
        tenant_id=references.tenant_id,
        project_id=references.project_id,
        site_id=references.site_id,
        study_id=study_id,
        controlled_document_id=controlled_document.document_id,
        controlled_document_revision=controlled_document.revision,
        revision=1,
        coordinate_system=coordinate_system,
        layers=list(layers),
        entities=list(entities or []),
        blocks=list(blocks or []),
        title_block=title_block,
        source_reference_ids=list(source_reference_ids),
        metadata=dict(metadata or {}),
        created_at=timestamp,
        updated_at=timestamp,
    )
    validate_cad_against_canonical_context(
        document,
        controlled_document=controlled_document,
        references=references,
    )
    return document


def revise_cad_document(
    document: CADDocument,
    *,
    controlled_document: ControlledDocument,
    references: CanonicalCADReferenceIndex,
    coordinate_system: CADCoordinateSystem | None = None,
    layers: list[CADLayer] | None = None,
    entities: list[CADEntity] | None = None,
    blocks: list[CADBlock] | None = None,
    title_block: CADTitleBlock | None = None,
    source_reference_ids: list[str] | None = None,
    metadata: dict[str, str] | None = None,
    now: datetime | None = None,
) -> CADDocument:
    next_document = CADDocument(
        **{
            **document.model_dump(mode="python"),
            "controlled_document_revision": controlled_document.revision,
            "revision": document.revision + 1,
            "supersedes_revision": document.revision,
            "coordinate_system": coordinate_system or document.coordinate_system,
            "layers": list(layers) if layers is not None else list(document.layers),
            "entities": list(entities) if entities is not None else list(document.entities),
            "blocks": list(blocks) if blocks is not None else list(document.blocks),
            "title_block": title_block if title_block is not None else document.title_block,
            "source_reference_ids": (
                list(source_reference_ids)
                if source_reference_ids is not None
                else list(document.source_reference_ids)
            ),
            "metadata": dict(metadata) if metadata is not None else dict(document.metadata),
            "updated_at": now or datetime.now(timezone.utc),
        }
    )
    validate_cad_against_canonical_context(
        next_document,
        controlled_document=controlled_document,
        references=references,
    )
    return next_document


def compare_semantic_revisions(
    before: CADDocument,
    after: CADDocument,
) -> dict:
    before_entities = {item.entity_id: item for item in before.entities}
    after_entities = {item.entity_id: item for item in after.entities}

    added = sorted(set(after_entities) - set(before_entities))
    removed = sorted(set(before_entities) - set(after_entities))
    changed = [
        entity_id
        for entity_id in sorted(set(before_entities) & set(after_entities))
        if (
            before_entities[entity_id].model_dump(mode="json")
            != after_entities[entity_id].model_dump(mode="json")
        )
    ]
    return {
        "added_entity_ids": added,
        "removed_entity_ids": removed,
        "changed_entity_ids": changed,
        "same_geometry_hash": before.geometry_hash() == after.geometry_hash(),
        "before_geometry_hash": before.geometry_hash(),
        "after_geometry_hash": after.geometry_hash(),
    }


_CAD_REFERENCE_NODE_TYPE = {
    "PROJECT": "PROJECT",
    "SITE": "SITE",
    "STUDY": "STUDY",
    "ASSET": "ASSET",
    "DOCUMENT": "DOCUMENT",
    "DRAWING": "DRAWING",
    "REPORT": "REPORT",
    "CALCULATION": "CALCULATION",
    "RESULT": "RESULT",
    "REQUIREMENT": "REQUIREMENT",
    "TEST": "TEST",
    "EVIDENCE": "EVIDENCE",
    "TOPOLOGY": "TOPOLOGY",
}


def _required_cad_reference_ids(document: CADDocument) -> list[str]:
    values = {document.controlled_document_id}
    values.update(document.source_reference_ids)
    if document.coordinate_system.source_reference_id is not None:
        values.add(document.coordinate_system.source_reference_id)
    for entity in document.entities:
        if entity.engineering_reference_id is not None:
            values.add(entity.engineering_reference_id)
    for block in document.blocks:
        for entity in block.entities:
            if entity.engineering_reference_id is not None:
                values.add(entity.engineering_reference_id)
    return sorted(values)


def integrate_cad_with_knowledge_graph(
    graph: KnowledgeGraph,
    *,
    document: CADDocument,
    controlled_document: ControlledDocument,
    references: CanonicalCADReferenceIndex,
) -> KnowledgeGraph:
    """Attach CAD revision lineage to the existing KnowledgeGraph.

    Dependency direction:
    CAD_DOCUMENT -> controlled document / engineering references

    No second graph and no CAD-owned engineering truth are introduced.
    """
    validate_cad_against_canonical_context(
        document,
        controlled_document=controlled_document,
        references=references,
    )

    existing_nodes = {node.node_id: node for node in graph.nodes}
    new_nodes = list(graph.nodes)

    for reference_id in _required_cad_reference_ids(document):
        reference = references.require(reference_id)
        node_type = _CAD_REFERENCE_NODE_TYPE[reference.kind]
        existing = existing_nodes.get(reference_id)
        if existing is not None:
            if existing.type != node_type:
                raise ValueError("CAD_GRAPH_REFERENCE_NODE_TYPE_MISMATCH")
            if reference.revision is not None and existing.revision != reference.revision:
                raise ValueError("CAD_GRAPH_REFERENCE_REVISION_MISMATCH")
            if (
                reference.content_hash is not None
                and existing.input_hash is not None
                and existing.input_hash != reference.content_hash
            ):
                raise ValueError("CAD_GRAPH_REFERENCE_HASH_MISMATCH")
            continue

        node = Node(
            node_id=reference.reference_id,
            type=node_type,
            revision=reference.revision or 1,
            input_hash=reference.content_hash,
        )
        existing_nodes[node.node_id] = node
        new_nodes.append(node)

    cad_node = Node(
        node_id=document.cad_document_id,
        type="CAD_DOCUMENT",
        revision=document.revision,
        input_hash=document.semantic_hash(),
    )
    existing_cad = existing_nodes.get(document.cad_document_id)
    if existing_cad is not None:
        if (
            existing_cad.type != "CAD_DOCUMENT"
            or existing_cad.revision != document.revision
            or existing_cad.input_hash != cad_node.input_hash
        ):
            raise ValueError("CAD_GRAPH_NODE_CONFLICT")
    else:
        existing_nodes[cad_node.node_id] = cad_node
        new_nodes.append(cad_node)

    edge_keys = {(edge.source, edge.target, edge.relation) for edge in graph.edges}
    new_edges = list(graph.edges)

    for reference_id in _required_cad_reference_ids(document):
        key = (document.cad_document_id, reference_id, "DEPENDS_ON")
        if key not in edge_keys:
            new_edges.append(
                Edge(
                    source=document.cad_document_id,
                    target=reference_id,
                    relation="DEPENDS_ON",
                )
            )
            edge_keys.add(key)

    return KnowledgeGraph(nodes=new_nodes, edges=new_edges)
