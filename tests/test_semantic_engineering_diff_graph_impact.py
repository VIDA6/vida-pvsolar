from __future__ import annotations

import pytest

from app.platform.evidence import freeze_revision
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services.semantic_diff import compare_engineering_revisions


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"graph-impact.r{revision}",
        revision=revision,
        payload=payload,
    )


def _graph() -> KnowledgeGraph:
    return KnowledgeGraph(
        nodes=[
            Node(
                node_id="INV-01",
                type="INVERTER",
                revision=1,
                input_hash="a" * 64,
            ),
            Node(
                node_id="calc.inverter",
                type="CALCULATION",
                revision=1,
                input_hash="b" * 64,
            ),
            Node(
                node_id="result.energy",
                type="RESULT",
                revision=1,
                input_hash="c" * 64,
            ),
            Node(
                node_id="report.main",
                type="REPORT",
                revision=1,
                input_hash="d" * 64,
            ),
        ],
        edges=[
            Edge(
                source="calc.inverter",
                target="INV-01",
                relation="DEPENDS_ON",
            ),
            Edge(
                source="result.energy",
                target="calc.inverter",
                relation="DEPENDS_ON",
            ),
            Edge(
                source="report.main",
                target="result.energy",
                relation="DEPENDS_ON",
            ),
        ],
    )


def _request(
    before: dict,
    after: dict,
    *,
    graph: KnowledgeGraph | None,
):
    return SemanticEngineeringDiffRequest(
        before=_revision(1, before),
        after=_revision(2, after),
        graph=graph,
    )


def test_c5_changed_subject_preserves_existing_direct_transitive_and_stale_impact():
    diff = compare_engineering_revisions(
        _request(
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125}
                ]
            },
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 150}
                ]
            },
            graph=_graph(),
        )
    )

    change = diff.changes[0]
    assert change.direct_impact == ["calc.inverter"]
    assert change.transitive_impact == ["report.main", "result.energy"]
    assert change.stale_dependents == [
        "calc.inverter",
        "report.main",
        "result.energy",
    ]


def test_c5_supplied_graph_unknown_changed_subject_fails_closed_via_graph_contract():
    with pytest.raises(ValueError, match="Unknown changed node"):
        compare_engineering_revisions(
            _request(
                {
                    "components": [
                        {"component_id": "INV-02", "kind": "INVERTER", "power_kw": 100}
                    ]
                },
                {
                    "components": [
                        {"component_id": "INV-02", "kind": "INVERTER", "power_kw": 110}
                    ]
                },
                graph=_graph(),
            )
        )


def test_c5_no_graph_leaves_impact_fields_empty_without_inventing_dependencies():
    diff = compare_engineering_revisions(
        _request(
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125}
                ]
            },
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 150}
                ]
            },
            graph=None,
        )
    )

    change = diff.changes[0]
    assert change.direct_impact == []
    assert change.transitive_impact == []
    assert change.stale_dependents == []


def test_c5_semantic_diff_does_not_mutate_original_knowledge_graph():
    graph = _graph()
    before_state = graph.model_dump(mode="json")

    compare_engineering_revisions(
        _request(
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125}
                ]
            },
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 150}
                ]
            },
            graph=graph,
        )
    )

    assert graph.model_dump(mode="json") == before_state
    assert all(node.stale is False for node in graph.nodes)


def test_c5_impact_payload_is_consumed_exactly_from_knowledge_graph(monkeypatch):
    graph = _graph()

    def sentinel(self, changed_ids):
        assert changed_ids == ["INV-01"]
        return {
            "changed_inputs": ["INV-01"],
            "direct_dependencies": ["direct.from.graph"],
            "transitive_dependencies": ["transitive.from.graph"],
            "stale_results": ["stale.from.graph"],
            "required_recalculation": ["ignored.by.semantic.diff"],
            "graph": self.model_dump(mode="python"),
            "recalculation_policy": "existing graph policy",
        }

    monkeypatch.setattr(KnowledgeGraph, "impact", sentinel)

    diff = compare_engineering_revisions(
        _request(
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125}
                ]
            },
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 150}
                ]
            },
            graph=graph,
        )
    )

    change = diff.changes[0]
    assert change.direct_impact == ["direct.from.graph"]
    assert change.transitive_impact == ["transitive.from.graph"]
    assert change.stale_dependents == ["stale.from.graph"]


def test_c5_removed_graph_backed_subject_also_requests_dependency_impact():
    diff = compare_engineering_revisions(
        _request(
            {
                "components": [
                    {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125}
                ]
            },
            {"components": []},
            graph=_graph(),
        )
    )

    change = diff.changes[0]
    assert change.change_type == "REMOVED"
    assert change.direct_impact == ["calc.inverter"]
    assert "report.main" in change.stale_dependents
