"""Project activation -> commissioning gate -> support handoff contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


class CommissioningRequirement(Model):
    check_id: Identifier
    acceptable_statuses: list[Literal["PASS", "WARNING"]] = Field(min_length=1, max_length=2)
    evidence_required: bool = True

    @model_validator(mode="after")
    def unique_statuses(self):
        if len(self.acceptable_statuses) != len(set(self.acceptable_statuses)):
            raise ValueError("DUPLICATE_ACCEPTABLE_COMMISSIONING_STATUS")
        return self


class CommissioningPolicy(Model):
    policy_id: Identifier
    revision: int = Field(ge=1, strict=True)
    requirements: list[CommissioningRequirement] = Field(min_length=1, max_length=500)
    source_reference: str = Field(min_length=1, max_length=1024)

    @model_validator(mode="after")
    def unique_checks(self):
        ids = [item.check_id for item in self.requirements]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_COMMISSIONING_REQUIREMENT")
        return self


class CommissioningGateResult(Model):
    check_id: Identifier
    state: Literal["SATISFIED", "MISSING", "UNACCEPTABLE", "MISSING_EVIDENCE"]
    observed_status: Literal["PASS", "WARNING", "FAIL", "NOT_CHECKED"] | None = None
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=100)


class CommissioningGateAssessment(Model):
    assessment_id: Identifier
    project_id: Identifier
    activation_id: Identifier
    policy_id: Identifier
    policy_revision: int = Field(ge=1, strict=True)
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    state: Literal["BLOCKED", "READY_FOR_HANDOVER"]
    blockers: list[str] = Field(default_factory=list, max_length=500)
    results: list[CommissioningGateResult] = Field(default_factory=list, max_length=500)
    created_at: datetime

    @model_validator(mode="after")
    def consistent(self):
        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("COMMISSIONING_ASSESSMENT_TIMESTAMP_MUST_BE_AWARE")
        if self.state == "BLOCKED" and not self.blockers:
            raise ValueError("BLOCKED_COMMISSIONING_REQUIRES_BLOCKERS")
        if self.state == "READY_FOR_HANDOVER" and self.blockers:
            raise ValueError("READY_COMMISSIONING_CANNOT_HAVE_BLOCKERS")
        return self


class SupportHandoffRecord(Model):
    handoff_id: Identifier
    project_id: Identifier
    activation_id: Identifier
    commissioning_assessment_id: Identifier
    handover_id: Identifier
    state: Literal["READY_FOR_SUPPORT"] = "READY_FOR_SUPPORT"
    support_subject_type: Literal["PROJECT"] = "PROJECT"
    support_subject_id: Identifier
    source_references: list[str] = Field(min_length=1, max_length=100)
    created_at: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("SUPPORT_HANDOFF_TIMESTAMP_MUST_BE_AWARE")
        if self.support_subject_id != self.project_id:
            raise ValueError("SUPPORT_HANDOFF_SUBJECT_MUST_MATCH_PROJECT")
        return self
