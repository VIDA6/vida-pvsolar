from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.commercial_lifecycle import ProjectActivation
from app.platform.foundations import CommissioningCheck
from app.platform.lifecycle_records import HandoverRecord
from app.platform.project_delivery import CommissioningPolicy, CommissioningRequirement
from app.services import project_delivery, project_delivery_storage


NOW = datetime(2026, 10, 5, 16, 0, tzinfo=timezone.utc)


def _activation(state="ACTIVE"):
    return ProjectActivation(
        activation_id="project-activation.1",
        project_id="project.1",
        proposal_id="proposal.1",
        revision=2,
        state=state,
        acceptance_evidence_ids=["acceptance.1"] if state == "ACTIVE" else [],
        activated_at=NOW if state == "ACTIVE" else None,
        created_at=NOW,
        updated_at=NOW,
    )


def _policy():
    return CommissioningPolicy(
        policy_id="commissioning-policy.1",
        revision=1,
        source_reference="ProjectCommissioningPlan:rev1",
        requirements=[
            CommissioningRequirement(
                check_id="insulation",
                acceptable_statuses=["PASS"],
                evidence_required=True,
            ),
            CommissioningRequirement(
                check_id="labeling",
                acceptable_statuses=["PASS", "WARNING"],
                evidence_required=True,
            ),
        ],
    )


def test_commissioning_requires_active_project():
    result = project_delivery.evaluate_commissioning(
        _activation("PENDING"),
        [],
        _policy(),
        now=NOW,
    )
    assert result.state == "BLOCKED"
    assert "PROJECT_NOT_ACTIVE" in result.blockers


def test_policy_is_explicit_about_acceptable_status_and_evidence():
    checks = [
        CommissioningCheck(
            check_id="insulation",
            component_id="inv.1",
            status="PASS",
            evidence_ids=["test-report.1"],
            measured_at=NOW,
        ),
        CommissioningCheck(
            check_id="labeling",
            component_id="inv.1",
            status="WARNING",
            evidence_ids=["photo.1"],
            measured_at=NOW,
        ),
    ]
    result = project_delivery.evaluate_commissioning(
        _activation(), checks, _policy(), now=NOW
    )
    assert result.state == "READY_FOR_HANDOVER"
    assert result.blockers == []
    assert all(item.state == "SATISFIED" for item in result.results)


def test_missing_failed_or_unevidenced_checks_block():
    checks = [
        CommissioningCheck(
            check_id="insulation",
            component_id="inv.1",
            status="FAIL",
            evidence_ids=["test-report.1"],
            measured_at=NOW,
        ),
        CommissioningCheck(
            check_id="labeling",
            component_id="inv.1",
            status="PASS",
            evidence_ids=[],
            measured_at=NOW,
        ),
    ]
    result = project_delivery.evaluate_commissioning(
        _activation(), checks, _policy(), now=NOW
    )
    assert result.state == "BLOCKED"
    assert "COMMISSIONING_STATUS_UNACCEPTABLE:insulation:FAIL" in result.blockers
    assert "COMMISSIONING_EVIDENCE_REQUIRED:labeling" in result.blockers


def test_duplicate_check_fails_closed():
    check = CommissioningCheck(
        check_id="insulation",
        component_id="inv.1",
        status="PASS",
        evidence_ids=["report"],
        measured_at=NOW,
    )
    with pytest.raises(ValueError, match="DUPLICATE_COMMISSIONING_CHECK"):
        project_delivery.evaluate_commissioning(
            _activation(), [check, check], _policy(), now=NOW
        )


def test_support_handoff_requires_ready_commissioning_and_accepted_handover():
    checks = [
        CommissioningCheck(
            check_id="insulation",
            component_id="inv.1",
            status="PASS",
            evidence_ids=["report.1"],
            measured_at=NOW,
        ),
        CommissioningCheck(
            check_id="labeling",
            component_id="inv.1",
            status="PASS",
            evidence_ids=["photo.1"],
            measured_at=NOW,
        ),
    ]
    assessment = project_delivery.evaluate_commissioning(
        _activation(), checks, _policy(), now=NOW
    )
    not_accepted = HandoverRecord(
        handover_id="handover.1",
        as_built_baseline_id="asbuilt.1",
        commissioning_baseline_id="commissioning.1",
        document_ids=["asbuilt-doc.1"],
        accepted=False,
    )
    with pytest.raises(ValueError, match="ACCEPTED_EVIDENCED_HANDOVER_REQUIRED"):
        project_delivery.prepare_support_handoff(
            _activation(), assessment, not_accepted, now=NOW
        )

    accepted = HandoverRecord(
        handover_id="handover.1",
        as_built_baseline_id="asbuilt.1",
        commissioning_baseline_id="commissioning.1",
        document_ids=["asbuilt-doc.1"],
        accepted=True,
        acceptance_evidence_ids=["handover-signoff.1"],
    )
    handoff = project_delivery.prepare_support_handoff(
        _activation(), assessment, accepted, now=NOW
    )
    assert handoff.state == "READY_FOR_SUPPORT"
    assert handoff.support_subject_type == "PROJECT"
    assert handoff.support_subject_id == "project.1"


def test_policy_order_does_not_change_assessment_identity():
    policy = _policy()
    reversed_policy = CommissioningPolicy(
        policy_id=policy.policy_id,
        revision=policy.revision,
        source_reference=policy.source_reference,
        requirements=list(reversed(policy.requirements)),
    )
    checks = [
        CommissioningCheck(
            check_id="insulation",
            component_id="inv.1",
            status="PASS",
            evidence_ids=["r1"],
        ),
        CommissioningCheck(
            check_id="labeling",
            component_id="inv.1",
            status="PASS",
            evidence_ids=["r2"],
        ),
    ]
    left = project_delivery.evaluate_commissioning(
        _activation(), checks, policy, now=NOW
    )
    right = project_delivery.evaluate_commissioning(
        _activation(), checks, reversed_policy, now=NOW
    )
    assert left.policy_hash == right.policy_hash
    assert left.assessment_id == right.assessment_id


def test_storage_is_idempotent(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    checks = [
        CommissioningCheck(
            check_id="insulation",
            component_id="inv.1",
            status="PASS",
            evidence_ids=["r1"],
        ),
        CommissioningCheck(
            check_id="labeling",
            component_id="inv.1",
            status="PASS",
            evidence_ids=["r2"],
        ),
    ]
    assessment = project_delivery.evaluate_commissioning(
        _activation(), checks, _policy(), now=NOW
    )
    assert project_delivery_storage.save_commissioning_assessment(db, assessment) == assessment
    assert project_delivery_storage.save_commissioning_assessment(db, assessment) == assessment

    handover = HandoverRecord(
        handover_id="handover.1",
        as_built_baseline_id="a",
        commissioning_baseline_id="c",
        document_ids=["doc"],
        accepted=True,
        acceptance_evidence_ids=["sign"],
    )
    handoff = project_delivery.prepare_support_handoff(
        _activation(), assessment, handover, now=NOW
    )
    assert project_delivery_storage.save_support_handoff(db, handoff) == handoff
    assert project_delivery_storage.save_support_handoff(db, handoff) == handoff


def test_schema_version_is_explicit(tmp_path):
    assert project_delivery_storage.initialize_store(
        tmp_path / "delivery.sqlite3"
    ) == {
        "state": "READY",
        "schema_version": "1.6",
        "migration_version": 7,
    }
