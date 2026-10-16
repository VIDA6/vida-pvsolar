from __future__ import annotations

import pytest

from app.platform.evidence import freeze_revision
from app.platform.graph import KnowledgeGraph, Node
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services.semantic_diff import compare_engineering_revisions


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"subject-match.r{revision}",
        revision=revision,
        payload=payload,
    )


def _compare(before: dict, after: dict, *, graph: KnowledgeGraph | None = None):
    return compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=_revision(1, before),
            after=_revision(2, after),
            graph=graph,
        )
    )


def test_c3_requirement_id_is_canonical_subject_identity():
    before = {
        "requirements": [
            {
                "requirement_id": "req.grid.voltage",
                "requirement": "Maintain voltage compliance",
                "status": "NOT_CHECKED",
            }
        ]
    }
    after = {
        "requirements": [
            {
                "requirement_id": "req.grid.voltage",
                "requirement": "Maintain voltage compliance",
                "status": "COMPLIANT",
            }
        ]
    }

    diff = _compare(before, after)

    assert len(diff.changes) == 1
    assert diff.changes[0].subject_id == "req.grid.voltage"
    assert diff.changes[0].subject_type == "REQUIREMENT"
    assert diff.changes[0].change_type == "CHANGED"


def test_c3_reference_id_is_canonical_subject_identity():
    before = {
        "references": [
            {
                "reference_id": "calc.grid.voltage",
                "stage": "CALCULATION",
                "content_hash": "a" * 64,
            }
        ]
    }
    after = {
        "references": [
            {
                "reference_id": "calc.grid.voltage",
                "stage": "CALCULATION",
                "content_hash": "b" * 64,
            }
        ]
    }

    diff = _compare(before, after)

    assert len(diff.changes) == 1
    assert diff.changes[0].subject_id == "calc.grid.voltage"
    assert diff.changes[0].change_type == "CHANGED"


def test_c3_same_mutable_label_does_not_match_different_stable_ids():
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "display_label": "Main inverter",
                "power_kw": 125,
            }
        ]
    }
    after = {
        "components": [
            {
                "component_id": "INV-02",
                "kind": "INVERTER",
                "display_label": "Main inverter",
                "power_kw": 125,
            }
        ]
    }

    diff = _compare(before, after)

    assert [(item.subject_id, item.change_type) for item in diff.changes] == [
        ("INV-01", "REMOVED"),
        ("INV-02", "ADDED"),
    ]


def test_c3_duplicate_stable_subject_id_fails_closed_even_when_payload_is_identical():
    duplicate = {
        "component_id": "INV-01",
        "kind": "INVERTER",
        "power_kw": 125,
    }
    before = {"components": [duplicate, dict(duplicate)]}
    after = {"components": [duplicate]}

    with pytest.raises(ValueError, match="DUPLICATE_STABLE_SUBJECT_ID:INV-01"):
        _compare(before, after)


def test_c3_graph_node_type_is_authoritative_for_graph_backed_subject():
    graph = KnowledgeGraph(
        nodes=[
            Node(
                node_id="INV-01",
                type="INVERTER",
                revision=1,
                input_hash="a" * 64,
            )
        ],
        edges=[],
    )
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "ASSET",
                "power_kw": 125,
            }
        ]
    }
    after = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "ASSET",
                "power_kw": 150,
            }
        ]
    }

    diff = _compare(before, after, graph=graph)

    assert len(diff.changes) == 1
    assert diff.changes[0].subject_id == "INV-01"
    assert diff.changes[0].subject_type == "INVERTER"


def test_c3_semantic_change_without_resolvable_stable_subject_fails_closed():
    before = {
        "title": "Plant A",
        "target_dc_kwp": 100.0,
    }
    after = {
        "title": "Plant A",
        "target_dc_kwp": 120.0,
    }

    with pytest.raises(ValueError, match="SEMANTIC_SUBJECT_ID_REQUIRED"):
        _compare(before, after)
