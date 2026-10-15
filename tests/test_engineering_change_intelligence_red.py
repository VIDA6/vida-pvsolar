from __future__ import annotations

import pytest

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
        before_semantic_hash=E if changes else C,
        after_semantic_hash=F if changes else C,
        structural_changes=[],
        changes=changes,
        changed_reference_ids=sorted(item.subject_id for item in changes),
    )


def _assess(request: EngineeringChangeAssessmentRequest):
    # Deliberately imported lazily so D1 contract tests collect independently.
    # D1 RED is expected because the Part D service does not exist yet.
    from app.services.engineering_change_intelligence import assess_engineering_change

    return assess_engineering_change(request)


def test_d1_no_material_semantic_changes_returns_no_action_assessment():
    result = _assess(EngineeringChangeAssessmentRequest(source_diff=_diff([])))

    assert result.state == "NO_MATERIAL_CHANGE"
    assert result.significance == "NON_MATERIAL"
    assert result.changed_subject_ids == []
    assert result.recommended_actions == []
    assert result.review_required is False


def test_d1_single_material_change_preserves_changed_subject():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff([_change("INV-01")]),
        )
    )

    assert result.state in {"ASSESSED", "UNRESOLVED"}
    assert result.changed_subject_ids == ["INV-01"]
    assert result.provenance.changed_subject_ids == ["INV-01"]


def test_d1_multiple_changed_subjects_are_deterministic():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [
                    _change("MOD-01", subject_type="MODULE"),
                    _change("INV-01"),
                ]
            )
        )
    )

    assert result.changed_subject_ids == ["INV-01", "MOD-01"]


def test_d1_direct_dependency_is_consumed_from_part_c_not_recomputed():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [
                    _change(
                        "INV-01",
                        direct=["calc.energy"],
                        stale=["calc.energy"],
                    )
                ]
            ),
            affected_subject_types={"calc.energy": "CALCULATION"},
        )
    )

    affected = {item.subject_id: item for item in result.affected_subjects}
    assert affected["calc.energy"].impact == "DIRECT"
    assert affected["calc.energy"].stale is True


def test_d1_transitive_stale_dependency_is_preserved():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [
                    _change(
                        "INV-01",
                        direct=["calc.energy"],
                        transitive=["report.main"],
                        stale=["calc.energy", "report.main"],
                    )
                ]
            ),
            affected_subject_types={
                "calc.energy": "CALCULATION",
                "report.main": "REPORT",
            },
        )
    )

    affected = {item.subject_id: item for item in result.affected_subjects}
    assert affected["report.main"].impact == "TRANSITIVE"
    assert result.stale_artifacts == ["calc.energy", "report.main"]


def test_d1_missing_affected_type_is_unresolved_not_fabricated():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [
                    _change(
                        "INV-01",
                        direct=["artifact.unknown"],
                        stale=["artifact.unknown"],
                    )
                ]
            ),
        )
    )

    assert result.state == "UNRESOLVED"
    assert result.confidence == "UNKNOWN"
    assert result.unknowns
    assert all(item.subject_type is None for item in result.affected_subjects)


def test_d1_recalculation_indication_reuses_existing_action_vocabulary():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [
                    _change(
                        "INV-01",
                        direct=["calc.energy"],
                        stale=["calc.energy"],
                    )
                ]
            ),
            affected_subject_types={"calc.energy": "CALCULATION"},
        )
    )

    assert result.recalculation_required is True
    assert any(
        item.action == "RECALCULATE" and item.target_id == "calc.energy"
        for item in result.recommended_actions
    )


def test_d1_revalidation_indication_uses_existing_reverify_action():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [
                    _change(
                        "req.grid",
                        subject_type="REQUIREMENT",
                        direct=["trace.grid"],
                        stale=["trace.grid"],
                    )
                ]
            ),
            affected_subject_types={"trace.grid": "REQUIREMENT_TRACEABILITY"},
        )
    )

    assert result.revalidation_required is True
    assert any(item.action == "REVERIFY" for item in result.recommended_actions)


def test_d1_compliance_review_never_infers_compliance_conclusion():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [_change("req.grid", subject_type="REQUIREMENT")]
            ),
        )
    )

    assert result.compliance_review_required is True
    serialized = result.model_dump(mode="json")
    assert "COMPLIANT" not in str(serialized)
    assert "NON_COMPLIANT" not in str(serialized)


def test_d1_nontrivial_assessment_has_structured_explainability_and_provenance():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(
                [
                    _change(
                        "INV-01",
                        direct=["calc.energy"],
                        stale=["calc.energy"],
                    )
                ]
            ),
            affected_subject_types={"calc.energy": "CALCULATION"},
            evidence_ids=["evidence.change.1"],
        )
    )

    assert result.reasons
    assert all(item.reason_code for item in result.reasons)
    assert result.provenance.source_diff_hash == _diff(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            )
        ]
    ).semantic_hash()
    assert result.evidence_ids == ["evidence.change.1"]


def test_d1_part_d_does_not_call_revision_diff_semantic_diff_or_graph_impact(monkeypatch):
    from app.platform import evidence
    from app.platform.graph import KnowledgeGraph
    from app.services import semantic_diff

    def forbidden(*args, **kwargs):
        raise AssertionError("PART_D_MUST_CONSUME_EXISTING_RESULTS")

    monkeypatch.setattr(evidence, "revision_diff", forbidden)
    monkeypatch.setattr(semantic_diff, "compare_engineering_revisions", forbidden)
    monkeypatch.setattr(KnowledgeGraph, "impact", forbidden)

    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff([_change("INV-01")]),
        )
    )

    assert result.changed_subject_ids == ["INV-01"]


def test_d1_part_d_does_not_approve_or_apply_lifecycle_changes(monkeypatch):
    from app.services import change_control

    def forbidden(*args, **kwargs):
        raise AssertionError("PART_D_MUST_NOT_MUTATE_CHANGE_LIFECYCLE")

    monkeypatch.setattr(change_control, "approve_construction_change", forbidden)
    monkeypatch.setattr(change_control, "apply_construction_change", forbidden)

    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff([_change("INV-01")]),
        )
    )

    assert result.state in {"ASSESSED", "UNRESOLVED"}
