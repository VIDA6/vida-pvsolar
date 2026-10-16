from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.platform.evidence import freeze_revision
from app.platform.semantic_diff import (
    SemanticEngineeringChange,
    SemanticEngineeringDiffRequest,
)
from app.services.semantic_diff import compare_engineering_revisions


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"classification.r{revision}",
        revision=revision,
        payload=payload,
    )


def _compare(before: dict, after: dict):
    return compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=_revision(1, before),
            after=_revision(2, after),
        )
    )


def test_c4_changed_subject_without_local_revision_falls_back_to_revision_snapshot():
    diff = _compare(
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
    )

    change = diff.changes[0]
    assert change.change_type == "CHANGED"
    assert change.before_revision == 1
    assert change.after_revision == 2


def test_c4_added_subject_without_local_revision_uses_after_revision_snapshot():
    diff = _compare(
        {"components": []},
        {
            "components": [
                {"component_id": "INV-02", "kind": "INVERTER", "power_kw": 100}
            ]
        },
    )

    change = diff.changes[0]
    assert change.change_type == "ADDED"
    assert change.before_revision is None
    assert change.after_revision == 2
    assert change.before_hash is None
    assert change.before_semantic_hash is None
    assert change.after_hash is not None
    assert change.after_semantic_hash is not None


def test_c4_removed_subject_without_local_revision_uses_before_revision_snapshot():
    diff = _compare(
        {
            "components": [
                {"component_id": "INV-02", "kind": "INVERTER", "power_kw": 100}
            ]
        },
        {"components": []},
    )

    change = diff.changes[0]
    assert change.change_type == "REMOVED"
    assert change.before_revision == 1
    assert change.after_revision is None
    assert change.before_hash is not None
    assert change.before_semantic_hash is not None
    assert change.after_hash is None
    assert change.after_semantic_hash is None


def test_c4_local_subject_revision_takes_precedence_over_snapshot_revision():
    diff = _compare(
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "kind": "INVERTER",
                    "revision": 7,
                    "power_kw": 125,
                }
            ]
        },
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "kind": "INVERTER",
                    "revision": 8,
                    "power_kw": 150,
                }
            ]
        },
    )

    change = diff.changes[0]
    assert change.before_revision == 7
    assert change.after_revision == 8


def test_c4_mixed_added_removed_changed_classification_is_deterministic():
    before = {
        "components": [
            {"component_id": "INV-03", "kind": "INVERTER", "power_kw": 125},
            {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 100},
        ]
    }
    after = {
        "components": [
            {"component_id": "INV-02", "kind": "INVERTER", "power_kw": 90},
            {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 110},
        ]
    }

    first = _compare(before, after)
    second = _compare(before, after)

    assert [(item.subject_id, item.change_type) for item in first.changes] == [
        ("INV-01", "CHANGED"),
        ("INV-02", "ADDED"),
        ("INV-03", "REMOVED"),
    ]
    assert first.changed_reference_ids == ["INV-01", "INV-02", "INV-03"]
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.semantic_hash() == second.semantic_hash()


def test_c4_change_vocabulary_rejects_legacy_modified_category():
    with pytest.raises(ValidationError):
        SemanticEngineeringChange(
            change_type="MODIFIED",
            subject_id="INV-01",
            subject_type="INVERTER",
            before_revision=1,
            after_revision=2,
            before_hash="a" * 64,
            after_hash="b" * 64,
            before_semantic_hash="c" * 64,
            after_semantic_hash="d" * 64,
        )
