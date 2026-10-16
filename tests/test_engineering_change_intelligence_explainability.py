from __future__ import annotations

from app.platform.engineering_change_intelligence import EngineeringChangeAssessmentRequest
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
    change_type: str = "CHANGED",
    direct: list[str] | None = None,
    transitive: list[str] | None = None,
    stale: list[str] | None = None,
):
    return SemanticEngineeringChange(
        change_type=change_type,
        subject_id=subject_id,
        subject_type=subject_type,
        before_revision=None if change_type == "ADDED" else 1,
        after_revision=None if change_type == "REMOVED" else 2,
        before_hash=None if change_type == "ADDED" else A,
        after_hash=None if change_type == "REMOVED" else B,
        before_semantic_hash=None if change_type == "ADDED" else C,
        after_semantic_hash=None if change_type == "REMOVED" else D,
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
    types: dict[str, str] | None = None,
    evidence_ids: list[str] | None = None,
):
    from app.services.engineering_change_intelligence import assess_engineering_change

    return assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(changes),
            affected_subject_types=types or {},
            evidence_ids=evidence_ids or [],
        )
    )


def test_d5_provenance_preserves_per_change_revision_and_hashes():
    result = _assess([_change("INV-01")])

    item = result.provenance.changes[0]
    assert item.subject_id == "INV-01"
    assert item.subject_type == "INVERTER"
    assert item.change_type == "CHANGED"
    assert item.before_revision == 1
    assert item.after_revision == 2
    assert item.before_hash == A
    assert item.after_hash == B
    assert item.before_semantic_hash == C
    assert item.after_semantic_hash == D


def test_d5_provenance_preserves_added_and_removed_sides_without_invention():
    result = _assess(
        [
            _change("MOD-NEW", subject_type="MODULE", change_type="ADDED"),
            _change("MOD-OLD", subject_type="MODULE", change_type="REMOVED"),
        ]
    )

    by_id = {item.subject_id: item for item in result.provenance.changes}
    assert by_id["MOD-NEW"].before_revision is None
    assert by_id["MOD-NEW"].before_hash is None
    assert by_id["MOD-OLD"].after_revision is None
    assert by_id["MOD-OLD"].after_hash is None


def test_d5_impact_reason_traces_changed_source_to_affected_target():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            )
        ],
        {"calc.energy": "CALCULATION"},
    )

    reason = next(
        item
        for item in result.reasons
        if item.reason_code == "DIRECT_DEPENDENCY_AFFECTED"
    )
    assert reason.source_subject_ids == ["INV-01"]
    assert reason.subject_ids == ["calc.energy"]
    assert reason.rule_id == "part-d.consume-part-c-impact"


def test_d5_action_reason_matches_structured_action_trace():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            )
        ],
        {"calc.energy": "CALCULATION"},
        evidence_ids=["evidence.change.1"],
    )

    action = next(
        item
        for item in result.recommended_actions
        if item.target_id == "calc.energy"
    )
    reason = next(
        item
        for item in result.reasons
        if item.reason_code == action.reason_code
        and item.kind == "RECOMMENDED_ACTION"
    )

    assert reason.subject_ids == ["calc.energy"]
    assert reason.source_subject_ids == ["INV-01"]
    assert reason.rule_id == action.rule_id
    assert reason.evidence_ids == ["evidence.change.1"]


def test_d5_detected_fact_reason_identifies_the_changed_subject_itself():
    result = _assess([_change("INV-01")])

    reason = next(
        item
        for item in result.reasons
        if item.reason_code == "SEMANTIC_CHANGE_DETECTED"
    )
    assert reason.subject_ids == ["INV-01"]
    assert reason.source_subject_ids == ["INV-01"]
    assert reason.kind == "DETECTED_FACT"


def test_d5_assessment_summary_is_human_readable_and_deterministic():
    first = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            )
        ],
        {"calc.energy": "CALCULATION"},
    )
    second = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            )
        ],
        {"calc.energy": "CALCULATION"},
    )

    assert first.summary
    assert "INV-01" in first.summary
    assert "calc.energy" in first.summary
    assert first.summary == second.summary


def test_d5_explanation_is_structured_not_hidden_reasoning():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            )
        ],
        {"calc.energy": "CALCULATION"},
    )

    serialized = result.model_dump(mode="json")
    assert "chain_of_thought" not in serialized
    assert "reasoning_trace" not in serialized
    assert all(item.reason_code for item in result.reasons)
    assert all(item.kind for item in result.reasons)
