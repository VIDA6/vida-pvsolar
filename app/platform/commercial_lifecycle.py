"""Review -> Proposal/Quote -> Project activation bridge.

This module coordinates existing Vida professional/release and procurement concepts.
It never infers commercial values, approvals, contractual acceptance or project activation.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


class EngineeringReviewRecord(Model):
    review_id: Identifier
    project_id: Identifier
    orchestration_id: Identifier
    revision: int = Field(ge=1, strict=True)
    state: Literal[
        "BLOCKED", "READY_FOR_REVIEW", "APPROVED", "CHANGES_REQUIRED", "REJECTED"
    ]
    blockers: list[str] = Field(default_factory=list, max_length=200)
    reviewer_id: str | None = Field(default=None, max_length=256)
    decision_evidence_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    note: str | None = Field(default=None, max_length=4000)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def consistent(self):
        for value in (self.created_at, self.updated_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("REVIEW_TIMESTAMPS_MUST_BE_TIMEZONE_AWARE")
        if self.state == "BLOCKED":
            if not self.blockers:
                raise ValueError("BLOCKED_REVIEW_REQUIRES_BLOCKERS")
        elif self.blockers:
            raise ValueError("NONBLOCKED_REVIEW_CANNOT_HAVE_BLOCKERS")
        if self.state in {"APPROVED", "CHANGES_REQUIRED", "REJECTED"}:
            if not self.reviewer_id or not self.decision_evidence_ids:
                raise ValueError("REVIEW_DECISION_REQUIRES_REVIEWER_AND_EVIDENCE")
        elif self.reviewer_id or self.decision_evidence_ids:
            raise ValueError("UNDECIDED_REVIEW_CANNOT_HAVE_DECISION_EVIDENCE")
        return self


class CommercialProposal(Model):
    proposal_id: Identifier
    project_id: Identifier
    review_id: Identifier
    revision: int = Field(ge=1, strict=True)
    status: Literal["DRAFT", "ISSUED", "ACCEPTED", "REJECTED", "EXPIRED"]
    amount: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    currency: str | None = Field(default=None, min_length=1, max_length=16)
    commercial_source_references: list[str] = Field(default_factory=list, max_length=100)
    issue_evidence_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    decision_evidence_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    valid_until: datetime | None = None
    issued_at: datetime | None = None
    decision_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def consistent(self):
        timestamps = [
            self.created_at, self.updated_at, self.valid_until,
            self.issued_at, self.decision_at,
        ]
        for value in timestamps:
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError("PROPOSAL_TIMESTAMPS_MUST_BE_TIMEZONE_AWARE")
        if self.status == "DRAFT":
            if self.issued_at is not None or self.issue_evidence_ids:
                raise ValueError("DRAFT_PROPOSAL_CANNOT_BE_ISSUED")
            if self.decision_at is not None or self.decision_evidence_ids:
                raise ValueError("DRAFT_PROPOSAL_CANNOT_HAVE_DECISION")
        else:
            if self.amount is None or not self.currency:
                raise ValueError("ISSUED_PROPOSAL_REQUIRES_EXPLICIT_AMOUNT_AND_CURRENCY")
            if not self.commercial_source_references or not self.issue_evidence_ids:
                raise ValueError("ISSUED_PROPOSAL_REQUIRES_COMMERCIAL_SOURCE_AND_EVIDENCE")
            if self.issued_at is None:
                raise ValueError("ISSUED_PROPOSAL_REQUIRES_ISSUED_AT")
        if self.status in {"ACCEPTED", "REJECTED"}:
            if self.decision_at is None or not self.decision_evidence_ids:
                raise ValueError("PROPOSAL_DECISION_REQUIRES_EVIDENCE")
        elif self.decision_at is not None or self.decision_evidence_ids:
            raise ValueError("UNDECIDED_PROPOSAL_CANNOT_HAVE_DECISION_EVIDENCE")
        return self


class ProjectActivation(Model):
    activation_id: Identifier
    project_id: Identifier
    proposal_id: Identifier
    revision: int = Field(ge=1, strict=True)
    state: Literal["PENDING", "ACTIVE", "CANCELLED"]
    acceptance_evidence_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    activated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def consistent(self):
        for value in (self.created_at, self.updated_at, self.activated_at):
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError("PROJECT_ACTIVATION_TIMESTAMPS_MUST_BE_TIMEZONE_AWARE")
        if self.state == "ACTIVE":
            if self.activated_at is None or not self.acceptance_evidence_ids:
                raise ValueError("ACTIVE_PROJECT_REQUIRES_ACCEPTANCE_EVIDENCE")
        elif self.activated_at is not None:
            raise ValueError("NONACTIVE_PROJECT_CANNOT_HAVE_ACTIVATED_AT")
        return self
