from __future__ import annotations

import pytest

from app.platform.evidence import freeze_revision
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.reproducibility import sha256_structured
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services import semantic_diff


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"project.semantic.r{revision}",
        revision=revision,
        payload=payload,
    )


def _component(
    component_id: str,
    *,
    kind: str = "INVERTER",
    revision: int = 1,
    power_kw: float = 125.0,
    display_label: str | None = None,
    notes: str | None = None,
):
    row = {
        "component_id": component_id,
        "kind": kind,
        "revision": revision,
        "power_kw": power_kw,
    }
    if display_label is not None:
        row["display_label"] = display_label
    if notes is not None:
        row["notes"] = notes
    return row


def _request(
    before_payload: dict,
    after_payload: dict,
    *,
    before_revision: int = 1,
    after_revision: int = 2,
    graph: KnowledgeGraph | None = None,
    representation_only_fields: set[str] | None = None,
):
    return SemanticEngineeringDiffRequest(
        before=_revision(before_revision, before_payload),
        after=_revision(after_revision, after_payload),
        graph=graph,
        representation_only_fields=representation_only_fields or set(),
    )


def _compare(*args, **kwargs):
    return semantic_diff.compare_engineering_revisions(_request(*args, **kwargs))


def _impact_graph() -> KnowledgeGraph:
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
                node_id="report.main",
                type="REPORT",
                revision=1,
                input_hash="c" * 64,
            ),
        ],
        edges=[
            Edge(
                source="calc.inverter",
                target="INV-01",
                relation="DEPENDS_ON",
            ),
            Edge(
                source="report.main",
                target="calc.inverter",
                relation="DEPENDS_ON",
            ),
        ],
    )


def test_c1_01_new_stable_subject_id_is_added():
    diff = _compare(
        {"components": [_component("INV-01")]},
        {
            "components": [
                _component("INV-01"),
                _component("INV-02", power_kw=100),
            ]
        },
    )

    assert [(item.subject_id, item.change_type) for item in diff.changes] == [
        ("INV-02", "ADDED")
    ]
    assert diff.changes[0].subject_type == "INVERTER"
    assert diff.changes[0].before_revision is None
    assert diff.changes[0].after_revision == 1


def test_c1_02_missing_previous_subject_is_removed():
    diff = _compare(
        {
            "components": [
                _component("INV-01"),
                _component("INV-02", power_kw=100),
            ]
        },
        {"components": [_component("INV-01")]},
    )

    assert [(item.subject_id, item.change_type) for item in diff.changes] == [
        ("INV-02", "REMOVED")
    ]
    assert diff.changes[0].before_revision == 1
    assert diff.changes[0].after_revision is None


def test_c1_03_same_stable_subject_with_changed_meaning_is_changed():
    diff = _compare(
        {"components": [_component("INV-01", power_kw=125)]},
        {"components": [_component("INV-01", power_kw=150)]},
    )

    assert len(diff.changes) == 1
    change = diff.changes[0]
    assert change.subject_id == "INV-01"
    assert change.change_type == "CHANGED"
    assert change.before_semantic_hash != change.after_semantic_hash


def test_c1_04_whitespace_only_change_is_not_semantic():
    diff = _compare(
        {
            "components": [
                _component(
                    "INV-01",
                    notes="Nominal power 125 kW",
                )
            ]
        },
        {
            "components": [
                _component(
                    "INV-01",
                    notes="  Nominal   power 125 kW  ",
                )
            ]
        },
    )

    assert diff.changes == []


def test_c1_05_dictionary_formatting_and_key_order_are_not_semantic():
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "revision": 1,
                "power_kw": 125.0,
            }
        ]
    }
    after = {
        "components": [
            {
                "power_kw": 125.0,
                "revision": 1,
                "kind": "INVERTER",
                "component_id": "INV-01",
            }
        ]
    }

    diff = _compare(before, after)

    assert diff.changes == []


def test_c1_06_irrelevant_ordering_of_stable_id_collection_is_not_semantic():
    diff = _compare(
        {
            "components": [
                _component("INV-01"),
                _component("MOD-01", kind="MODULE", power_kw=0.62),
            ]
        },
        {
            "components": [
                _component("MOD-01", kind="MODULE", power_kw=0.62),
                _component("INV-01"),
            ]
        },
    )

    assert diff.changes == []


def test_c1_07_revision_only_change_is_not_semantic():
    diff = _compare(
        {"components": [_component("INV-01")]},
        {"components": [_component("INV-01")]},
        before_revision=1,
        after_revision=2,
    )

    assert diff.before_revision == 1
    assert diff.after_revision == 2
    assert diff.changes == []
    assert diff.before_semantic_hash == diff.after_semantic_hash


