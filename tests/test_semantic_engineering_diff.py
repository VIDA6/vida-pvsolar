from __future__ import annotations

from app.platform.evidence import freeze_revision
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services.semantic_diff import compare_engineering_revisions


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"project.diff.r{revision}",
        revision=revision,
        payload=payload,
    )


def test_reordering_stable_id_collection_is_not_a_semantic_change():
    before = _revision(
        1,
        {
            "components": [
                {"component_id": "MOD-01", "kind": "MODULE", "power_w": 620},
                {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125},
            ]
        },
    )
    after = _revision(
        2,
        {
            "components": [
                {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125},
                {"component_id": "MOD-01", "kind": "MODULE", "power_w": 620},
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(before=before, after=after)
    )

    # Structural revision comparison still sees array-position differences.
    assert diff.structural_changes
    # Semantic Engineering Diff suppresses that representation-only noise.
    assert diff.changes == []
    assert diff.changed_reference_ids == []
    assert diff.before_hash != diff.after_hash
    assert diff.before_semantic_hash == diff.after_semantic_hash


def test_changed_stable_entity_preserves_structural_paths_and_one_semantic_change():
    before = _revision(
        1,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "kind": "INVERTER",
                    "power_kw": 125,
                    "revision": 1,
                },
            ]
        },
    )
    after = _revision(
        2,
        {
            "components": [
                {
                    "component_id": "INV-01",
                    "kind": "INVERTER",
                    "power_kw": 150,
                    "revision": 2,
                },
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(before=before, after=after)
    )

    structural_paths = {item["path"] for item in diff.structural_changes}
    # Existing revision_diff() recurses dictionaries but treats lists as
    # structural values, so a changed component list is reported at the
    # collection path rather than synthesizing index-level semantic paths.
    assert structural_paths == {"/components"}

    assert len(diff.changes) == 1
    change = diff.changes[0]
    assert change.change_type == "CHANGED"
    assert change.subject_id == "INV-01"
    assert change.before_revision == 1
    assert change.after_revision == 2
    assert change.before_hash != change.after_hash
    assert change.before_semantic_hash != change.after_semantic_hash
    assert diff.changed_reference_ids == ["INV-01"]


def test_added_and_removed_stable_entities_are_classified_without_index_noise():
    before = _revision(
        1,
        {
            "assets": [
                {"asset_id": "BESS-01", "kind": "BATTERY"},
                {"asset_id": "INV-01", "kind": "INVERTER"},
            ]
        },
    )
    after = _revision(
        2,
        {
            "assets": [
                {"asset_id": "INV-01", "kind": "INVERTER"},
                {"asset_id": "BESS-02", "kind": "BATTERY"},
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(before=before, after=after)
    )

    by_id = {item.subject_id: item for item in diff.changes}
    assert by_id["BESS-01"].change_type == "REMOVED"
    assert by_id["BESS-02"].change_type == "ADDED"
    assert by_id["BESS-01"].before_hash is not None
    assert by_id["BESS-01"].after_hash is None
    assert by_id["BESS-02"].before_hash is None
    assert by_id["BESS-02"].after_hash is not None
    assert diff.changed_reference_ids == ["BESS-01", "BESS-02"]


def test_scalar_and_ordered_scalar_list_changes_remain_semantic_inside_stable_subject():
    before = _revision(
        1,
        {
            "study": {
                "study_id": "study.pv",
                "target_dc_kwp": 100.0,
                "strings_per_mppt": [2, 1],
            }
        },
    )
    after = _revision(
        2,
        {
            "study": {
                "study_id": "study.pv",
                "target_dc_kwp": 120.0,
                "strings_per_mppt": [1, 2],
            }
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(before=before, after=after)
    )

    structural_paths = {item["path"] for item in diff.structural_changes}
    assert "/study/target_dc_kwp" in structural_paths
    # Existing revision_diff() reports list replacement at the list field.
    assert "/study/strings_per_mppt" in structural_paths

    assert len(diff.changes) == 1
    assert diff.changes[0].subject_id == "study.pv"
    assert diff.changes[0].change_type == "CHANGED"


def test_semantic_diff_is_deterministic():
    before = _revision(
        1,
        {
            "components": [
                {"component_id": "INV-02", "kind": "INVERTER", "power_kw": 100},
                {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125},
            ]
        },
    )
    after = _revision(
        2,
        {
            "components": [
                {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 150},
                {"component_id": "INV-02", "kind": "INVERTER", "power_kw": 100},
            ]
        },
    )
    request = SemanticEngineeringDiffRequest(before=before, after=after)

    first = compare_engineering_revisions(request)
    second = compare_engineering_revisions(request)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.semantic_hash() == second.semantic_hash()
    assert first.changed_reference_ids == ["INV-01"]
