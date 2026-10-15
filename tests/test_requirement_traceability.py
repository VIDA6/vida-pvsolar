from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.digital_twin import DigitalProjectTwin
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.professional import RequirementRecord
from app.platform.requirement_traceability import (
    CanonicalRequirementIndex,
    CanonicalTraceReference,
    CanonicalTraceReferenceIndex,
    RequirementTraceEntry,
    RequirementTraceLink,
    RequirementTraceabilitySnapshot,
)
from app.services import project_delivery_storage, requirement_traceability


NOW = datetime(2026, 10, 5, 20, 0, tzinfo=timezone.utc)


def _twin(**updates) -> DigitalProjectTwin:
    data = {
        "twin_id": "digital-twin.1",
        "tenant_id": "tenant.a",
        "project_id": "project.1",
        "site_id": "site.1",
        "study_id": "study.1",
        "activation_id": "project-activation.1",
        "revision": 1,
        "lifecycle_state": "DESIGN",
        "created_at": NOW,
        "updated_at": NOW,
    }
    data.update(updates)
    return DigitalProjectTwin(**data)


def _requirement(
    requirement_id: str,
    *,
    status: str = "NOT_CHECKED",
    priority: str = "MEDIUM",
    evidence_ids: list[str] | None = None,
) -> RequirementRecord:
    return RequirementRecord(
        requirement_id=requirement_id,
        source="grid-code:2026",
        source_revision="2026.1",
        requirement=f"Requirement {requirement_id}",
        discipline="GRID",
        priority=priority,
        verification_method="CALCULATION_AND_TEST",
        evidence_ids=evidence_ids or [],
        status=status,
    )


def _requirements(
    *,
    compliant: bool = True,
) -> CanonicalRequirementIndex:
    rows = [
        _requirement(
            "req.grid.voltage",
            status="COMPLIANT" if compliant else "NOT_CHECKED",
            evidence_ids=["evidence.grid.test"] if compliant else [],
        ),
        _requirement(
            "req.grid.protection",
            status="NOT_CHECKED",
            priority="CRITICAL",
        ),
    ]
    return CanonicalRequirementIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        requirements=rows,
    )


def _ref(reference_id: str, stage: str, *, tenant_id: str = "tenant.a"):
    return CanonicalTraceReference(
        reference_id=reference_id,
        stage=stage,
        tenant_id=tenant_id,
        project_id="project.1",
        site_id="site.1",
    )


def _references() -> CanonicalTraceReferenceIndex:
    return CanonicalTraceReferenceIndex(
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        references=[
            _ref("input.grid.voltage", "INPUT"),
            _ref("calc.grid.voltage", "CALCULATION"),
            _ref("result.grid.voltage", "RESULT"),
            _ref("drawing.sld.1", "DRAWING"),
            _ref("asset.relay.1", "EQUIPMENT"),
            _ref("test.grid.1", "TEST"),
            _ref("evidence.grid.test", "EVIDENCE"),
            _ref("review.grid.1", "EVIDENCE"),
            _ref("review.protection.1", "EVIDENCE"),
        ],
    )


def _entries() -> list[RequirementTraceEntry]:
    return [
        RequirementTraceEntry(
            requirement_id="req.grid.voltage",
            links=[
                RequirementTraceLink(
                    stage="INPUT",
                    reference_id="input.grid.voltage",
                ),
                RequirementTraceLink(
                    stage="CALCULATION",
                    reference_id="calc.grid.voltage",
                ),
                RequirementTraceLink(
                    stage="RESULT",
                    reference_id="result.grid.voltage",
                ),
                RequirementTraceLink(
                    stage="EVIDENCE",
                    reference_id="evidence.grid.test",
                ),
            ],
            review_evidence_ids=["review.grid.1"],
            responsible_party="engineer.grid.1",
        ),
        RequirementTraceEntry(
            requirement_id="req.grid.protection",
            links=[
                RequirementTraceLink(
                    stage="DRAWING",
                    reference_id="drawing.sld.1",
                ),
                RequirementTraceLink(
                    stage="EQUIPMENT",
                    reference_id="asset.relay.1",
                ),
            ],
            responsible_party="engineer.protection.1",
        ),
    ]


