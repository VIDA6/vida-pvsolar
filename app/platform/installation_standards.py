
"""Domain models for PV installation standards and compliance.

Metadata and rule definitions are not evidence of formal certification.
Rules must be technically approved before compliance can be asserted.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class RuleType(str, Enum):
    NUMERIC = "NUMERIC"
    BOOLEAN = "BOOLEAN"
    DOCUMENT = "DOCUMENT"
    INSPECTION = "INSPECTION"


class RuleApproval(str, Enum):
    DRAFT = "DRAFT"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    RETIRED = "RETIRED"


class ComplianceStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    BLOCKED = "BLOCKED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_CHECKED = "NOT_CHECKED"


class InstallationStandard(Model):
    standard_id: str = Field(min_length=1)
    identifier: str = Field(min_length=1)
    title: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    edition: str = Field(min_length=1)
    official_url: str = Field(min_length=1)
    jurisdictions: list[str] = Field(default_factory=list)
    source_verified: bool = False
    authorized_text_access: bool = False


class InstallationRule(Model):
    rule_id: str = Field(min_length=1)
    standard_id: str = Field(min_length=1)
    standard_clause: str = Field(min_length=1)
    description: str = Field(min_length=1)
    rule_type: RuleType
    approval: RuleApproval = RuleApproval.DRAFT

    jurisdictions: list[str] = Field(default_factory=list)
    system_types: list[str] = Field(default_factory=list)
    required_inputs: list[str] = Field(default_factory=list)
    required_evidence_ids: list[str] = Field(default_factory=list)

    # Configuration, not an automatically authoritative IEC limit.
    parameters: dict[str, Any] = Field(default_factory=dict)
    critical: bool = True


class InstallationEvidence(Model):
    evidence_id: str = Field(min_length=1)
    evidence_type: str = Field(min_length=1)
    description: str = Field(min_length=1)
    source_reference: str | None = None
    verified: bool = False


class InstallationComplianceResult(Model):
    rule_id: str = Field(min_length=1)
    status: ComplianceStatus
    reason_code: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    observed_value: Any | None = None
    evaluated_at: datetime

    @model_validator(mode="after")
    def validate_result(self):
        if self.evaluated_at.tzinfo is None:
            raise ValueError("EVALUATION_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self


class InstallationComplianceReport(Model):
    project_id: str = Field(min_length=1)
    jurisdiction: str = Field(min_length=1)
    system_type: str = Field(min_length=1)
    results: list[InstallationComplianceResult] = Field(default_factory=list)
    overall_status: ComplianceStatus = ComplianceStatus.NOT_CHECKED
    formal_certification: bool = False

    @model_validator(mode="after")
    def prevent_unsupported_certification(self):
        if self.formal_certification:
            raise ValueError("FORMAL_CERTIFICATION_NOT_SUPPORTED")
        return self
