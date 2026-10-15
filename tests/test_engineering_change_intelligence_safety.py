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


def _diff(
    changes: list[SemanticEngineeringChange],
    *,
    structural_changes: list[dict] | None = None,
):
    return SemanticEngineeringDiffResult(
        before_revision=1,
        after_revision=2,
        before_hash=A,
        after_hash=B,
        before_semantic_hash=E if changes else C,
        after_semantic_hash=F if changes else C,
        structural_changes=structural_changes or [],
        changes=changes,
        changed_reference_ids=sorted(item.subject_id for item in changes),
    )


def _assess(
    diff: SemanticEngineeringDiffResult,
    *,
    types: dict[str, str] | None = None,
    evidence_ids: list[str] | None = None,
):
    from app.services.engineering_change_intelligence import assess_engineering_change

    return assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=diff,
            affected_subject_types=types or {},
            evidence_ids=evidence_ids or [],
        )
    )


def test_d6_structural_only_change_does_not_escalate():
    result = _assess(
        _diff(
            [],
            structural_changes=[
                {
                    "path": "/components",
                    "before": [{"component_id": "INV-01", "label": " A "}],
                    "after": [{"component_id": "INV-01", "label": "A"}],
                    "change": "CHANGED",
                }
            ],
        )
    )

    assert result.state == "NO_MATERIAL_CHANGE"
    assert result.significance == "NON_MATERIAL"
    assert result.recommended_actions == []
    assert result.review_required is False
    assert result.recalculation_required is False
    assert result.revalidation_required is False
    assert result.compliance_review_required is False


def test_d6_structural_paths_do_not_reconstruct_changed_subjects():
    result = _assess(
        _diff(
            [],
            structural_changes=[
                {
                    "path": "/requirements/0/description",
                    "before": "old",
                    "after": "new",
                    "change": "CHANGED",
                }
            ],
        )
    )

    assert result.changed_subject_ids == []
    assert result.provenance.changed_subject_ids == []
    assert result.provenance.changes == []


def test_d6_unrelated_subject_type_metadata_has_zero_effect():
    source = _diff(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            )
        ]
    )

    base = _assess(
        source,
        types={"calc.energy": "CALCULATION"},
    )
    noisy = _assess(
        source,
        types={
            "calc.energy": "CALCULATION",
            "unrelated.report": "REPORT",
            "unrelated.test": "TEST",
        },
    )

    assert base.model_dump(mode="json") == noisy.model_dump(mode="json")
    assert base.semantic_hash() == noisy.semantic_hash()


def test_d6_non_stale_affected_subject_is_not_escalated_to_action():
    result = _assess(
        _diff(
            [
                _change(
                    "INV-01",
                    direct=["report.main"],
                    stale=[],
                )
            ]
        ),
        types={"report.main": "REPORT"},
    )

    assert not any(
        item.target_id == "report.main"
        for item in result.recommended_actions
    )
    assert "report.main" not in result.stale_artifacts


def test_d6_missing_relationship_keeps_change_unresolved():
    result = _assess(_diff([_change("INV-01")]))

    assert result.state == "UNRESOLVED"
    assert result.significance is None
    assert result.confidence == "UNKNOWN"
    assert "SIGNIFICANCE_EVIDENCE_NOT_AVAILABLE" in result.unknowns
    assert result.recalculation_required is False
    assert result.revalidation_required is False


def test_d6_unknown_affected_type_is_not_converted_to_reviewable_fact():
    result = _assess(
        _diff(
            [
                _change(
                    "INV-01",
                    direct=["artifact.unknown"],
                    stale=["artifact.unknown"],
                )
            ]
        )
    )

    assert result.state == "UNRESOLVED"
    assert result.confidence == "UNKNOWN"
    assert any(
        item.startswith("AFFECTED_SUBJECT_TYPE_UNKNOWN:")
        for item in result.unknowns
    )
    assert not any(
        item.target_id == "artifact.unknown"
        for item in result.recommended_actions
    )


def test_d6_missing_evidence_never_fabricates_evidence_references():
    result = _assess(
        _diff(
            [
                _change(
                    "INV-01",
                    direct=["calc.energy"],
                    stale=["calc.energy"],
                )
            ]
        ),
        types={"calc.energy": "CALCULATION"},
        evidence_ids=[],
    )

    assert result.evidence_ids == []
    assert all(item.evidence_ids == [] for item in result.recommended_actions)
    assert all(item.evidence_ids == [] for item in result.reasons)


def test_d6_requirement_change_requests_review_but_never_infers_compliance():
    result = _assess(
        _diff([_change("REQ-01", subject_type="REQUIREMENT")])
    )

    assert result.compliance_review_required is True
    serialized = str(result.model_dump(mode="json"))
    assert "COMPLIANT" not in serialized
    assert "NON_COMPLIANT" not in serialized
    assert "PARTIALLY_COMPLIANT" not in serialized


def test_d6_no_forbidden_engine_is_called(monkeypatch):
    from app.platform import evidence
    from app.platform.graph import KnowledgeGraph
    from app.services import change_control, semantic_diff

    def forbidden(*args, **kwargs):
        raise AssertionError("PART_D_SAFETY_BOUNDARY_VIOLATION")

    monkeypatch.setattr(evidence, "revision_diff", forbidden)
    monkeypatch.setattr(semantic_diff, "compare_engineering_revisions", forbidden)
    monkeypatch.setattr(KnowledgeGraph, "impact", forbidden)
    monkeypatch.setattr(change_control, "approve_construction_change", forbidden)
    monkeypatch.setattr(change_control, "apply_construction_change", forbidden)

    result = _assess(
        _diff(
            [
                _change(
                    "INV-01",
                    direct=["calc.energy"],
                    stale=["calc.energy"],
                )
            ]
        ),
        types={"calc.energy": "CALCULATION"},
    )

    assert result.recalculation_required is True
