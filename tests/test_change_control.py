from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.lifecycle_records import ConstructionChangeRecord
from app.services import change_control, project_delivery_storage


NOW = datetime(2026, 10, 5, 21, 0, tzinfo=timezone.utc)


def _graph() -> KnowledgeGraph:
    return KnowledgeGraph(
        nodes=[
            Node(node_id="module.model", type="MODULE", revision=1, input_hash="a" * 64),
            Node(node_id="calc.string-sizing", type="CALCULATION", revision=1, input_hash="b" * 64),
            Node(node_id="result.inverter-match", type="RESULT", revision=1, input_hash="c" * 64),
            Node(node_id="drawing.pv-layout", type="DRAWING", revision=1, input_hash="d" * 64),
            Node(node_id="report.main", type="REPORT", revision=1, input_hash="e" * 64),
        ],
        edges=[
            Edge(source="calc.string-sizing", target="module.model", relation="DEPENDS_ON"),
            Edge(source="result.inverter-match", target="calc.string-sizing", relation="DEPENDS_ON"),
            Edge(source="drawing.pv-layout", target="result.inverter-match", relation="DEPENDS_ON"),
            Edge(source="report.main", target="drawing.pv-layout", relation="DEPENDS_ON"),
        ],
    )


def _change(**updates) -> ConstructionChangeRecord:
    data = {
        "change_id": "change.module.1",
        "tenant_id": "tenant.a",
        "project_id": "project.1",
        "site_id": "site.1",
        "description": "Replace module model and propagate engineering impacts",
        "from_revision_ids": ["module.r1"],
        "proposed_revision_ids": ["module.r2"],
        "reason": "approved procurement substitution",
        "affected_systems": ["PV", "DC"],
        "changed_artifact_ids": ["module.model"],
        "status": "PROPOSED",
    }
    data.update(updates)
    return ConstructionChangeRecord(**data)


def _reviewed():
    return change_control.assess_construction_change(
        _change(),
        graph=_graph(),
        evidence_ids=["impact-review.engineer.1"],
        created_at=NOW,
    )


def test_graph_impact_classifies_direct_transitive_and_required_actions():
    reviewed, assessment = _reviewed()
    assert reviewed.status == "IMPACT_REVIEWED"
    assert reviewed.impact_assessment_id == assessment.assessment_id
    assert reviewed.impact_analysis_evidence_ids == ["impact-review.engineer.1"]

    by_id = {item.affected_id: item for item in assessment.affected}
    assert by_id["calc.string-sizing"].impact == "DIRECT"
    assert by_id["calc.string-sizing"].required_action == "RECALCULATE"
    assert by_id["result.inverter-match"].impact == "TRANSITIVE"
    assert by_id["result.inverter-match"].required_action == "RECALCULATE"
    assert by_id["drawing.pv-layout"].required_action == "REGENERATE"
    assert by_id["report.main"].required_action == "REISSUE"

    assert next(node for node in _graph().nodes if node.node_id == "report.main").stale is False


def test_impact_review_requires_enterprise_context_changed_ids_and_evidence():
    with pytest.raises(ValueError, match="CHANGE_TENANT_CONTEXT_REQUIRED"):
        change_control.assess_construction_change(
            _change(tenant_id=None),
            graph=_graph(),
            evidence_ids=["impact.1"],
            created_at=NOW,
        )
    with pytest.raises(ValueError, match="CHANGE_CHANGED_ARTIFACTS_REQUIRED"):
        change_control.assess_construction_change(
            _change(changed_artifact_ids=[]),
            graph=_graph(),
            evidence_ids=["impact.1"],
            created_at=NOW,
        )
    with pytest.raises(ValueError, match="CHANGE_IMPACT_EVIDENCE_REQUIRED"):
        change_control.assess_construction_change(
            _change(),
            graph=_graph(),
            evidence_ids=[],
            created_at=NOW,
        )


def test_unknown_changed_artifact_fails_closed():
    with pytest.raises(ValueError, match="UNKNOWN_CHANGED_ARTIFACTS"):
        change_control.assess_construction_change(
            _change(changed_artifact_ids=["module.missing"]),
            graph=_graph(),
            evidence_ids=["impact.1"],
            created_at=NOW,
        )


def test_approval_and_apply_are_explicit_and_evidence_gated():
    reviewed, _ = _reviewed()

    with pytest.raises(ValueError, match="HUMAN_APPROVAL"):
        change_control.approve_construction_change(
            reviewed,
            approval_evidence_ids=[],
        )

    approved = change_control.approve_construction_change(
        reviewed,
        approval_evidence_ids=["approval.engineer.1"],
    )
    assert approved.status == "APPROVED"
    assert approved.approval_evidence_ids == ["approval.engineer.1"]

    with pytest.raises(ValueError, match="APPLICATION_EVIDENCE"):
        change_control.apply_construction_change(
            approved,
            application_evidence_ids=[],
        )

    applied = change_control.apply_construction_change(
        approved,
        application_evidence_ids=["issued-revision.module.r2"],
    )
    assert applied.status == "APPLIED"
    assert applied.application_evidence_ids == ["issued-revision.module.r2"]


