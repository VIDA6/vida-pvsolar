"""Wave 2 Part D — Engineering Change Intelligence contracts.

This module defines deterministic interpretation contracts over the completed
Semantic Engineering Diff result. It does not compare revisions, normalize
semantic payloads, traverse KnowledgeGraph dependencies, approve engineering
changes, or infer compliance conclusions.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .change_control import RequiredAction
from .equipment import Confidence
from .graph import NodeType
from .models import Identifier, Model
from .reproducibility import Sha256, sha256_structured
from .semantic_diff import SemanticChangeType, SemanticEngineeringDiffResult


AssessmentState = Literal[
    "NO_MATERIAL_CHANGE",
    "ASSESSED",
    "UNRESOLVED",
]

# LOW/MEDIUM/HIGH/CRITICAL deliberately reuses the repository's established
# professional severity vocabulary. NON_MATERIAL is specific to semantic-change
# interpretation and is not a new risk severity.
ChangeSignificance = Literal[
    "NON_MATERIAL",
    "LOW",
    "MEDIUM",
    "HIGH",
    "CRITICAL",
]

AssessmentReasonKind = Literal[
    "DETECTED_FACT",
    "INFERRED_IMPACT",
    "RECOMMENDED_ACTION",
    "UNRESOLVED",
]


class EngineeringChangeAssessmentRequest(Model):
    source_diff: SemanticEngineeringDiffResult
    # Metadata lookup only. Part D receives node types and never needs to
    # traverse a KnowledgeGraph to rediscover Part C impact.
    affected_subject_types: dict[Identifier, NodeType] = Field(default_factory=dict)
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def request_safety(self):
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("DUPLICATE_CHANGE_ASSESSMENT_EVIDENCE")
        return self


class EngineeringChangeProvenanceItem(Model):
    subject_id: Identifier
    subject_type: str = Field(min_length=1, max_length=128)
    change_type: SemanticChangeType
    before_revision: int | None = Field(default=None, ge=1, strict=True)
    after_revision: int | None = Field(default=None, ge=1, strict=True)
    before_hash: Sha256 | None = None
    after_hash: Sha256 | None = None
    before_semantic_hash: Sha256 | None = None
    after_semantic_hash: Sha256 | None = None


class EngineeringChangeProvenance(Model):
    source_diff_hash: Sha256
    before_revision: int = Field(ge=1, strict=True)
    after_revision: int = Field(ge=1, strict=True)
    before_hash: Sha256
    after_hash: Sha256
    before_semantic_hash: Sha256
    after_semantic_hash: Sha256
    changed_subject_ids: list[Identifier] = Field(default_factory=list, max_length=100000)
    changes: list[EngineeringChangeProvenanceItem] = Field(
        default_factory=list,
        max_length=100000,
    )

    @model_validator(mode="after")
    def provenance_consistency(self):
        ids = [item.subject_id for item in self.changes]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_CHANGE_PROVENANCE_SUBJECT")
        if sorted(ids) != sorted(self.changed_subject_ids):
            raise ValueError("CHANGE_PROVENANCE_SUBJECT_MISMATCH")
        return self


class AffectedEngineeringSubject(Model):
    subject_id: Identifier
    subject_type: NodeType | None = None
    impact: Literal["DIRECT", "TRANSITIVE"]
    stale: bool = True


class EngineeringChangeReason(Model):
    reason_code: Identifier
    kind: AssessmentReasonKind
    statement: str = Field(min_length=1, max_length=2048)
    subject_ids: list[Identifier] = Field(default_factory=list, max_length=10000)
    source_subject_ids: list[Identifier] = Field(default_factory=list, max_length=10000)
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=10000)
    rule_id: Identifier | None = None

    @model_validator(mode="after")
    def reason_traceability(self):
        if len(self.subject_ids) != len(set(self.subject_ids)):
            raise ValueError("DUPLICATE_REASON_SUBJECT")
        if len(self.source_subject_ids) != len(set(self.source_subject_ids)):
            raise ValueError("DUPLICATE_REASON_SOURCE_SUBJECT")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("DUPLICATE_REASON_EVIDENCE")
        return self


class EngineeringChangeAction(Model):
    # Reuses the existing construction change-control action vocabulary.
    action: RequiredAction
    target_id: Identifier
    reason_code: Identifier
    source_subject_ids: list[Identifier] = Field(min_length=1, max_length=100000)
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=10000)
    rule_id: Identifier

    @model_validator(mode="after")
    def action_traceability(self):
        if len(self.source_subject_ids) != len(set(self.source_subject_ids)):
            raise ValueError("DUPLICATE_ACTION_SOURCE_SUBJECT")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("DUPLICATE_ACTION_EVIDENCE")
        return self


class EngineeringChangeAssessment(Model):
    assessment_id: Identifier
    state: AssessmentState
    significance: ChangeSignificance | None = None
    summary: str = Field(min_length=1, max_length=4096)

    provenance: EngineeringChangeProvenance

    changed_subject_ids: list[Identifier] = Field(default_factory=list, max_length=100000)
    affected_subjects: list[AffectedEngineeringSubject] = Field(
        default_factory=list,
        max_length=100000,
    )
    stale_artifacts: list[Identifier] = Field(default_factory=list, max_length=100000)

    recalculation_required: bool = False
    revalidation_required: bool = False
    review_required: bool = False
    compliance_review_required: bool = False

    recommended_actions: list[EngineeringChangeAction] = Field(
        default_factory=list,
        max_length=100000,
    )
    reasons: list[EngineeringChangeReason] = Field(default_factory=list, max_length=100000)
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=10000)
    confidence: Confidence = "UNKNOWN"
    unknowns: list[str] = Field(default_factory=list, max_length=10000)
    limitations: list[str] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def assessment_consistency(self):
        if len(self.changed_subject_ids) != len(set(self.changed_subject_ids)):
            raise ValueError("DUPLICATE_ASSESSED_CHANGED_SUBJECT")
        affected_ids = [item.subject_id for item in self.affected_subjects]
        if len(affected_ids) != len(set(affected_ids)):
            raise ValueError("DUPLICATE_ASSESSED_AFFECTED_SUBJECT")
        if set(affected_ids) & set(self.changed_subject_ids):
            raise ValueError("CHANGED_SUBJECT_CANNOT_BE_AFFECTED_SUBJECT")
        if len(self.stale_artifacts) != len(set(self.stale_artifacts)):
            raise ValueError("DUPLICATE_STALE_ARTIFACT")
        if set(self.stale_artifacts) != {
            item.subject_id for item in self.affected_subjects if item.stale
        }:
            raise ValueError("STALE_ARTIFACTS_MUST_MATCH_AFFECTED_SUBJECTS")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("DUPLICATE_ASSESSMENT_EVIDENCE")

        if self.state == "NO_MATERIAL_CHANGE":
            if self.significance != "NON_MATERIAL":
                raise ValueError("NO_MATERIAL_CHANGE_REQUIRES_NON_MATERIAL_SIGNIFICANCE")
            if (
                self.changed_subject_ids
                or self.affected_subjects
                or self.stale_artifacts
                or self.recommended_actions
                or self.recalculation_required
                or self.revalidation_required
                or self.review_required
                or self.compliance_review_required
                or self.unknowns
            ):
                raise ValueError("NO_MATERIAL_CHANGE_CANNOT_CARRY_ENGINEERING_ACTIONS")

        elif self.state == "ASSESSED":
            if not self.changed_subject_ids:
                raise ValueError("ASSESSED_CHANGE_REQUIRES_CHANGED_SUBJECT")
            if self.significance in {None, "NON_MATERIAL"}:
                raise ValueError("ASSESSED_CHANGE_REQUIRES_MATERIAL_SIGNIFICANCE")

        elif self.state == "UNRESOLVED":
            if not self.unknowns:
                raise ValueError("UNRESOLVED_CHANGE_REQUIRES_UNKNOWN_REASON")
            if self.significance == "NON_MATERIAL":
                raise ValueError("UNRESOLVED_CHANGE_CANNOT_BE_NON_MATERIAL")

        has_recalculate = any(
            item.action == "RECALCULATE" for item in self.recommended_actions
        )
        if self.recalculation_required != has_recalculate:
            raise ValueError("RECALCULATION_FLAG_ACTION_MISMATCH")

        has_reverify = any(
            item.action == "REVERIFY" for item in self.recommended_actions
        )
        if self.revalidation_required != has_reverify:
            raise ValueError("REVALIDATION_FLAG_ACTION_MISMATCH")

        return self

    def semantic_hash(self) -> str:
        data = self.model_dump(mode="python")
        data["changed_subject_ids"] = sorted(data["changed_subject_ids"])
        data["stale_artifacts"] = sorted(data["stale_artifacts"])
        data["evidence_ids"] = sorted(data["evidence_ids"])
        data["unknowns"] = sorted(data["unknowns"])
        data["limitations"] = sorted(data["limitations"])
        data["provenance"]["changed_subject_ids"] = sorted(
            data["provenance"]["changed_subject_ids"]
        )
        data["provenance"]["changes"] = sorted(
            data["provenance"]["changes"],
            key=lambda item: (item["subject_id"], item["change_type"]),
        )
        data["affected_subjects"] = sorted(
            data["affected_subjects"],
            key=lambda item: item["subject_id"],
        )
        for item in data["recommended_actions"]:
            item["source_subject_ids"] = sorted(item["source_subject_ids"])
            item["evidence_ids"] = sorted(item["evidence_ids"])
        data["recommended_actions"] = sorted(
            data["recommended_actions"],
            key=lambda item: (item["target_id"], item["action"], item["reason_code"]),
        )
        for item in data["reasons"]:
            item["subject_ids"] = sorted(item["subject_ids"])
            item["source_subject_ids"] = sorted(item["source_subject_ids"])
            item["evidence_ids"] = sorted(item["evidence_ids"])
        data["reasons"] = sorted(
            data["reasons"],
            key=lambda item: (
                item["kind"],
                item["reason_code"],
                tuple(item["subject_ids"]),
                tuple(item["source_subject_ids"]),
                item.get("rule_id") or "",
            ),
        )
        return sha256_structured(data)