def _snapshot() -> RequirementTraceabilitySnapshot:
    return requirement_traceability.create_requirement_traceability(
        twin=_twin(),
        requirements=_requirements(),
        references=_references(),
        entries=_entries(),
        now=NOW,
    )


def test_traceability_reuses_canonical_requirement_truth():
    snapshot = _snapshot()
    assert snapshot.tenant_id == "tenant.a"
    assert snapshot.project_id == "project.1"
    assert snapshot.site_id == "site.1"
    assert snapshot.twin_id == "digital-twin.1"
    assert snapshot.revision == 1

    matrix = requirement_traceability.materialize_compliance_matrix(
        snapshot,
        requirements=_requirements(),
        references=_references(),
    )
    voltage = next(
        row for row in matrix["rows"]
        if row["requirement_id"] == "req.grid.voltage"
    )
    assert voltage["requirement"] == "Requirement req.grid.voltage"
    assert voltage["source"] == "grid-code:2026"
    assert voltage["status"] == "COMPLIANT"
    assert voltage["canonical_evidence_ids"] == ["evidence.grid.test"]


def test_trace_entry_cannot_duplicate_statement_source_or_status():
    with pytest.raises(ValidationError):
        RequirementTraceEntry(
            requirement_id="req.grid.voltage",
            links=[],
            statement="duplicate",
            source="duplicate",
            status="COMPLIANT",
        )


def test_missing_requirement_trace_entry_fails_closed():
    with pytest.raises(ValueError, match="MISSING_REQUIREMENT_TRACE_ENTRIES"):
        requirement_traceability.create_requirement_traceability(
            twin=_twin(),
            requirements=_requirements(),
            references=_references(),
            entries=[_entries()[0]],
            now=NOW,
        )


def test_unknown_or_wrong_stage_reference_fails_closed():
    bad_unknown = _entries()
    bad_unknown[0] = RequirementTraceEntry(
        **{
            **bad_unknown[0].model_dump(mode="python"),
            "links": [
                RequirementTraceLink(
                    stage="CALCULATION",
                    reference_id="calc.missing",
                ),
                RequirementTraceLink(
                    stage="EVIDENCE",
                    reference_id="evidence.grid.test",
                ),
            ],
        }
    )
    with pytest.raises(ValueError, match="UNKNOWN_CANONICAL_TRACE_REFERENCE"):
        requirement_traceability.create_requirement_traceability(
            twin=_twin(),
            requirements=_requirements(),
            references=_references(),
            entries=bad_unknown,
            now=NOW,
        )

    bad_stage = _entries()
    bad_stage[0] = RequirementTraceEntry(
        **{
            **bad_stage[0].model_dump(mode="python"),
            "links": [
                RequirementTraceLink(
                    stage="RESULT",
                    reference_id="calc.grid.voltage",
                ),
                RequirementTraceLink(
                    stage="EVIDENCE",
                    reference_id="evidence.grid.test",
                ),
            ],
        }
    )
    with pytest.raises(ValueError, match="TRACE_REFERENCE_STAGE_MISMATCH"):
        requirement_traceability.create_requirement_traceability(
            twin=_twin(),
            requirements=_requirements(),
            references=_references(),
            entries=bad_stage,
            now=NOW,
        )


def test_cross_tenant_trace_reference_is_rejected():
    with pytest.raises(
        ValidationError,
        match="TRACE_REFERENCE_TENANT_CONTEXT_MISMATCH",
    ):
        CanonicalTraceReferenceIndex(
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            references=[
                _ref(
                    "evidence.foreign",
                    "EVIDENCE",
                    tenant_id="tenant.b",
                )
            ],
        )


