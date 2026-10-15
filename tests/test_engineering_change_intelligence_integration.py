from __future__ import annotations

from app.platform.engineering_change_intelligence import EngineeringChangeAssessmentRequest
from app.platform.evidence import freeze_revision
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services.engineering_change_intelligence import assess_engineering_change
from app.services.semantic_diff import compare_engineering_revisions


def _graph() -> KnowledgeGraph:
    return KnowledgeGraph(
        nodes=[
            Node(node_id="INV-01", type="INVERTER", revision=2),
            Node(node_id="calc.energy", type="CALCULATION", revision=1),
            Node(node_id="report.main", type="REPORT", revision=1),
        ],
        edges=[
            Edge(
                source="calc.energy",
                target="INV-01",
                relation="DEPENDS_ON",
            ),
            Edge(
                source="report.main",
                target="calc.energy",
                relation="DEPENDS_ON",
            ),
        ],
    )


def _types(graph: KnowledgeGraph) -> dict[str, str]:
    return {node.node_id: node.type for node in graph.nodes}


def test_d7_real_revision_to_part_c_to_part_d_chain():
    graph = _graph()
    before = freeze_revision(
        "design.integration",
        1,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 100,
                }
            ]
        },
    )
    after = freeze_revision(
        "design.integration",
        2,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 125,
                }
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=before,
            after=after,
            graph=graph,
        )
    )
    result = assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=diff,
            affected_subject_types=_types(graph),
            evidence_ids=["evidence.change.review"],
        )
    )

    assert result.changed_subject_ids == ["INV-01"]
    assert result.stale_artifacts == ["calc.energy", "report.main"]
    assert result.recalculation_required is True
    assert any(
        item.action == "RECALCULATE" and item.target_id == "calc.energy"
        for item in result.recommended_actions
    )
    assert any(
        item.action == "REISSUE" and item.target_id == "report.main"
        for item in result.recommended_actions
    )


def test_d7_part_d_preserves_real_part_c_revision_and_hash_provenance():
    graph = _graph()
    before = freeze_revision(
        "design.provenance",
        1,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 100,
                }
            ]
        },
    )
    after = freeze_revision(
        "design.provenance",
        2,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 125,
                }
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=before,
            after=after,
            graph=graph,
        )
    )
    result = assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=diff,
            affected_subject_types=_types(graph),
        )
    )

    assert result.provenance.before_revision == diff.before_revision
    assert result.provenance.after_revision == diff.after_revision
    assert result.provenance.before_hash == before.payload_hash
    assert result.provenance.after_hash == after.payload_hash
    assert result.provenance.before_semantic_hash == diff.before_semantic_hash
    assert result.provenance.after_semantic_hash == diff.after_semantic_hash

    item = result.provenance.changes[0]
    assert item.subject_id == "INV-01"
    assert item.before_hash == diff.changes[0].before_hash
    assert item.after_hash == diff.changes[0].after_hash


def test_d7_part_d_consumes_part_c_impact_without_second_graph_traversal(monkeypatch):
    graph = _graph()
    before = freeze_revision(
        "design.no-retraverse",
        1,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 100,
                }
            ]
        },
    )
    after = freeze_revision(
        "design.no-retraverse",
        2,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 125,
                }
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=before,
            after=after,
            graph=graph,
        )
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("PART_D_MUST_NOT_RETRAVERSE_GRAPH")

    monkeypatch.setattr(KnowledgeGraph, "impact", forbidden)

    result = assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=diff,
            affected_subject_types=_types(graph),
        )
    )

    assert result.stale_artifacts == ["calc.energy", "report.main"]


def test_d7_requirement_change_integrates_with_reverify_and_compliance_review():
    graph = KnowledgeGraph(
        nodes=[
            Node(node_id="REQ-01", type="REQUIREMENT", revision=2),
            Node(
                node_id="trace.grid",
                type="REQUIREMENT_TRACEABILITY",
                revision=1,
            ),
        ],
        edges=[
            Edge(
                source="trace.grid",
                target="REQ-01",
                relation="DEPENDS_ON",
            )
        ],
    )
    before = freeze_revision(
        "requirements.integration",
        1,
        {
            "requirements": [
                {
                    "requirement_id": "REQ-01",
                    "type": "REQUIREMENT",
                    "requirement": "PF >= 0.90",
                }
            ]
        },
    )
    after = freeze_revision(
        "requirements.integration",
        2,
        {
            "requirements": [
                {
                    "requirement_id": "REQ-01",
                    "type": "REQUIREMENT",
                    "requirement": "PF >= 0.95",
                }
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=before,
            after=after,
            graph=graph,
        )
    )
    result = assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=diff,
            affected_subject_types=_types(graph),
        )
    )

    assert result.changed_subject_ids == ["REQ-01"]
    assert result.compliance_review_required is True
    assert result.revalidation_required is True
    assert any(
        item.action == "REVERIFY" and item.target_id == "trace.grid"
        for item in result.recommended_actions
    )

    serialized = str(result.model_dump(mode="json"))
    assert "COMPLIANT" not in serialized
    assert "NON_COMPLIANT" not in serialized


def test_d7_normalized_no_change_remains_no_material_through_full_chain():
    before = freeze_revision(
        "design.normalized",
        1,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "description": "Main   inverter",
                }
            ]
        },
    )
    after = freeze_revision(
        "design.normalized",
        2,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "description": "Main inverter",
                }
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=before,
            after=after,
        )
    )
    result = assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=diff,
        )
    )

    assert diff.structural_changes
    assert diff.changes == []
    assert result.state == "NO_MATERIAL_CHANGE"
    assert result.significance == "NON_MATERIAL"
    assert result.recommended_actions == []


def test_d7_real_part_c_output_produces_deterministic_part_d_assessment():
    graph = _graph()
    before = freeze_revision(
        "design.deterministic",
        1,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 100,
                }
            ]
        },
    )
    after = freeze_revision(
        "design.deterministic",
        2,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "type": "INVERTER",
                    "rated_power_kw": 125,
                }
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=before,
            after=after,
            graph=graph,
        )
    )
    request = EngineeringChangeAssessmentRequest(
        source_diff=diff,
        affected_subject_types=_types(graph),
    )

    first = assess_engineering_change(request)
    second = assess_engineering_change(request)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.semantic_hash() == second.semantic_hash()
