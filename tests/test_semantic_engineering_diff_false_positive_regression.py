from __future__ import annotations

from app.platform.evidence import freeze_revision
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services.semantic_diff import compare_engineering_revisions


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"false-positive.r{revision}",
        revision=revision,
        payload=payload,
    )


def _compare(
    before: dict,
    after: dict,
    *,
    representation_only_fields: set[str] | None = None,
):
    return compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=_revision(1, before),
            after=_revision(2, after),
            representation_only_fields=representation_only_fields or set(),
        )
    )


def test_c6_raw_structural_difference_does_not_imply_engineering_difference():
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

    assert diff.structural_changes
    assert diff.before_hash != diff.after_hash
    assert diff.before_semantic_hash == diff.after_semantic_hash
    assert diff.changes == []


def test_c6_whitespace_only_text_change_can_be_structural_but_not_semantic():
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "notes": "Nominal power 125 kW",
            }
        ]
    }
    after = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "notes": "  Nominal\t power\r\n125   kW ",
            }
        ]
    }

    diff = _compare(before, after)

    assert diff.structural_changes
    assert diff.before_hash != diff.after_hash
    assert diff.before_semantic_hash == diff.after_semantic_hash
    assert diff.changes == []


def test_c6_dict_key_order_has_identical_raw_canonical_hash_and_no_semantic_change():
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "power_kw": 125,
            }
        ]
    }
    after = {
        "components": [
            {
                "power_kw": 125,
                "kind": "INVERTER",
                "component_id": "INV-01",
            }
        ]
    }

    diff = _compare(before, after)

    # freeze_revision already canonicalizes dictionary key ordering.
    assert diff.before_hash == diff.after_hash
    assert diff.structural_changes == []
    assert diff.before_semantic_hash == diff.after_semantic_hash
    assert diff.changes == []


def test_c6_revision_only_change_is_not_engineering_change():
    payload = {
        "components": [
            {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125}
        ]
    }

    diff = _compare(payload, payload)

    assert diff.before_revision == 1
    assert diff.after_revision == 2
    assert diff.before_hash == diff.after_hash
    assert diff.before_semantic_hash == diff.after_semantic_hash
    assert diff.changes == []


def test_c6_explicit_representation_field_can_change_raw_hash_without_semantic_change():
    before = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "display_label": "Primary inverter",
                "power_kw": 125,
            }
        ]
    }
    after = {
        "components": [
            {
                "component_id": "INV-01",
                "kind": "INVERTER",
                "display_label": "INV 01 / Primary",
                "power_kw": 125,
            }
        ]
    }

    diff = _compare(
        before,
        after,
        representation_only_fields={"display_label"},
    )

    assert diff.structural_changes
    assert diff.before_hash != diff.after_hash
    assert diff.before_semantic_hash == diff.after_semantic_hash
    assert diff.changes == []


def test_c6_order_sensitive_engineering_sequence_is_still_a_real_change():
    before = {
        "asset": {
            "asset_id": "SYSTEM-01",
            "kind": "ASSET",
            "dispatch_sequence": ["BESS-01", "GEN-01"],
        }
    }
    after = {
        "asset": {
            "asset_id": "SYSTEM-01",
            "kind": "ASSET",
            "dispatch_sequence": ["GEN-01", "BESS-01"],
        }
    }

    diff = _compare(before, after)

    assert len(diff.changes) == 1
    assert diff.changes[0].subject_id == "SYSTEM-01"
    assert diff.changes[0].change_type == "CHANGED"
    assert diff.before_semantic_hash != diff.after_semantic_hash