def test_compliance_conclusion_requires_trace_evidence_and_review():
    no_evidence_link = _entries()
    no_evidence_link[0] = RequirementTraceEntry(
        requirement_id="req.grid.voltage",
        links=[
            RequirementTraceLink(
                stage="CALCULATION",
                reference_id="calc.grid.voltage",
            )
        ],
        review_evidence_ids=["review.grid.1"],
    )
    with pytest.raises(
        ValueError,
        match="CONCLUDED_REQUIREMENT_REQUIRES_EVIDENCE_TRACE_LINK",
    ):
        requirement_traceability.create_requirement_traceability(
            twin=_twin(),
            requirements=_requirements(),
            references=_references(),
            entries=no_evidence_link,
            now=NOW,
        )

    no_review = _entries()
    no_review[0] = RequirementTraceEntry(
        requirement_id="req.grid.voltage",
        links=[
            RequirementTraceLink(
                stage="EVIDENCE",
                reference_id="evidence.grid.test",
            )
        ],
        review_evidence_ids=[],
    )
    with pytest.raises(
        ValueError,
        match="CONCLUDED_REQUIREMENT_REQUIRES_REVIEW_EVIDENCE",
    ):
        requirement_traceability.create_requirement_traceability(
            twin=_twin(),
            requirements=_requirements(),
            references=_references(),
            entries=no_review,
            now=NOW,
        )


def test_compliance_matrix_keeps_critical_unchecked_requirement_as_blocker():
    matrix = requirement_traceability.materialize_compliance_matrix(
        _snapshot(),
        requirements=_requirements(),
        references=_references(),
    )
    assert matrix["summary"]["release_blocked"] is True
    assert matrix["summary"]["critical_blockers"] == [
        "req.grid.protection"
    ]


def test_traceability_hash_is_deterministic_across_entry_and_link_order():
    left = _snapshot()
    reversed_entries = []
    for item in reversed(left.requirements):
        data = item.model_dump(mode="python")
        data["links"] = list(reversed(data["links"]))
        data["review_evidence_ids"] = list(
            reversed(data["review_evidence_ids"])
        )
        reversed_entries.append(RequirementTraceEntry(**data))

    right = RequirementTraceabilitySnapshot(
        **{
            **left.model_dump(mode="python"),
            "requirements": reversed_entries,
        }
    )
    assert left.semantic_payload() == right.semantic_payload()
    assert left.semantic_hash() == right.semantic_hash()


