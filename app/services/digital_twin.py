"""Digital Project Twin orchestration over canonical Vida project truth."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from ..platform.commercial_lifecycle import ProjectActivation
from ..platform.crm import ProjectReference
from ..platform.digital_twin import (
    CanonicalTwinIndex,
    CanonicalTwinReference,
    DigitalProjectTwin,
    TwinLayerReference,
    TwinLifecycleReference,
    TwinState,
)
from ..platform.evidence import Project
from ..platform.integrations import ProjectIntakeDraft
from ..platform.graph import Edge, KnowledgeGraph, Node


_STATE_SEQUENCE: tuple[TwinState, ...] = (
    "DESIGN",
    "APPROVED_DESIGN",
    "ISSUED_FOR_CONSTRUCTION",
    "AS_BUILT",
    "CURRENT_OPERATIONAL_STATE",
)

_STATE_REFERENCE_KIND: dict[TwinState, str] = {
    "APPROVED_DESIGN": "APPROVED_DESIGN_REVISION",
    "ISSUED_FOR_CONSTRUCTION": "IFC_REVISION",
    "AS_BUILT": "AS_BUILT_REVISION",
    "CURRENT_OPERATIONAL_STATE": "OPERATIONAL_REVISION",
}


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def build_canonical_twin_index(
    *,
    tenant_id: str,
    project: Project,
    crm_project: ProjectReference,
    intake: ProjectIntakeDraft,
    activation: ProjectActivation,
    study_id: str | None = None,
    extra_references: list[CanonicalTwinReference] | None = None,
) -> CanonicalTwinIndex:
    """Build an explicit index over already-existing canonical objects.

    No engineering payload is copied into the index.
    """
    if activation.state != "ACTIVE":
        raise ValueError("ACTIVE_PROJECT_ACTIVATION_REQUIRED")
    project_ids = {
        project.project_id,
        crm_project.project_id,
        intake.project_id,
        activation.project_id,
    }
    if len(project_ids) != 1:
        raise ValueError("CANONICAL_PROJECT_REFERENCE_MISMATCH")

    site_id = intake.site.site_id
    if not site_id:
        raise ValueError("CANONICAL_SITE_REFERENCE_REQUIRED")

    if study_id is not None and study_id not in set(crm_project.study_ids):
        raise ValueError("UNKNOWN_CANONICAL_STUDY_REFERENCE")

    references = [
        CanonicalTwinReference(
            reference_id=project.project_id,
            kind="PROJECT",
            tenant_id=tenant_id,
            project_id=project.project_id,
            site_id=site_id,
            study_id=study_id,
        ),
        CanonicalTwinReference(
            reference_id=site_id,
            kind="SITE",
            tenant_id=tenant_id,
            project_id=project.project_id,
            site_id=site_id,
            study_id=study_id,
        ),
    ]
    if study_id is not None:
        references.append(
            CanonicalTwinReference(
                reference_id=study_id,
                kind="STUDY",
                tenant_id=tenant_id,
                project_id=project.project_id,
                site_id=site_id,
                study_id=study_id,
            )
        )
    references.extend(extra_references or [])

    return CanonicalTwinIndex(
        tenant_id=tenant_id,
        project_id=project.project_id,
        site_id=site_id,
        study_id=study_id,
        references=references,
    )


def validate_twin_references(
    twin: DigitalProjectTwin,
    index: CanonicalTwinIndex,
) -> None:
    if twin.tenant_id != index.tenant_id:
        raise ValueError("TWIN_TENANT_CONTEXT_MISMATCH")
    if twin.project_id != index.project_id:
        raise ValueError("TWIN_PROJECT_CONTEXT_MISMATCH")
    if twin.site_id != index.site_id:
        raise ValueError("TWIN_SITE_CONTEXT_MISMATCH")
    if twin.study_id != index.study_id:
        raise ValueError("TWIN_STUDY_CONTEXT_MISMATCH")

    for layer in twin.layers:
        for reference_id in layer.reference_ids:
            index.require(reference_id)

    if twin.design_revision_reference is not None:
        index.require(twin.design_revision_reference, kind="DESIGN_REVISION")

    lifecycle = (
        (twin.approved_design, "APPROVED_DESIGN_REVISION"),
        (twin.issued_for_construction, "IFC_REVISION"),
        (twin.as_built, "AS_BUILT_REVISION"),
        (twin.operational, "OPERATIONAL_REVISION"),
    )
    for lifecycle_reference, expected_kind in lifecycle:
        if lifecycle_reference is None:
            continue
        canonical = index.require(
            lifecycle_reference.reference_id,
            kind=expected_kind,
        )
        if canonical.revision != lifecycle_reference.revision:
            raise ValueError("TWIN_LIFECYCLE_REVISION_MISMATCH")
        for evidence_id in lifecycle_reference.evidence_ids:
            index.require(evidence_id, kind="EVIDENCE")


def create_design_twin(
    *,
    index: CanonicalTwinIndex,
    activation: ProjectActivation,
    layers: list[TwinLayerReference] | None = None,
    design_revision_reference: str | None = None,
    now: datetime | None = None,
) -> DigitalProjectTwin:
    if activation.state != "ACTIVE":
        raise ValueError("ACTIVE_PROJECT_ACTIVATION_REQUIRED")
    if activation.project_id != index.project_id:
        raise ValueError("PROJECT_ACTIVATION_TWIN_PROJECT_MISMATCH")

    timestamp = now or datetime.now(timezone.utc)
    twin = DigitalProjectTwin(
        twin_id=_stable_id(
            "digital-twin",
            index.tenant_id,
            index.project_id,
            index.site_id,
        ),
        tenant_id=index.tenant_id,
        project_id=index.project_id,
        site_id=index.site_id,
        study_id=index.study_id,
        activation_id=activation.activation_id,
        revision=1,
        lifecycle_state="DESIGN",
        design_revision_reference=design_revision_reference,
        layers=list(layers or []),
        created_at=timestamp,
        updated_at=timestamp,
    )
    validate_twin_references(twin, index)
    return twin


def transition_twin(
    twin: DigitalProjectTwin,
    *,
    target_state: TwinState,
    lifecycle_reference: TwinLifecycleReference,
    index: CanonicalTwinIndex,
    now: datetime | None = None,
) -> DigitalProjectTwin:
    """Create the next explicit immutable Twin revision.

    Lifecycle promotion is never inferred. Only the immediate next state is allowed.
    """
    if target_state == "DESIGN":
        raise ValueError("TWIN_CANNOT_TRANSITION_BACK_TO_DESIGN")

    try:
        current_position = _STATE_SEQUENCE.index(twin.lifecycle_state)
        target_position = _STATE_SEQUENCE.index(target_state)
    except ValueError as exc:  # pragma: no cover - Literal should prevent this
        raise ValueError("UNKNOWN_TWIN_STATE") from exc

    if target_position != current_position + 1:
        raise ValueError("TWIN_STATE_TRANSITION_MUST_BE_EXPLICIT_AND_SEQUENTIAL")

    expected_kind = _STATE_REFERENCE_KIND[target_state]
    canonical = index.require(lifecycle_reference.reference_id, kind=expected_kind)
    if canonical.revision != lifecycle_reference.revision:
        raise ValueError("TWIN_LIFECYCLE_REVISION_MISMATCH")
    for evidence_id in lifecycle_reference.evidence_ids:
        index.require(evidence_id, kind="EVIDENCE")

    update: dict[str, object] = {
        "revision": twin.revision + 1,
        "supersedes_revision": twin.revision,
        "lifecycle_state": target_state,
        "updated_at": now or datetime.now(timezone.utc),
    }
    field = {
        "APPROVED_DESIGN": "approved_design",
        "ISSUED_FOR_CONSTRUCTION": "issued_for_construction",
        "AS_BUILT": "as_built",
        "CURRENT_OPERATIONAL_STATE": "operational",
    }[target_state]
    update[field] = lifecycle_reference

    next_twin = DigitalProjectTwin(
        **{
            **twin.model_dump(mode="python"),
            **update,
        }
    )
    validate_twin_references(next_twin, index)
    return next_twin


_REFERENCE_NODE_TYPE = {
    "PROJECT": "PROJECT",
    "SITE": "SITE",
    "STUDY": "STUDY",
    "ASSET": "ASSET",
    "DOCUMENT": "DOCUMENT",
    "DRAWING": "DRAWING",
    "REPORT": "REPORT",
    "PROPOSAL": "PROPOSAL",
    "QUOTE": "QUOTE",
    "COMMISSIONING": "COMMISSIONING",
    "EVIDENCE": "EVIDENCE",
    "DESIGN_REVISION": "DESIGN_REVISION",
    "APPROVED_DESIGN_REVISION": "DESIGN_REVISION",
    "IFC_REVISION": "DESIGN_REVISION",
    "AS_BUILT_REVISION": "DESIGN_REVISION",
    "OPERATIONAL_REVISION": "DESIGN_REVISION",
}


def _required_twin_reference_ids(twin: DigitalProjectTwin) -> list[str]:
    values = {twin.project_id, twin.site_id}
    if twin.study_id is not None:
        values.add(twin.study_id)
    values.update(twin.reference_ids())
    return sorted(values)


def integrate_twin_with_knowledge_graph(
    graph: KnowledgeGraph,
    *,
    twin: DigitalProjectTwin,
    index: CanonicalTwinIndex,
) -> KnowledgeGraph:
    """Attach a Twin and its canonical dependencies to the existing KnowledgeGraph.

    This function extends the canonical graph. It does not create or wrap a second
    dependency-graph implementation.
    """
    validate_twin_references(twin, index)

    existing_nodes = {node.node_id: node for node in graph.nodes}
    new_nodes = list(graph.nodes)

    for reference_id in _required_twin_reference_ids(twin):
        reference = index.require(reference_id)
        node_type = _REFERENCE_NODE_TYPE[reference.kind]
        existing = existing_nodes.get(reference_id)
        if existing is not None:
            if existing.type != node_type:
                raise ValueError("TWIN_GRAPH_REFERENCE_NODE_TYPE_MISMATCH")
            if reference.revision is not None and existing.revision != reference.revision:
                raise ValueError("TWIN_GRAPH_REFERENCE_REVISION_MISMATCH")
            if (
                reference.content_hash is not None
                and existing.input_hash is not None
                and existing.input_hash != reference.content_hash
            ):
                raise ValueError("TWIN_GRAPH_REFERENCE_HASH_MISMATCH")
            continue
        node = Node(
            node_id=reference.reference_id,
            type=node_type,
            revision=reference.revision or 1,
            input_hash=reference.content_hash,
        )
        existing_nodes[node.node_id] = node
        new_nodes.append(node)

    twin_node = Node(
        node_id=twin.twin_id,
        type="DIGITAL_TWIN",
        revision=twin.revision,
        input_hash=twin.semantic_hash(),
    )
    existing_twin = existing_nodes.get(twin.twin_id)
    if existing_twin is not None:
        if (
            existing_twin.type != "DIGITAL_TWIN"
            or existing_twin.revision != twin.revision
            or existing_twin.input_hash != twin_node.input_hash
        ):
            raise ValueError("DIGITAL_TWIN_GRAPH_NODE_CONFLICT")
    else:
        existing_nodes[twin_node.node_id] = twin_node
        new_nodes.append(twin_node)

    edge_keys = {(edge.source, edge.target, edge.relation) for edge in graph.edges}
    new_edges = list(graph.edges)
    for reference_id in _required_twin_reference_ids(twin):
        key = (twin.twin_id, reference_id, "DEPENDS_ON")
        if key not in edge_keys:
            new_edges.append(
                Edge(
                    source=twin.twin_id,
                    target=reference_id,
                    relation="DEPENDS_ON",
                )
            )
            edge_keys.add(key)

    return KnowledgeGraph(nodes=new_nodes, edges=new_edges)