def test_c1_08_changed_result_preserves_before_and_after_hashes():
    before_subject = _component("INV-01", power_kw=125)
    after_subject = _component("INV-01", power_kw=150)

    diff = _compare(
        {"components": [before_subject]},
        {"components": [after_subject]},
    )

    change = diff.changes[0]
    assert change.before_hash == sha256_structured(before_subject)
    assert change.after_hash == sha256_structured(after_subject)
    assert change.before_hash != change.after_hash


def test_c1_09_changed_result_preserves_subject_revisions():
    diff = _compare(
        {"components": [_component("INV-01", revision=3, power_kw=125)]},
        {"components": [_component("INV-01", revision=4, power_kw=150)]},
    )

    change = diff.changes[0]
    assert change.before_revision == 3
    assert change.after_revision == 4


def test_c1_10_semantic_change_requests_existing_graph_impact(monkeypatch):
    graph = _impact_graph()
    called = []
    original = KnowledgeGraph.impact

    def spy(self, changed_ids):
        called.append(list(changed_ids))
        return original(self, changed_ids)

    monkeypatch.setattr(KnowledgeGraph, "impact", spy)

    diff = _compare(
        {"components": [_component("INV-01", power_kw=125)]},
        {"components": [_component("INV-01", power_kw=150)]},
        graph=graph,
    )

    assert called == [["INV-01"]]
    assert diff.changes[0].subject_id == "INV-01"


def test_c1_11_result_contains_existing_graph_impact_information():
    diff = _compare(
        {"components": [_component("INV-01", power_kw=125)]},
        {"components": [_component("INV-01", power_kw=150)]},
        graph=_impact_graph(),
    )

    change = diff.changes[0]
    assert change.direct_impact == ["calc.inverter"]
    assert change.transitive_impact == ["report.main"]
    assert change.stale_dependents == ["calc.inverter", "report.main"]


def test_c1_12_semantic_diff_does_not_replace_graph_traversal(monkeypatch):
    graph = _impact_graph()

    def sentinel_impact(self, changed_ids):
        assert changed_ids == ["INV-01"]
        return {
            "changed_inputs": ["INV-01"],
            "direct_dependencies": ["sentinel.direct"],
            "transitive_dependencies": ["sentinel.transitive"],
            "stale_results": ["sentinel.stale"],
            "required_recalculation": ["sentinel.required"],
            "graph": self.model_dump(mode="python"),
            "recalculation_policy": "sentinel",
        }

    monkeypatch.setattr(KnowledgeGraph, "impact", sentinel_impact)

    diff = _compare(
        {"components": [_component("INV-01", power_kw=125)]},
        {"components": [_component("INV-01", power_kw=150)]},
        graph=graph,
    )

    change = diff.changes[0]
    assert change.direct_impact == ["sentinel.direct"]
    assert change.transitive_impact == ["sentinel.transitive"]
    assert change.stale_dependents == ["sentinel.stale"]


def test_c1_13_semantic_diff_consumes_existing_revision_diff(monkeypatch):
    calls = []
    original = semantic_diff.revision_diff

    def spy(before, after):
        calls.append((before.revision, after.revision))
        return original(before, after)

    monkeypatch.setattr(semantic_diff, "revision_diff", spy)

    _compare(
        {"components": [_component("INV-01", power_kw=125)]},
        {"components": [_component("INV-01", power_kw=150)]},
    )

    assert calls == [(1, 2)]


def test_c1_14_display_label_rename_does_not_change_subject_identity_when_declared_representation_only():
    diff = _compare(
        {
            "components": [
                _component(
                    "INV-01",
                    display_label="Main inverter",
                )
            ]
        },
        {
            "components": [
                _component(
                    "INV-01",
                    display_label="INV 01 — Main",
                )
            ]
        },
        representation_only_fields={"display_label"},
    )

    assert diff.changes == []


def test_c1_15_identical_semantic_hash_with_different_raw_hash_is_not_change():
    before_subject = _component(
        "INV-01",
        display_label="Main inverter",
    )
    after_subject = _component(
        "INV-01",
        display_label="INV 01 — Main",
    )

    assert sha256_structured(before_subject) != sha256_structured(after_subject)

    diff = _compare(
        {"components": [before_subject]},
        {"components": [after_subject]},
        representation_only_fields={"display_label"},
    )

    assert diff.before_hash != diff.after_hash
    assert diff.before_semantic_hash == diff.after_semantic_hash
    assert diff.changes == []


def test_c1_16_changed_semantic_hash_for_same_stable_subject_is_changed():
    diff = _compare(
        {"components": [_component("INV-01", power_kw=125)]},
        {"components": [_component("INV-01", power_kw=150)]},
    )

    change = diff.changes[0]
    assert change.subject_id == "INV-01"
    assert change.before_semantic_hash != change.after_semantic_hash
    assert change.change_type == "CHANGED"
