"""Wave 2 Engineering Verification contracts over canonical Vida results.

This module defines verification aggregation/traceability contracts only. It does
not replace source solvers, canonical evidence, StudyManifest, or the existing
professional/domain verification models.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from .evidence import safe_tree
from .graph import NodeType
from .models import Identifier, Model


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
VerificationRuleStatus = Literal[
    "PASS",
    "FAIL",
    "WARNING",
    "NOT_CHECKED",
    "BLOCKED",
    "NOT_APPLICABLE",
]
EngineeringVerificationStatus = VerificationRuleStatus


class VerificationTarget(Model):
    tenant_id: Identifier
    project_id: Identifier
    study_id: Identifier
    result_id: Identifier
    subject_type: NodeType = "RESULT"
    revision: int = Field(ge=1, strict=True)
    payload: dict[str, Any]
    payload_hash: Sha256
    source_engine_id: Identifier
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def target_safety(self):
        safe_tree(self.payload)
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("DUPLICATE_VERIFICATION_TARGET_EVIDENCE")
        return self


class EngineeringVerificationRule(Model):
    rule_id: Identifier
    calculation_id: Identifier
    value_path: list[str] = Field(min_length=1, max_length=64)
    independent_value: float
    tolerance: Annotated[float, Field(ge=0)]
    warning_tolerance: Annotated[float | None, Field(ge=0)] = None
    required_evidence_ids: list[Identifier] = Field(default_factory=list, max_length=1000)
    critical: bool = True
    required: bool = True
    applicable: bool = True

    @model_validator(mode="after")
    def rule_safety(self):
        if any(not str(part).strip() for part in self.value_path):
            raise ValueError("VERIFICATION_VALUE_PATH_REQUIRES_NONEMPTY_SEGMENTS")
        if len(self.required_evidence_ids) != len(set(self.required_evidence_ids)):
            raise ValueError("DUPLICATE_VERIFICATION_RULE_EVIDENCE")
        if (
            self.warning_tolerance is not None
            and self.warning_tolerance < self.tolerance
        ):
            raise ValueError("WARNING_TOLERANCE_MUST_NOT_BE_STRICTER_THAN_PASS_TOLERANCE")
        return self


class EngineeringVerificationRequest(Model):
    target: VerificationTarget
    rules: list[EngineeringVerificationRule] = Field(min_length=1, max_length=10000)
    verifier_id: Identifier
    verifier_version: Annotated[str, Field(min_length=1, max_length=128)]
    current_source_revision: int = Field(ge=1, strict=True)
    verified_at: datetime

    @model_validator(mode="after")
    def request_safety(self):
        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise ValueError("VERIFICATION_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        ids = [rule.rule_id for rule in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_VERIFICATION_RULE_ID")
        return self


class EngineeringVerificationRuleResult(Model):
    rule_id: Identifier
    calculation_id: Identifier
    status: VerificationRuleStatus
    primary_value: float | None = None
    independent_value: float | None = None
    tolerance: float | None = Field(default=None, ge=0)
    warning_tolerance: float | None = Field(default=None, ge=0)
    absolute_error: float | None = Field(default=None, ge=0)
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=1000)
    critical: bool = True
    required: bool = True
    applicable: bool = True
    reason_code: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def result_safety(self):
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("DUPLICATE_VERIFICATION_RESULT_EVIDENCE")
        if not self.applicable and self.status != "NOT_APPLICABLE":
            raise ValueError("NON_APPLICABLE_RULE_MUST_BE_NOT_APPLICABLE")
        return self


class VerificationCoverage(Model):
    total_rule_count: int = Field(ge=0, strict=True)
    applicable_rule_count: int = Field(ge=0, strict=True)
    not_applicable_rule_count: int = Field(ge=0, strict=True)
    required_rule_count: int = Field(ge=0, strict=True)
    checked_rule_count: int = Field(ge=0, strict=True)
    not_checked_rule_count: int = Field(ge=0, strict=True)
    blocked_rule_count: int = Field(ge=0, strict=True)
    coverage_fraction: Annotated[float | None, Field(ge=0, le=1)] = None

    @model_validator(mode="after")
    def coverage_consistency(self):
        if self.applicable_rule_count + self.not_applicable_rule_count != self.total_rule_count:
            raise ValueError("VERIFICATION_COVERAGE_TOTAL_MISMATCH")
        if self.required_rule_count > self.applicable_rule_count:
            raise ValueError("VERIFICATION_REQUIRED_COVERAGE_EXCEEDS_APPLICABLE")
        if self.applicable_rule_count == 0 and self.coverage_fraction is not None:
            raise ValueError("NON_APPLICABLE_VERIFICATION_HAS_NO_COVERAGE_FRACTION")
        return self


class EngineeringVerificationRecord(Model):
    verification_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    study_id: Identifier
    result_id: Identifier
    subject_type: NodeType = "RESULT"
    source_revision: int = Field(ge=1, strict=True)
    source_hash: Sha256
    source_engine_id: Identifier
    verifier_id: Identifier
    verifier_version: Annotated[str, Field(min_length=1, max_length=128)]
    status: EngineeringVerificationStatus
    reason_codes: list[str] = Field(default_factory=list, max_length=1000)
    rule_results: list[EngineeringVerificationRuleResult] = Field(default_factory=list, max_length=10000)
    coverage: VerificationCoverage
    verified_at: datetime

    @model_validator(mode="after")
    def record_safety(self):
        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise ValueError("VERIFICATION_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        ids = [item.rule_id for item in self.rule_results]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_VERIFICATION_RULE_RESULT")
        if self.coverage.total_rule_count != len(self.rule_results):
            raise ValueError("VERIFICATION_COVERAGE_RULE_COUNT_MISMATCH")
        return self

    def semantic_payload(self) -> dict:
        data = self.model_dump(mode="json")
        data.pop("verified_at", None)
        data["reason_codes"] = sorted(set(data["reason_codes"]))
        normalized = []
        for item in data["rule_results"]:
            normalized.append(
                {
                    **item,
                    "evidence_ids": sorted(item["evidence_ids"]),
                }
            )
        data["rule_results"] = sorted(normalized, key=lambda item: item["rule_id"])
        return data

    def semantic_hash(self) -> str:
        payload = json.dumps(
            self.semantic_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
