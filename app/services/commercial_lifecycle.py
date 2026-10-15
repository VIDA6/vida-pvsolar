"""Conservative Review -> Proposal -> Project handoff service."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from ..platform.commercial_lifecycle import (
    CommercialProposal,
    EngineeringReviewRecord,
    ProjectActivation,
)
from ..platform.professional import ReleaseReadinessInput, release_readiness
from ..platform.study_orchestrator import StudyOrchestration


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def prepare_engineering_review(
    orchestration: StudyOrchestration,
    release_input: ReleaseReadinessInput,
    *,
    revision: int = 1,
    now: datetime | None = None,
) -> EngineeringReviewRecord:
    timestamp = now or datetime.now(timezone.utc)
    readiness = release_readiness(release_input)
    blockers = list(readiness["blockers"])
    if orchestration.state != "SUCCEEDED":
        blockers.append(f"ORCHESTRATION_{orchestration.state}")
    blockers = sorted(set(blockers))
    return EngineeringReviewRecord(
        review_id=_stable_id("engineering-review", orchestration.project_id, orchestration.orchestration_id),
        project_id=orchestration.project_id,
        orchestration_id=orchestration.orchestration_id,
        revision=revision,
        state="BLOCKED" if blockers else "READY_FOR_REVIEW",
        blockers=blockers,
        created_at=timestamp,
        updated_at=timestamp,
    )


def decide_engineering_review(
    review: EngineeringReviewRecord,
    *,
    decision: str,
    reviewer_id: str,
    evidence_ids: list[str],
    note: str | None = None,
    now: datetime | None = None,
) -> EngineeringReviewRecord:
    if review.state != "READY_FOR_REVIEW":
        raise ValueError("REVIEW_NOT_READY_FOR_DECISION")
    if decision not in {"APPROVED", "CHANGES_REQUIRED", "REJECTED"}:
        raise ValueError("INVALID_REVIEW_DECISION")
    if not reviewer_id or not evidence_ids:
        raise ValueError("REVIEW_DECISION_REQUIRES_REVIEWER_AND_EVIDENCE")
    return review.model_copy(
        update={
            "revision": review.revision + 1,
            "state": decision,
            "reviewer_id": reviewer_id,
            "decision_evidence_ids": list(evidence_ids),
            "note": note,
            "updated_at": now or datetime.now(timezone.utc),
        }
    )


def create_proposal_draft(
    review: EngineeringReviewRecord,
    *,
    revision: int = 1,
    now: datetime | None = None,
) -> CommercialProposal:
    if review.state != "APPROVED":
        raise ValueError("APPROVED_ENGINEERING_REVIEW_REQUIRED")
    timestamp = now or datetime.now(timezone.utc)
    return CommercialProposal(
        proposal_id=_stable_id("proposal", review.project_id, review.review_id),
        project_id=review.project_id,
        review_id=review.review_id,
        revision=revision,
        status="DRAFT",
        created_at=timestamp,
        updated_at=timestamp,
    )


def issue_proposal(
    proposal: CommercialProposal,
    *,
    amount: float,
    currency: str,
    commercial_source_references: list[str],
    issue_evidence_ids: list[str],
    valid_until: datetime | None = None,
    now: datetime | None = None,
) -> CommercialProposal:
    if proposal.status != "DRAFT":
        raise ValueError("ONLY_DRAFT_PROPOSAL_CAN_BE_ISSUED")
    if amount < 0 or not currency.strip():
        raise ValueError("EXPLICIT_VALID_AMOUNT_AND_CURRENCY_REQUIRED")
    if not commercial_source_references or not issue_evidence_ids:
        raise ValueError("COMMERCIAL_SOURCE_AND_ISSUE_EVIDENCE_REQUIRED")
    timestamp = now or datetime.now(timezone.utc)
    return CommercialProposal(
        **{
            **proposal.model_dump(mode="python"),
            "revision": proposal.revision + 1,
            "status": "ISSUED",
            "amount": amount,
            "currency": currency.strip().upper(),
            "commercial_source_references": list(commercial_source_references),
            "issue_evidence_ids": list(issue_evidence_ids),
            "valid_until": valid_until,
            "issued_at": timestamp,
            "updated_at": timestamp,
        }
    )


def decide_proposal(
    proposal: CommercialProposal,
    *,
    accepted: bool,
    evidence_ids: list[str],
    now: datetime | None = None,
) -> CommercialProposal:
    if proposal.status != "ISSUED":
        raise ValueError("ONLY_ISSUED_PROPOSAL_CAN_BE_DECIDED")
    if not evidence_ids:
        raise ValueError("PROPOSAL_DECISION_REQUIRES_EVIDENCE")
    timestamp = now or datetime.now(timezone.utc)
    if proposal.valid_until is not None and timestamp > proposal.valid_until:
        raise ValueError("PROPOSAL_EXPIRED")
    return CommercialProposal(
        **{
            **proposal.model_dump(mode="python"),
            "revision": proposal.revision + 1,
            "status": "ACCEPTED" if accepted else "REJECTED",
            "decision_evidence_ids": list(evidence_ids),
            "decision_at": timestamp,
            "updated_at": timestamp,
        }
    )


def prepare_project_activation(
    proposal: CommercialProposal,
    *,
    revision: int = 1,
    now: datetime | None = None,
) -> ProjectActivation:
    if proposal.status != "ACCEPTED":
        raise ValueError("ACCEPTED_PROPOSAL_REQUIRED")
    timestamp = now or datetime.now(timezone.utc)
    return ProjectActivation(
        activation_id=_stable_id("project-activation", proposal.project_id, proposal.proposal_id),
        project_id=proposal.project_id,
        proposal_id=proposal.proposal_id,
        revision=revision,
        state="PENDING",
        created_at=timestamp,
        updated_at=timestamp,
    )


def activate_project(
    activation: ProjectActivation,
    *,
    acceptance_evidence_ids: list[str],
    now: datetime | None = None,
) -> ProjectActivation:
    if activation.state != "PENDING":
        raise ValueError("PROJECT_ACTIVATION_NOT_PENDING")
    if not acceptance_evidence_ids:
        raise ValueError("PROJECT_ACTIVATION_REQUIRES_ACCEPTANCE_EVIDENCE")
    timestamp = now or datetime.now(timezone.utc)
    return ProjectActivation(
        **{
            **activation.model_dump(mode="python"),
            "revision": activation.revision + 1,
            "state": "ACTIVE",
            "acceptance_evidence_ids": list(acceptance_evidence_ids),
            "activated_at": timestamp,
            "updated_at": timestamp,
        }
    )
