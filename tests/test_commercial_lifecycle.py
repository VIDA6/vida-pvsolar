from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.platform.professional import ReleaseReadinessInput
from app.platform.study_orchestrator import StudyOrchestration, StudyRun
from app.services import commercial_lifecycle, commercial_lifecycle_storage


NOW = datetime(2026, 10, 5, 14, 0, tzinfo=timezone.utc)


def _orchestration(state="SUCCEEDED"):
    run_state = "SUCCEEDED" if state == "SUCCEEDED" else "FAILED"
    run = StudyRun(
        run_id="study-run.1",
        study_type="PV_FEASIBILITY",
        adapter_id="pv.screening",
        adapter_version="1",
        input_reference="StudyInput:pv:1",
        state=run_state,
        attempt=1,
        result_reference="StudyResult:pv:1" if run_state == "SUCCEEDED" else None,
        error_code=None if run_state == "SUCCEEDED" else "FAILED_CASE",
        started_at=NOW,
        completed_at=NOW,
    )
    return StudyOrchestration(
        orchestration_id="orchestration.1",
        project_id="project.1",
        intake_id="tech-intake.1",
        assessment_id="assessment.1",
        revision=1,
        state=state,
        runs=[run],
        created_at=NOW,
        updated_at=NOW,
    )


def test_review_requires_succeeded_orchestration_and_professional_release_gate():
    ready = commercial_lifecycle.prepare_engineering_review(
        _orchestration(),
        ReleaseReadinessInput(),
        now=NOW,
    )
    assert ready.state == "READY_FOR_REVIEW"
    assert ready.blockers == []

    blocked = commercial_lifecycle.prepare_engineering_review(
        _orchestration("FAILED"),
        ReleaseReadinessInput(),
        now=NOW,
    )
    assert blocked.state == "BLOCKED"
    assert blocked.blockers == ["ORCHESTRATION_FAILED"]


def test_review_approval_is_explicit_human_evidence():
    review = commercial_lifecycle.prepare_engineering_review(
        _orchestration(), ReleaseReadinessInput(), now=NOW
    )
    approved = commercial_lifecycle.decide_engineering_review(
        review,
        decision="APPROVED",
        reviewer_id="engineer.1",
        evidence_ids=["review-signoff.1"],
        note="Reviewed calculation package",
        now=NOW,
    )
    assert approved.state == "APPROVED"
    assert approved.reviewer_id == "engineer.1"
    assert approved.decision_evidence_ids == ["review-signoff.1"]


def test_proposal_cannot_exist_before_approved_review():
    review = commercial_lifecycle.prepare_engineering_review(
        _orchestration(), ReleaseReadinessInput(), now=NOW
    )
    with pytest.raises(ValueError, match="APPROVED_ENGINEERING_REVIEW_REQUIRED"):
        commercial_lifecycle.create_proposal_draft(review, now=NOW)


def test_issue_requires_explicit_amount_currency_sources_and_evidence():
    review = commercial_lifecycle.decide_engineering_review(
        commercial_lifecycle.prepare_engineering_review(
            _orchestration(), ReleaseReadinessInput(), now=NOW
        ),
        decision="APPROVED",
        reviewer_id="engineer.1",
        evidence_ids=["review.1"],
        now=NOW,
    )
    draft = commercial_lifecycle.create_proposal_draft(review, now=NOW)

    with pytest.raises(ValueError, match="COMMERCIAL_SOURCE_AND_ISSUE_EVIDENCE_REQUIRED"):
        commercial_lifecycle.issue_proposal(
            draft,
            amount=1000,
            currency="USD",
            commercial_source_references=[],
            issue_evidence_ids=[],
            now=NOW,
        )

    issued = commercial_lifecycle.issue_proposal(
        draft,
        amount=1000,
        currency="usd",
        commercial_source_references=["ProcurementQuote:vendor-a:rev1"],
        issue_evidence_ids=["proposal-file.1"],
        valid_until=NOW + timedelta(days=30),
        now=NOW,
    )
    assert issued.status == "ISSUED"
    assert issued.amount == 1000
    assert issued.currency == "USD"


def test_project_activation_requires_accepted_proposal_and_evidence():
    review = commercial_lifecycle.decide_engineering_review(
        commercial_lifecycle.prepare_engineering_review(
            _orchestration(), ReleaseReadinessInput(), now=NOW
        ),
        decision="APPROVED",
        reviewer_id="engineer.1",
        evidence_ids=["review.1"],
        now=NOW,
    )
    issued = commercial_lifecycle.issue_proposal(
        commercial_lifecycle.create_proposal_draft(review, now=NOW),
        amount=5000,
        currency="EUR",
        commercial_source_references=["quote:1"],
        issue_evidence_ids=["proposal:issued"],
        valid_until=NOW + timedelta(days=10),
        now=NOW,
    )
    accepted = commercial_lifecycle.decide_proposal(
        issued, accepted=True, evidence_ids=["customer-acceptance.1"], now=NOW
    )
    pending = commercial_lifecycle.prepare_project_activation(accepted, now=NOW)
    assert pending.state == "PENDING"
    with pytest.raises(ValueError, match="PROJECT_ACTIVATION_REQUIRES_ACCEPTANCE_EVIDENCE"):
        commercial_lifecycle.activate_project(pending, acceptance_evidence_ids=[], now=NOW)
    active = commercial_lifecycle.activate_project(
        pending,
        acceptance_evidence_ids=["customer-acceptance.1", "internal-release.1"],
        now=NOW,
    )
    assert active.state == "ACTIVE"
    assert active.project_id == "project.1"


def test_expired_proposal_cannot_be_accepted():
    review = commercial_lifecycle.decide_engineering_review(
        commercial_lifecycle.prepare_engineering_review(
            _orchestration(), ReleaseReadinessInput(), now=NOW
        ),
        decision="APPROVED",
        reviewer_id="engineer.1",
        evidence_ids=["review.1"],
        now=NOW,
    )
    issued = commercial_lifecycle.issue_proposal(
        commercial_lifecycle.create_proposal_draft(review, now=NOW),
        amount=1,
        currency="USD",
        commercial_source_references=["quote:1"],
        issue_evidence_ids=["proposal:issued"],
        valid_until=NOW + timedelta(days=1),
        now=NOW,
    )
    with pytest.raises(ValueError, match="PROPOSAL_EXPIRED"):
        commercial_lifecycle.decide_proposal(
            issued,
            accepted=True,
            evidence_ids=["late-acceptance"],
            now=NOW + timedelta(days=2),
        )


def test_revision_storage_is_immutable(tmp_path):
    db = tmp_path / "commercial.sqlite3"
    review = commercial_lifecycle.prepare_engineering_review(
        _orchestration(), ReleaseReadinessInput(), now=NOW
    )
    saved = commercial_lifecycle_storage.save_revision(db, "REVIEW", review)
    assert commercial_lifecycle_storage.save_revision(db, "REVIEW", review) == saved

    approved = commercial_lifecycle.decide_engineering_review(
        review,
        decision="APPROVED",
        reviewer_id="engineer.1",
        evidence_ids=["review.1"],
        now=NOW,
    )
    commercial_lifecycle_storage.save_revision(db, "REVIEW", approved)
    rows = commercial_lifecycle_storage.list_revisions(db, "REVIEW", review.review_id)
    assert [row.revision for row in rows] == [1, 2]


def test_schema_version_is_explicit(tmp_path):
    assert commercial_lifecycle_storage.initialize_store(
        tmp_path / "commercial.sqlite3"
    ) == {
        "state": "READY",
        "schema_version": "1.0",
        "migration_version": 1,
    }