def test_requirement_trace_revision_round_trip_immutability_and_audit(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _snapshot()
    assert project_delivery_storage.save_requirement_trace_revision(
        db,
        first,
        actor_id="engineer.1",
    ) == first
    assert project_delivery_storage.save_requirement_trace_revision(
        db,
        first,
        actor_id="engineer.1",
    ) == first

    next_entries = _entries()
    next_entries[1] = RequirementTraceEntry(
        **{
            **next_entries[1].model_dump(mode="python"),
            "review_evidence_ids": ["review.protection.1"],
        }
    )
    second = requirement_traceability.revise_requirement_traceability(
        first,
        twin=_twin(),
        requirements=_requirements(),
        references=_references(),
        entries=next_entries,
        now=NOW,
    )
    project_delivery_storage.save_requirement_trace_revision(
        db,
        second,
        actor_id="reviewer.1",
    )

    history = project_delivery_storage.list_requirement_trace_revisions(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        traceability_id=first.traceability_id,
    )
    assert [item.revision for item in history] == [1, 2]
    assert history[0].requirements[1].review_evidence_ids == []
    assert history[1].requirements[1].review_evidence_ids == [
        "review.protection.1"
    ]

    events = project_delivery_storage.list_requirement_trace_audit_events(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        traceability_id=first.traceability_id,
    )
    assert [item.revision for item in events] == [1, 2]
    assert events[0].before_hash is None
    assert events[1].before_hash == first.semantic_hash()
    assert events[1].after_hash == second.semantic_hash()

    conflict = first.model_copy(
        update={
            "requirements": [
                RequirementTraceEntry(
                    **{
                        **first.requirements[0].model_dump(mode="python"),
                        "responsible_party": "engineer.other",
                    }
                ),
                first.requirements[1],
            ]
        }
    )
    with pytest.raises(
        ValueError,
        match="REQUIREMENT_TRACE_REVISION_CONFLICT",
    ):
        project_delivery_storage.save_requirement_trace_revision(
            db,
            conflict,
            actor_id="engineer.2",
        )


def test_requirement_trace_persistence_is_tenant_scoped_below_api(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    snapshot = _snapshot()
    project_delivery_storage.save_requirement_trace_revision(
        db,
        snapshot,
        actor_id="engineer.1",
    )
    assert project_delivery_storage.get_requirement_trace_revision(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        traceability_id=snapshot.traceability_id,
        revision=1,
    ) == snapshot
    assert project_delivery_storage.get_requirement_trace_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        traceability_id=snapshot.traceability_id,
        revision=1,
    ) is None


def test_requirement_trace_persisted_context_is_immutable(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _snapshot()
    project_delivery_storage.save_requirement_trace_revision(
        db,
        first,
        actor_id="engineer.1",
    )
    changed = first.model_copy(
        update={
            "revision": 2,
            "supersedes_revision": 1,
            "site_id": "site.other",
        }
    )
    with pytest.raises(
        ValueError,
        match="REQUIREMENT_TRACE_CANONICAL_CONTEXT_IMMUTABLE",
    ):
        project_delivery_storage.save_requirement_trace_revision(
            db,
            changed,
            actor_id="engineer.2",
        )


def _graph_with_twin_and_downstream() -> KnowledgeGraph:
    twin = _twin()
    return KnowledgeGraph(
        nodes=[
            Node(
                node_id=twin.twin_id,
                type="DIGITAL_TWIN",
                revision=twin.revision,
                input_hash=twin.semantic_hash(),
            ),
            Node(
                node_id="report.compliance",
                type="REPORT",
                revision=1,
            ),
        ],
        edges=[
            Edge(
                source="report.compliance",
                target=twin.twin_id,
                relation="DEPENDS_ON",
            )
        ],
    )


def test_requirement_traceability_integrates_with_existing_knowledge_graph():
    snapshot = _snapshot()
    graph = requirement_traceability.integrate_requirement_traceability_with_knowledge_graph(
        _graph_with_twin_and_downstream(),
        snapshot=snapshot,
        twin=_twin(),
        requirements=_requirements(),
        references=_references(),
    )

    nodes = {node.node_id: node for node in graph.nodes}
    assert nodes[snapshot.traceability_id].type == "REQUIREMENT_TRACEABILITY"
    assert nodes[snapshot.traceability_id].revision == snapshot.revision
    assert nodes[snapshot.traceability_id].input_hash == snapshot.semantic_hash()
    assert nodes["req.grid.voltage"].type == "REQUIREMENT"
    assert nodes["input.grid.voltage"].type == "INPUT"
    assert nodes["calc.grid.voltage"].type == "CALCULATION"
    assert nodes["result.grid.voltage"].type == "RESULT"
    assert nodes["evidence.grid.test"].type == "EVIDENCE"

    edges = {(edge.source, edge.target, edge.relation) for edge in graph.edges}
    assert (
        _twin().twin_id,
        snapshot.traceability_id,
        "DEPENDS_ON",
    ) in edges
    assert (
        snapshot.traceability_id,
        "req.grid.voltage",
        "DEPENDS_ON",
    ) in edges
    assert (
        "req.grid.voltage",
        "evidence.grid.test",
        "DEPENDS_ON",
    ) in edges
    assert (
        snapshot.traceability_id,
        "calc.grid.voltage",
        "DEPENDS_ON",
    ) in edges


def test_trace_reference_change_stales_traceability_twin_and_downstream():
    snapshot = _snapshot()
    graph = requirement_traceability.integrate_requirement_traceability_with_knowledge_graph(
        _graph_with_twin_and_downstream(),
        snapshot=snapshot,
        twin=_twin(),
        requirements=_requirements(),
        references=_references(),
    )

    impact = graph.impact(["calc.grid.voltage"])
    assert snapshot.traceability_id in impact["stale_results"]
    assert _twin().twin_id in impact["stale_results"]
    assert "report.compliance" in impact["stale_results"]

    original = {node.node_id: node for node in graph.nodes}
    assert original[snapshot.traceability_id].stale is False
    assert original[_twin().twin_id].stale is False

    impacted = {node["node_id"]: node for node in impact["graph"]["nodes"]}
    assert impacted[snapshot.traceability_id]["stale"] is True
    assert impacted[_twin().twin_id]["stale"] is True
    assert impacted["report.compliance"]["stale"] is True


def test_canonical_compliance_evidence_change_stales_requirement_and_traceability():
    snapshot = _snapshot()
    graph = requirement_traceability.integrate_requirement_traceability_with_knowledge_graph(
        _graph_with_twin_and_downstream(),
        snapshot=snapshot,
        twin=_twin(),
        requirements=_requirements(),
        references=_references(),
    )

    impact = graph.impact(["evidence.grid.test"])
    assert "req.grid.voltage" in impact["stale_results"]
    assert snapshot.traceability_id in impact["stale_results"]
    assert _twin().twin_id in impact["stale_results"]


def test_requirement_traceability_graph_trace_reaches_requirements_and_references():
    snapshot = _snapshot()
    graph = requirement_traceability.integrate_requirement_traceability_with_knowledge_graph(
        _graph_with_twin_and_downstream(),
        snapshot=snapshot,
        twin=_twin(),
        requirements=_requirements(),
        references=_references(),
    )

    traced = graph.trace(_twin().twin_id)
    assert snapshot.traceability_id in traced
    assert "req.grid.voltage" in traced
    assert "req.grid.protection" in traced
    assert "input.grid.voltage" in traced
    assert "calc.grid.voltage" in traced
    assert "drawing.sld.1" in traced
    assert "asset.relay.1" in traced
    assert "evidence.grid.test" in traced
    assert "review.grid.1" in traced


def test_requirement_traceability_graph_requires_existing_twin_node():
    with pytest.raises(ValueError, match="DIGITAL_TWIN_GRAPH_NODE_REQUIRED"):
        requirement_traceability.integrate_requirement_traceability_with_knowledge_graph(
            KnowledgeGraph(nodes=[], edges=[]),
            snapshot=_snapshot(),
            twin=_twin(),
            requirements=_requirements(),
            references=_references(),
        )


def test_requirement_traceability_graph_rejects_requirement_and_trace_conflicts():
    snapshot = _snapshot()
    twin = _twin()

    requirement_conflict = KnowledgeGraph(
        nodes=[
            Node(
                node_id=twin.twin_id,
                type="DIGITAL_TWIN",
                revision=twin.revision,
                input_hash=twin.semantic_hash(),
            ),
            Node(
                node_id="req.grid.voltage",
                type="REQUIREMENT",
                revision=1,
                input_hash="0" * 64,
            ),
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="REQUIREMENT_GRAPH_NODE_HASH_MISMATCH"):
        requirement_traceability.integrate_requirement_traceability_with_knowledge_graph(
            requirement_conflict,
            snapshot=snapshot,
            twin=twin,
            requirements=_requirements(),
            references=_references(),
        )

    trace_conflict = KnowledgeGraph(
        nodes=[
            Node(
                node_id=twin.twin_id,
                type="DIGITAL_TWIN",
                revision=twin.revision,
                input_hash=twin.semantic_hash(),
            ),
            Node(
                node_id=snapshot.traceability_id,
                type="REQUIREMENT_TRACEABILITY",
                revision=snapshot.revision,
                input_hash="0" * 64,
            ),
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="REQUIREMENT_TRACE_GRAPH_NODE_CONFLICT"):
        requirement_traceability.integrate_requirement_traceability_with_knowledge_graph(
            trace_conflict,
            snapshot=snapshot,
            twin=twin,
            requirements=_requirements(),
            references=_references(),
        )
