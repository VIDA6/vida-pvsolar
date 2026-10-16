from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.platform.evidence import freeze_revision
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.lifecycle_records import ConstructionChangeRecord
from app.platform.requirement_traceability import (
    RequirementTraceEntry,
    RequirementTraceLink,
    RequirementTraceabilitySnapshot,
)
from app.platform.semantic_diff import SemanticEngineeringDiffRequest
from app.services import change_control
from app.services.semantic_diff import compare_engineering_revisions


NOW = datetime(2026, 10, 7, 9, 0, tzinfo=timezone.utc)


def _revision(revision: int, payload: dict):
    return freeze_revision(
        revision_id=f"integration.r{revision}",
        revision=revision,
        payload=payload,
    )


def _trace_snapshot(
    *,
    revision: int,
    updated_at: datetime,
    entries: list[RequirementTraceEntry] | None = None,
):
    return RequirementTraceabilitySnapshot(
        traceability_id="trace.grid.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        twin_id="digital-twin.1",
        revision=revision,
        supersedes_revision=None if revision == 1 else revision - 1,
        requirements=entries
        or [
            RequirementTraceEntry(
                requirement_id="req.grid.voltage",
                links=[
                    RequirementTraceLink(
                        stage="CALCULATION",
                        reference_id="calc.grid.voltage",
                    )
                ],
                review_evidence_ids=["evidence.review.1"],
                responsible_party="engineer.grid.1",
            )
        ],
        created_at=NOW,
        updated_at=updated_at,
    )


def _compare(before: dict, after: dict):
    return compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=_revision(1, before),
            after=_revision(2, after),
        )
    )


def test_c7_requirement_trace_revision_and_timestamps_only_are_not_engineering_change():
    before_snapshot = _trace_snapshot(
        revision=1,
        updated_at=NOW,
    )
    after_snapshot = _trace_snapshot(
        revision=2,
        updated_at=NOW + timedelta(hours=1),
    )

    diff = _compare(
        before_snapshot.model_dump(mode="json"),
        after_snapshot.model_dump(mode="json"),
    )

    assert diff.structural_changes
    assert diff.before_hash != diff.after_hash
    assert diff.before_semantic_hash == diff.after_semantic_hash
    assert diff.changes == []


def test_c7_requirement_trace_shared_reference_links_do_not_create_duplicate_subjects():
    entries = [
        RequirementTraceEntry(
            requirement_id="req.grid.voltage",
            links=[
                RequirementTraceLink(
                    stage="CALCULATION",
                    reference_id="calc.shared",
                )
            ],
            responsible_party="engineer.grid.1",
        ),
        RequirementTraceEntry(
            requirement_id="req.grid.protection",
            links=[
                RequirementTraceLink(
                    stage="CALCULATION",
                    reference_id="calc.shared",
                )
            ],
            responsible_party="engineer.protection.1",
        ),
    ]
    before_snapshot = _trace_snapshot(
        revision=1,
        updated_at=NOW,
        entries=entries,
    )
    after_snapshot = _trace_snapshot(
        revision=2,
        updated_at=NOW + timedelta(minutes=10),
        entries=list(reversed(entries)),
    )

    diff = _compare(
        before_snapshot.model_dump(mode="json"),
        after_snapshot.model_dump(mode="json"),
    )

    assert diff.changes == []
    assert diff.before_semantic_hash == diff.after_semantic_hash


def test_c7_requirement_trace_real_meaning_change_surfaces_canonical_requirement_id():
    before_snapshot = _trace_snapshot(
        revision=1,
        updated_at=NOW,
    )
    changed_entry = RequirementTraceEntry(
        requirement_id="req.grid.voltage",
        links=[
            RequirementTraceLink(
                stage="CALCULATION",
                reference_id="calc.grid.voltage",
            )
        ],
        review_evidence_ids=["evidence.review.1"],
        responsible_party="engineer.grid.2",
    )
    after_snapshot = _trace_snapshot(
        revision=2,
        updated_at=NOW + timedelta(minutes=10),
        entries=[changed_entry],
    )

    diff = _compare(
        before_snapshot.model_dump(mode="json"),
        after_snapshot.model_dump(mode="json"),
    )

    by_id = {item.subject_id: item for item in diff.changes}
    assert "req.grid.voltage" in by_id
    assert by_id["req.grid.voltage"].change_type == "CHANGED"
    assert by_id["req.grid.voltage"].subject_type == "REQUIREMENT"


def test_c7_semantic_changed_ids_compose_with_existing_change_control_workflow():
    before = {
        "components": [
            {
                "component_id": "module.model",
                "kind": "MODULE",
                "power_w": 620,
            }
        ]
    }
    after = {
        "components": [
            {
                "component_id": "module.model",
                "kind": "MODULE",
                "power_w": 630,
            }
        ]
    }
    diff = _compare(before, after)
    assert diff.changed_reference_ids == ["module.model"]

    graph = KnowledgeGraph(
        nodes=[
            Node(
                node_id="module.model",
                type="MODULE",
                revision=1,
                input_hash="a" * 64,
            ),
            Node(
                node_id="calc.string-sizing",
                type="CALCULATION",
                revision=1,
                input_hash="b" * 64,
            ),
            Node(
                node_id="report.main",
                type="REPORT",
                revision=1,
                input_hash="c" * 64,
            ),
        ],
        edges=[
            Edge(
                source="calc.string-sizing",
                target="module.model",
                relation="DEPENDS_ON",
            ),
            Edge(
                source="report.main",
                target="calc.string-sizing",
                relation="DEPENDS_ON",
            ),
        ],
    )
    change = ConstructionChangeRecord(
        change_id="change.module.semantic.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        description="Semantic module parameter change",
        from_revision_ids=["module.r1"],
        proposed_revision_ids=["module.r2"],
        reason="engineering revision",
        affected_systems=["PV", "DC"],
        changed_artifact_ids=diff.changed_reference_ids,
        status="PROPOSED",
    )

    reviewed, assessment = change_control.assess_construction_change(
        change,
        graph=graph,
        evidence_ids=["evidence.impact.1"],
        created_at=NOW,
    )

    assert reviewed.status == "IMPACT_REVIEWED"
    assert assessment.changed_artifact_ids == ["module.model"]
    assert [item.affected_id for item in assessment.affected] == [
        "calc.string-sizing",
        "report.main",
    ]


def test_c7_result_preserves_existing_revision_payload_hashes_exactly():
    before = _revision(
        1,
        {
            "components": [
                {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 125}
            ]
        },
    )
    after = _revision(
        2,
        {
            "components": [
                {"component_id": "INV-01", "kind": "INVERTER", "power_kw": 150}
            ]
        },
    )

    diff = compare_engineering_revisions(
        SemanticEngineeringDiffRequest(
            before=before,
            after=after,
        )
    )

    assert diff.before_hash == before.payload_hash
    assert diff.after_hash == after.payload_hash
