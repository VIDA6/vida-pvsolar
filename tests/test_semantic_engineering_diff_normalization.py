from __future__ import annotations

from app.platform.evidence import freeze_revision
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services.semantic_diff import compare_engineering_revisions


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"normalization.r{revision}",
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


def test_c2_stable_id_collection_is_order_insensitive_only_for_known_domain_collection():
    before = {
        "components": [
            {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125},
            {"component_id": "MOD-01", "kind": "MODULE", "power_w": 620},
        ]
    }
    after = {
        "components": [
            {"component_id": "MOD-01", "kind": "MODULE", "power_w": 620},
            {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125},
        ]
    }

    diff = _compare(before, after)

    assert diff.changes == []
    assert diff.before_semantic_hash == diff.after_semantic_hash


def test_c2_order_sensitive_stable_id_sequence_is_not_blindly_sorted():
    before = {
        "subject": {
            "asset_id": "SYSTEM-01",
            "kind": "ASSET",
            "dispatch_sequence": [
                {"component_id": "BESS-01", "kind": "BATTERY"},
                {"component_id": "GEN-01", "kind": "ASSET"},
            ],
        }
    }
    after = {
        "subject": {
            "asset_id": "SYSTEM-01",
            "kind": "ASSET",
            "dispatch_sequence": [
                {"component_id": "GEN-01", "kind": "ASSET"},
                {"component_id": "BESS-01", "kind": "BATTERY"},
            ],
        }
    }

    diff = _compare(before, after)

    assert len(diff.changes) == 1
    assert diff.changes[0].subject_id == "SYSTEM-01"
    assert diff.changes[0].change_type == "CHANGED"
    assert diff.changes[0].before_semantic_hash != diff.changes[0].after_semantic_hash


def test_c2_requirement_trace_review_evidence_order_reuses_existing_semantic_convention():
    before = {
        "requirements": [
            {
                "requirement_id": "req.grid.voltage",
                "status": "COMPLIANT",
                "review_evidence_ids": ["evidence.b", "evidence.a"],
            }
        ]
    }
    after = {
        "requirements": [
            {
                "requirement_id": "req.grid.voltage",
                "status": "COMPLIANT",
                "review_evidence_ids": ["evidence.a", "evidence.b"],
            }
        ]
    }

    diff = _compare(before, after)

    assert diff.changes == []
    assert diff.before_semantic_hash == diff.after_semantic_hash


def test_c2_change_control_evidence_id_order_reuses_existing_semantic_convention():
    before = {
        "changes": [
            {
                "subject_id": "change.1",
                "type": "CHANGE",
                "evidence_ids": ["evidence.2", "evidence.1"],
            }
        ]
    }
    after = {
        "changes": [
            {
                "subject_id": "change.1",
                "type": "CHANGE",
                "evidence_ids": ["evidence.1", "evidence.2"],
            }
        ]
    }

    diff = _compare(before, after)

    assert diff.changes == []
    assert diff.before_semantic_hash == diff.after_semantic_hash


def test_c2_scalar_engineering_sequence_remains_order_sensitive():
    before = {
        "subject": {
            "asset_id": "INV-01",
            "kind": "INVERTER",
            "strings_per_mppt": [2, 1],
        }
    }
    after = {
        "subject": {
            "asset_id": "INV-01",
            "kind": "INVERTER",
            "strings_per_mppt": [1, 2],
        }
    }

    diff = _compare(before, after)

    assert len(diff.changes) == 1
    assert diff.changes[0].subject_id == "INV-01"
    assert diff.changes[0].change_type == "CHANGED"


def test_c2_line_endings_tabs_and_repeated_spaces_are_representation_only_text_changes():
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "notes": "Nominal\tpower\r\n125 kW",
            }
        ]
    }
    after = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "notes": "Nominal power 125   kW",
            }
        ]
    }

    diff = _compare(before, after)

    assert diff.changes == []


def test_c2_display_label_is_semantic_unless_explicitly_declared_representation_only():
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "display_label": "Primary inverter",
            }
        ]
    }
    after = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "display_label": "Backup inverter",
            }
        ]
    }

    diff = _compare(before, after)

    assert len(diff.changes) == 1
    assert diff.changes[0].change_type == "CHANGED"
