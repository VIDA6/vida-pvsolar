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
        before_semantic_hash=E,
        after_semantic_hash=F,
        structural_changes=[],
        changes=changes,
        changed_reference_ids=sorted(item.subject_id for item in changes),
    )


def _assess(changes, types):
    from app.services.engineering_change_intelligence import assess_engineering_change

    return assess_engineering_change(
        EngineeringChangeAssessmentRequest(
            source_diff=_diff(changes),
            affected_subject_types=types,
        )
    )


def test_d3_direct_impact_outranks_transitive_when_same_subject_seen_twice():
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

    affected = {item.subject_id: item for item in result.affected_subjects}
    assert affected["calc.energy"].impact == "DIRECT"


def test_d3_stale_flag_comes_only_from_part_c_stale_dependents():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy", "report.main"],
                stale=["calc.energy"],
            )
        ],
        {
            "calc.energy": "CALCULATION",
            "report.main": "REPORT",
        },
    )

    affected = {item.subject_id: item for item in result.affected_subjects}
    assert affected["calc.energy"].stale is True
    assert affected["report.main"].stale is False
    assert result.stale_artifacts == ["calc.energy"]
    assert not any(
        item.target_id == "report.main"
        for item in result.recommended_actions
        if item.action != "REVIEW"
    )


def test_d3_aggregate_multiple_changes_deduplicates_affected_subjects():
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
                direct=["calc.energy"],
                stale=["calc.energy"],
            ),
        ],
        {"calc.energy": "CALCULATION"},
    )

    assert [item.subject_id for item in result.affected_subjects] == ["calc.energy"]
    assert result.stale_artifacts == ["calc.energy"]


def test_d3_changed_subject_is_not_reported_again_as_affected_subject():
    result = _assess(
        [
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            ),
            _change(
                "calc.energy",
                subject_type="CALCULATION",
                direct=["report.main"],
                stale=["report.main"],
            ),
        ],
        {
            "calc.energy": "CALCULATION",
            "report.main": "REPORT",
        },
    )

    assert result.changed_subject_ids == ["INV-01", "calc.energy"]
    assert [item.subject_id for item in result.affected_subjects] == ["report.main"]
    assert result.stale_artifacts == ["report.main"]


def test_d3_part_d_never_calls_knowledge_graph_impact(monkeypatch):
    from app.platform.graph import KnowledgeGraph
    from app.services.engineering_change_intelligence import assess_engineering_change

    def forbidden(*args, **kwargs):
        raise AssertionError("PART_D_MUST_NOT_RETRAVERSE_GRAPH")

    monkeypatch.setattr(KnowledgeGraph, "impact", forbidden)

    result = assess_engineering_change(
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

    assert result.stale_artifacts == ["calc.energy"]


def test_d3_impact_interpretation_is_deterministic_across_change_order():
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
                transitive=["report.main"],
                stale=["report.main"],
            ),
        ],
        {
            "calc.energy": "CALCULATION",
            "report.main": "REPORT",
        },
    )
    second = _assess(
        [
            _change(
                "MOD-01",
                subject_type="MODULE",
                transitive=["report.main"],
                stale=["report.main"],
            ),
            _change(
                "INV-01",
                direct=["calc.energy"],
                stale=["calc.energy"],
            ),
        ],
        {
            "calc.energy": "CALCULATION",
            "report.main": "REPORT",
        },
    )

    assert first.affected_subjects == second.affected_subjects
    assert first.stale_artifacts == second.stale_artifacts
    assert first.semantic_hash() == second.semantic_hash()
