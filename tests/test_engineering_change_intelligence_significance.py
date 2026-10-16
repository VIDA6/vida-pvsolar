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
    from app.services.engineering_change_intelligence import assess_engineering_change

    return assess_engineering_change(request)


def test_d2_no_semantic_change_is_deterministically_non_material():
    request = EngineeringChangeAssessmentRequest(source_diff=_diff([]))

    first = _assess(request)
    second = _assess(request)

    assert first.state == "NO_MATERIAL_CHANGE"
    assert first.significance == "NON_MATERIAL"
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.semantic_hash() == second.semantic_hash()


def test_d2_changed_subject_without_interpretation_evidence_remains_unresolved():
    result = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff([_change("INV-01")]),
        )
    )

    assert result.state == "UNRESOLVED"
    assert result.significance is None
    assert result.confidence == "UNKNOWN"
    assert "SIGNIFICANCE_EVIDENCE_NOT_AVAILABLE" in result.unknowns


def test_d2_stale_calculation_dependency_is_material_without_claiming_high_risk():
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

    assert result.state == "ASSESSED"
    assert result.significance == "MEDIUM"
    assert result.recalculation_required is True
    assert result.confidence in {"LOW", "MEDIUM", "HIGH"}


def test_d2_stale_reverification_dependency_is_material():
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
            affected_subject_types={
                "trace.grid": "REQUIREMENT_TRACEABILITY",
            },
        )
    )

    assert result.state == "ASSESSED"
    assert result.significance == "MEDIUM"
    assert result.revalidation_required is True


def test_d2_change_order_does_not_change_significance_or_hash():
    first_diff = _diff(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            ),
            _change(
                "REQ-01",
                subject_type="REQUIREMENT",
                direct=["trace.grid"],
                stale=["trace.grid"],
            ),
        ]
    )
    second_diff = _diff(list(reversed(first_diff.changes)))

    types = {
        "calc.energy": "CALCULATION",
        "trace.grid": "REQUIREMENT_TRACEABILITY",
    }

    first = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=first_diff,
            affected_subject_types=types,
        )
    )
    second = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=second_diff,
            affected_subject_types=types,
        )
    )

    assert first.significance == second.significance == "MEDIUM"
    assert first.changed_subject_ids == second.changed_subject_ids
    assert first.affected_subjects == second.affected_subjects
    assert first.semantic_hash() == second.semantic_hash()


def test_d2_unknown_affected_subject_type_does_not_escalate_significance():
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
    assert result.significance is None
    assert result.confidence == "UNKNOWN"


def test_d2_unrelated_type_metadata_does_not_change_assessment():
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
        EngineeringChangeAssessmentRequest(
            source_diff=source,
            affected_subject_types={"calc.energy": "CALCULATION"},
        )
    )
    with_unrelated = _assess(
        EngineeringChangeAssessmentRequest(
            source_diff=source,
            affected_subject_types={
                "calc.energy": "CALCULATION",
                "unrelated.report": "REPORT",
            },
        )
    )

    assert base.semantic_hash() == with_unrelated.semantic_hash()
