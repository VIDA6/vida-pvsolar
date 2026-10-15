from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.platform.engineering_change_intelligence import (
    EngineeringChangeAction,
    EngineeringChangeAssessmentRequest,
)
from app.platform.semantic_diff import (
    SemanticEngineeringChange,
    SemanticEngineeringDiffResult,
)


A = "a" * 64
B = "b" * 64
C = "c" * 64
D = "d" * 64
E = "e" * 64
F = "f" * 64


def _change(
    subject_id: str,
    *,
    subject_type: str = "INVERTER",
    direct: list[str] | None = None,
    transitive: list[str] | None = None,
    stale: list[str] | None = None,
):
    return SemanticEngineeringChange(
        change_type="CHANGED",
        subject_id=subject_id,
        subject_type=subject_type,
        before_revision=1,
        after_revision=2,
        before_hash=A,
        after_hash=B,
        before_semantic_hash=C,
        after_semantic_hash=D,
        direct_impact=direct or [],
        transitive_impact=transitive or [],
        stale_dependents=stale or [],
    )


def _diff(changes: list[SemanticEngineeringChange]):
    return SemanticEngineeringDiffResult(
        before_revision=1,
        after_revision=2,
        before_hash=A,
        after_hash=B,
        before_semantic_hash=E,
        after_semantic_hash=F,
        structural_changes=[],
        changes=changes,
        changed_reference_ids=sorted(item.subject_id for item in changes),
    )


def _assess(
    changes: list[SemanticEngineeringChange],
    types: dict[str, str],
    *,
    evidence_ids: list[str] | None = None,
):
    from app.services.engineering_change_intelligence import assess_engineering_change

    return assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(changes),
            affected_subject_types=types,
            evidence_ids=evidence_ids or [],
        )
    )


def _action_for(result, target_id: str, action: str):
    return next(
        item
        for item in result.recommended_actions
        if item.target_id == target_id and item.action == action
    )


def test_d4_action_contract_requires_explicit_source_semantic_change():
    with pytest.raises(ValidationError):
        EngineeringChangeAction(
            action="RECALCULATE",
            target_id="calc.energy",
            reason_code="STALE_CALCULATION_REQUIRES_RECALCULATE",
            rule_id="change-control.node-type-action",
        )


def test_d4_action_contract_requires_rule_policy_id():
    with pytest.raises(ValidationError):
        EngineeringChangeAction(
            action="RECALCULATE",
            target_id="calc.energy",
            reason_code="STALE_CALCULATION_REQUIRES_RECALCULATE",
            source_subject_ids=["INV-01"],
        )


@pytest.mark.parametrize(
    ("node_type", "expected_action"),
    [
        ("CALCULATION", "RECALCULATE"),
        ("DRAWING", "REGENERATE"),
        ("REPORT", "REISSUE"),
        ("COMMISSIONING", "RECOMMISSION"),
        ("REQUIREMENT_TRACEABILITY", "REVERIFY"),
    ],
)
def test_d4_reuses_existing_action_vocabulary_for_stale_artifacts(
    node_type,
    expected_action,
):
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["affected.1"],
                stale=["affected.1"],
            )
        ],
        {"affected.1": node_type},
        evidence_ids=["evidence.change.1"],
    )

    action = _action_for(result, "affected.1", expected_action)
    assert action.source_subject_ids == ["INV-01"]
    assert action.rule_id == "change-control.node-type-action"
    assert action.reason_code
    assert action.evidence_ids == ["evidence.change.1"]


def test_d4_changed_subject_review_action_traces_to_itself():
    result = _assess([_change("INV-01")], {})

    action = _action_for(result, "INV-01", "REVIEW")
    assert action.source_subject_ids == ["INV-01"]
    assert action.rule_id == "part-d.semantic-change-review"


def test_d4_non_stale_affected_subject_gets_no_stale_artifact_action():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["report.main"],
                stale=[],
            )
        ],
        {"report.main": "REPORT"},
    )

    assert not any(
        item.target_id == "report.main"
        for item in result.recommended_actions
    )


def test_d4_unknown_affected_type_gets_no_invented_action():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["artifact.unknown"],
                stale=["artifact.unknown"],
            )
        ],
        {},
    )

    assert result.state == "UNRESOLVED"
    assert not any(
        item.target_id == "artifact.unknown"
        for item in result.recommended_actions
    )


def test_d4_same_stale_target_aggregates_all_source_changed_subjects():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            ),
            _change(
                "MOD-01",
                subject_type="MODULE",
                transitive=["calc.energy"],
                stale=["calc.energy"],
            ),
        ],
        {"calc.energy": "CALCULATION"},
    )

    action = _action_for(result, "calc.energy", "RECALCULATE")
    assert action.source_subject_ids == ["INV-01", "MOD-01"]


def test_d4_action_output_is_deterministic_across_change_order():
    first = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            ),
            _change(
                "MOD-01",
                subject_type="MODULE",
                transitive=["calc.energy"],
                stale=["calc.energy"],
            ),
        ],
        {"calc.energy": "CALCULATION"},
    )
    second = _assess(
        [
            _change(
                "MOD-01",
                subject_type="MODULE",
                transitive=["calc.energy"],
                stale=["calc.energy"],
            ),
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            ),
        ],
        {"calc.energy": "CALCULATION"},
    )

    assert first.recommended_actions == second.recommended_actions
    assert first.semantic_hash() == second.semantic_hash()
