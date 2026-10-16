"""Requirement traceability and compliance-matrix projection over canonical RequirementRecord."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from ..platform.digital_twin import DigitalProjectTwin
from ..platform.professional import compliance_summary
from ..platform.graph import Edge, KnowledgeGraph, Node
from ..platform.requirement_traceability import (
    CanonicalRequirementIndex,
    CanonicalTraceReferenceIndex,
    RequirementTraceEntry,
    RequirementTraceabilitySnapshot,
)


_CONCLUDED_STATUSES = {
    "COMPLIANT",
    "PARTIALLY_COMPLIANT",
    "NON_COMPLIANT",
}


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def validate_traceability(
    snapshot: RequirementTraceabilitySnapshot,
    *,
    requirements: CanonicalRequirementIndex,
    references: CanonicalTraceReferenceIndex,
    twin: DigitalProjectTwin | None = None,
) -> None:
    if snapshot.tenant_id != requirements.tenant_id or snapshot.tenant_id != references.tenant_id:
        raise ValueError("REQUIREMENT_TRACE_TENANT_CONTEXT_MISMATCH")
    if snapshot.project_id != requirements.project_id or snapshot.project_id != references.project_id:
        raise ValueError("REQUIREMENT_TRACE_PROJECT_CONTEXT_MISMATCH")
    if snapshot.site_id != requirements.site_id or snapshot.site_id != references.site_id:
        raise ValueError("REQUIREMENT_TRACE_SITE_CONTEXT_MISMATCH")

    if twin is not None:
        if snapshot.tenant_id != twin.tenant_id:
            raise ValueError("REQUIREMENT_TRACE_TWIN_TENANT_MISMATCH")
        if snapshot.project_id != twin.project_id:
            raise ValueError("REQUIREMENT_TRACE_TWIN_PROJECT_MISMATCH")
        if snapshot.site_id != twin.site_id:
            raise ValueError("REQUIREMENT_TRACE_TWIN_SITE_MISMATCH")
        if snapshot.twin_id != twin.twin_id:
            raise ValueError("REQUIREMENT_TRACE_TWIN_ID_MISMATCH")

    canonical_ids = set(requirements.by_id())
    traced_ids = {entry.requirement_id for entry in snapshot.requirements}
    if traced_ids != canonical_ids:
        missing = sorted(canonical_ids - traced_ids)
        unknown = sorted(traced_ids - canonical_ids)
        if missing:
            raise ValueError(f"MISSING_REQUIREMENT_TRACE_ENTRIES:{missing}")
        if unknown:
            raise ValueError(f"UNKNOWN_REQUIREMENT_TRACE_ENTRIES:{unknown}")

    for entry in snapshot.requirements:
        requirement = requirements.require(entry.requirement_id)

        for link in entry.links:
            references.require(link.reference_id, stage=link.stage)

        for evidence_id in entry.review_evidence_ids:
            references.require(evidence_id, stage="EVIDENCE")

        for evidence_id in requirement.evidence_ids:
            references.require(evidence_id, stage="EVIDENCE")

        if requirement.status in _CONCLUDED_STATUSES:
            if not requirement.evidence_ids:
                raise ValueError("CANONICAL_COMPLIANCE_CONCLUSION_REQUIRES_EVIDENCE")
            if not any(link.stage == "EVIDENCE" for link in entry.links):
                raise ValueError("CONCLUDED_REQUIREMENT_REQUIRES_EVIDENCE_TRACE_LINK")
            if not entry.review_evidence_ids:
                raise ValueError("CONCLUDED_REQUIREMENT_REQUIRES_REVIEW_EVIDENCE")


def create_requirement_traceability(
    *,
    twin: DigitalProjectTwin,
    requirements: CanonicalRequirementIndex,
    references: CanonicalTraceReferenceIndex,
    entries: list[RequirementTraceEntry],
    now: datetime | None = None,
) -> RequirementTraceabilitySnapshot:
    timestamp = now or datetime.now(timezone.utc)
    snapshot = RequirementTraceabilitySnapshot(
        traceability_id=_stable_id(
            "requirement-traceability",
            twin.tenant_id,
            twin.project_id,
            twin.site_id,
        ),
        tenant_id=twin.tenant_id,
        project_id=twin.project_id,
        site_id=twin.site_id,
        twin_id=twin.twin_id,
        revision=1,
        requirements=list(entries),
        created_at=timestamp,
        updated_at=timestamp,
    )
    validate_traceability(
        snapshot,
        requirements=requirements,
        references=references,
        twin=twin,
    )
    return snapshot


def revise_requirement_traceability(
    snapshot: RequirementTraceabilitySnapshot,
    *,
    twin: DigitalProjectTwin,
    requirements: CanonicalRequirementIndex,
    references: CanonicalTraceReferenceIndex,
    entries: list[RequirementTraceEntry],
    now: datetime | None = None,
) -> RequirementTraceabilitySnapshot:
    next_snapshot = RequirementTraceabilitySnapshot(
        **{
            **snapshot.model_dump(mode="python"),
            "revision": snapshot.revision + 1,
            "supersedes_revision": snapshot.revision,
            "requirements": list(entries),
            "updated_at": now or datetime.now(timezone.utc),
        }
    )
    validate_traceability(
        next_snapshot,
        requirements=requirements,
        references=references,
        twin=twin,
    )
    return next_snapshot


def materialize_compliance_matrix(
    snapshot: RequirementTraceabilitySnapshot,
    *,
    requirements: CanonicalRequirementIndex,
    references: CanonicalTraceReferenceIndex,
) -> dict:
    validate_traceability(
        snapshot,
        requirements=requirements,
        references=references,
    )
    requirement_by_id = requirements.by_id()
    rows = []
    for entry in sorted(snapshot.requirements, key=lambda item: item.requirement_id):
        requirement = requirement_by_id[entry.requirement_id]
        rows.append(
            {
                "requirement_id": requirement.requirement_id,
                "source": requirement.source,
                "source_revision": requirement.source_revision,
                "requirement": requirement.requirement,
                "discipline": requirement.discipline,
                "priority": requirement.priority,
                "verification_method": requirement.verification_method,
                "status": requirement.status,
                "canonical_evidence_ids": list(requirement.evidence_ids),
                "result": requirement.result,
                "comments": requirement.comments,
                "trace_links": [
                    link.model_dump(mode="json")
                    for link in sorted(
                        entry.links,
                        key=lambda row: (row.stage, row.reference_id),
                    )
                ],
                "review_evidence_ids": sorted(entry.review_evidence_ids),
                "deviation_reference": entry.deviation_reference,
                "responsible_party": entry.responsible_party,
            }
        )
    return {
        "traceability_id": snapshot.traceability_id,
        "revision": snapshot.revision,
        "rows": rows,
        "summary": compliance_summary(
            [requirement_by_id[item.requirement_id] for item in snapshot.requirements]
        ),
    }


_TRACE_NODE_TYPE = {
    "INPUT": "INPUT",
    "CALCULATION": "CALCULATION",
    "RESULT": "RESULT",
    "DRAWING": "DRAWING",
    "EQUIPMENT": "ASSET",
    "TEST": "TEST",
    "EVIDENCE": "EVIDENCE",
}


def _canonical_requirement_hash(requirement) -> str:
    payload = json.dumps(
        requirement.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def integrate_requirement_traceability_with_knowledge_graph(
    graph: KnowledgeGraph,
    *,
    snapshot: RequirementTraceabilitySnapshot,
    twin: DigitalProjectTwin,
    requirements: CanonicalRequirementIndex,
    references: CanonicalTraceReferenceIndex,
) -> KnowledgeGraph:
    """Attach requirement traceability to the existing canonical KnowledgeGraph."""
    validate_traceability(
        snapshot,
        requirements=requirements,
        references=references,
        twin=twin,
    )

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
    requirement_by_id = requirements.by_id()
    reference_by_id = references.by_id()

    for entry in snapshot.requirements:
        requirement = requirement_by_id[entry.requirement_id]
        digest = _canonical_requirement_hash(requirement)
        existing = existing_nodes.get(entry.requirement_id)
        if existing is not None:
            if existing.type != "REQUIREMENT":
                raise ValueError("REQUIREMENT_GRAPH_NODE_TYPE_MISMATCH")
            if existing.input_hash is not None and existing.input_hash != digest:
                raise ValueError("REQUIREMENT_GRAPH_NODE_HASH_MISMATCH")
        else:
            node = Node(
                node_id=entry.requirement_id,
                type="REQUIREMENT",
                revision=1,
                input_hash=digest,
            )
            existing_nodes[node.node_id] = node
            new_nodes.append(node)

        for evidence_id in requirement.evidence_ids:
            reference = references.require(evidence_id, stage="EVIDENCE")
            existing_ref = existing_nodes.get(reference.reference_id)
            if existing_ref is not None:
                if existing_ref.type != "EVIDENCE":
                    raise ValueError("TRACE_REFERENCE_GRAPH_NODE_TYPE_MISMATCH")
                if (
                    reference.content_hash is not None
                    and existing_ref.input_hash is not None
                    and existing_ref.input_hash != reference.content_hash
                ):
                    raise ValueError("TRACE_REFERENCE_GRAPH_HASH_MISMATCH")
            else:
                node = Node(
                    node_id=reference.reference_id,
                    type="EVIDENCE",
                    revision=reference.revision or 1,
                    input_hash=reference.content_hash,
                )
                existing_nodes[node.node_id] = node
                new_nodes.append(node)

        for link in entry.links:
            reference = reference_by_id[link.reference_id]
            node_type = _TRACE_NODE_TYPE[reference.stage]
            existing_ref = existing_nodes.get(reference.reference_id)
            if existing_ref is not None:
                if existing_ref.type != node_type:
                    raise ValueError("TRACE_REFERENCE_GRAPH_NODE_TYPE_MISMATCH")
                if (
                    reference.revision is not None
                    and existing_ref.revision != reference.revision
                ):
                    raise ValueError("TRACE_REFERENCE_GRAPH_REVISION_MISMATCH")
                if (
                    reference.content_hash is not None
                    and existing_ref.input_hash is not None
                    and existing_ref.input_hash != reference.content_hash
                ):
                    raise ValueError("TRACE_REFERENCE_GRAPH_HASH_MISMATCH")
                continue

            node = Node(
                node_id=reference.reference_id,
                type=node_type,
                revision=reference.revision or 1,
                input_hash=reference.content_hash,
            )
            existing_nodes[node.node_id] = node
            new_nodes.append(node)

        for evidence_id in entry.review_evidence_ids:
            reference = references.require(evidence_id, stage="EVIDENCE")
            existing_ref = existing_nodes.get(reference.reference_id)
            if existing_ref is not None:
                if existing_ref.type != "EVIDENCE":
                    raise ValueError("TRACE_REFERENCE_GRAPH_NODE_TYPE_MISMATCH")
                if (
                    reference.content_hash is not None
                    and existing_ref.input_hash is not None
                    and existing_ref.input_hash != reference.content_hash
                ):
                    raise ValueError("TRACE_REFERENCE_GRAPH_HASH_MISMATCH")
            else:
                node = Node(
                    node_id=reference.reference_id,
                    type="EVIDENCE",
                    revision=reference.revision or 1,
                    input_hash=reference.content_hash,
                )
                existing_nodes[node.node_id] = node
                new_nodes.append(node)

    trace_node = Node(
        node_id=snapshot.traceability_id,
        type="REQUIREMENT_TRACEABILITY",
        revision=snapshot.revision,
        input_hash=snapshot.semantic_hash(),
    )
    existing_trace = existing_nodes.get(snapshot.traceability_id)
    if existing_trace is not None:
        if (
            existing_trace.type != "REQUIREMENT_TRACEABILITY"
            or existing_trace.revision != snapshot.revision
            or existing_trace.input_hash != trace_node.input_hash
        ):
            raise ValueError("REQUIREMENT_TRACE_GRAPH_NODE_CONFLICT")
    else:
        existing_nodes[trace_node.node_id] = trace_node
        new_nodes.append(trace_node)

    edge_keys = {(edge.source, edge.target, edge.relation) for edge in graph.edges}
    new_edges = list(graph.edges)

    def add_dep(source: str, target: str) -> None:
        key = (source, target, "DEPENDS_ON")
        if key not in edge_keys:
            new_edges.append(
                Edge(
                    source=source,
                    target=target,
                    relation="DEPENDS_ON",
                )
            )
            edge_keys.add(key)

    for entry in snapshot.requirements:
        requirement = requirement_by_id[entry.requirement_id]
        add_dep(snapshot.traceability_id, entry.requirement_id)
        for evidence_id in requirement.evidence_ids:
            add_dep(entry.requirement_id, evidence_id)
        for link in entry.links:
            add_dep(snapshot.traceability_id, link.reference_id)
        for evidence_id in entry.review_evidence_ids:
            add_dep(snapshot.traceability_id, evidence_id)

    add_dep(twin.twin_id, snapshot.traceability_id)

    return KnowledgeGraph(nodes=new_nodes, edges=new_edges)