def test_change_cannot_silently_jump_states():
    with pytest.raises(ValueError, match="ONLY_IMPACT_REVIEWED"):
        change_control.approve_construction_change(
            _change(),
            approval_evidence_ids=["approval.1"],
        )

    reviewed, _ = _reviewed()
    with pytest.raises(ValueError, match="ONLY_APPROVED"):
        change_control.apply_construction_change(
            reviewed,
            application_evidence_ids=["application.1"],
        )


def test_rejection_is_terminal_for_service_workflow():
    rejected = change_control.reject_construction_change(_change())
    assert rejected.status == "REJECTED"
    with pytest.raises(ValueError, match="ONLY_IMPACT_REVIEWED"):
        change_control.approve_construction_change(
            rejected,
            approval_evidence_ids=["approval.1"],
        )


def test_impact_assessment_persistence_is_immutable(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    _, assessment = _reviewed()

    assert project_delivery_storage.save_change_impact_assessment(db, assessment) == assessment
    assert project_delivery_storage.save_change_impact_assessment(db, assessment) == assessment

    changed = assessment.model_copy(
        update={"evidence_ids": ["impact-review.other"]}
    )
    with pytest.raises(ValueError, match="CHANGE_IMPACT_ASSESSMENT_CONFLICT"):
        project_delivery_storage.save_change_impact_assessment(db, changed)


def test_change_revision_history_and_audit_are_immutable(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    proposed = _change()
    reviewed, assessment = _reviewed()
    approved = change_control.approve_construction_change(
        reviewed,
        approval_evidence_ids=["approval.engineer.1"],
    )
    applied = change_control.apply_construction_change(
        approved,
        application_evidence_ids=["issued-revision.module.r2"],
    )

    project_delivery_storage.save_change_impact_assessment(db, assessment)
    project_delivery_storage.save_construction_change_revision(
        db, proposed, revision=1, actor_id="engineer.1", occurred_at=NOW
    )
    project_delivery_storage.save_construction_change_revision(
        db, reviewed, revision=2, actor_id="engineer.1", occurred_at=NOW
    )
    project_delivery_storage.save_construction_change_revision(
        db, approved, revision=3, actor_id="approver.1", occurred_at=NOW
    )
    project_delivery_storage.save_construction_change_revision(
        db, applied, revision=4, actor_id="engineer.2", occurred_at=NOW
    )

    history = project_delivery_storage.list_construction_change_revisions(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        change_id=proposed.change_id,
    )
    assert [item.status for item in history] == [
        "PROPOSED",
        "IMPACT_REVIEWED",
        "APPROVED",
        "APPLIED",
    ]

    events = project_delivery_storage.list_change_control_audit_events(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        change_id=proposed.change_id,
    )
    assert [item.action for item in events] == [
        "PROPOSED",
        "IMPACT_REVIEWED",
        "APPROVED",
        "APPLIED",
    ]
    assert events[1].assessment_id == assessment.assessment_id
    assert events[2].evidence_ids == ["approval.engineer.1"]
    assert events[3].evidence_ids == ["issued-revision.module.r2"]

    conflict = proposed.model_copy(update={"reason": "different reason"})
    with pytest.raises(ValueError, match="CONSTRUCTION_CHANGE_REVISION_CONFLICT"):
        project_delivery_storage.save_construction_change_revision(
            db, conflict, revision=1, actor_id="engineer.3", occurred_at=NOW
        )


def test_change_persistence_is_tenant_scoped_below_api(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    proposed = _change()
    project_delivery_storage.save_construction_change_revision(
        db, proposed, revision=1, actor_id="engineer.1", occurred_at=NOW
    )
    assert project_delivery_storage.get_construction_change_revision(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        change_id=proposed.change_id,
        revision=1,
    ) == proposed
    assert project_delivery_storage.get_construction_change_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        change_id=proposed.change_id,
        revision=1,
    ) is None


def test_persistence_rejects_state_jump_even_if_record_is_individually_valid(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    proposed = _change()
    project_delivery_storage.save_construction_change_revision(
        db, proposed, revision=1, actor_id="engineer.1", occurred_at=NOW
    )

    approved = ConstructionChangeRecord(
        **{
            **proposed.model_dump(mode="python"),
            "status": "APPROVED",
            "impact_assessment_id": "impact.fake",
            "impact_analysis_evidence_ids": ["impact.1"],
            "approval_evidence_ids": ["approval.1"],
        }
    )
    with pytest.raises(ValueError, match="PERSISTED_STATE_SEQUENCE_INVALID"):
        project_delivery_storage.save_construction_change_revision(
            db, approved, revision=2, actor_id="approver.1", occurred_at=NOW
        )
