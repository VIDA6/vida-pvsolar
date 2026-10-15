"""Controlled construction-change impact records over the canonical KnowledgeGraph.

ConstructionChangeRecord remains the canonical change state. This module adds
immutable impact-assessment records only.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


RequiredAction = Literal[
    "REVIEW",
    "RECALCULATE",
    "REGENERATE",
    "REISSUE",
    "RECOMMISSION",
    "REVERIFY",
]


class ChangeImpactItem(Model):
    affected_id: Identifier
    node_type: str = Field(min_length=1, max_length=128)
    impact: Literal["DIRECT", "TRANSITIVE"]
    required_action: RequiredAction
    previous_hash: str | None = None


class ChangeImpactAssessment(Model):
    assessment_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    change_id: Identifier
    changed_artifact_ids: list[Identifier] = Field(min_length=1, max_length=1000)
    affected: list[ChangeImpactItem] = Field(default_factory=list, max_length=10000)
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=1000)
    created_at: datetime

    @model_validator(mode="after")
    def valid_assessment(self):
        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("CHANGE_IMPACT_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        if len(self.changed_artifact_ids) != len(set(self.changed_artifact_ids)):
            raise ValueError("DUPLICATE_CHANGED_ARTIFACT")
        ids = [item.affected_id for item in self.affected]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_AFFECTED_ARTIFACT")
        if set(ids) & set(self.changed_artifact_ids):
            raise ValueError("CHANGED_ARTIFACT_CANNOT_BE_REPORTED_AS_AFFECTED")
        return self

    def semantic_payload(self) -> dict:
        data = self.model_dump(mode="json")
        data.pop("created_at", None)
        data["changed_artifact_ids"] = sorted(data["changed_artifact_ids"])
        data["evidence_ids"] = sorted(data["evidence_ids"])
        data["affected"] = sorted(
            data["affected"],
            key=lambda row: row["affected_id"],
        )
        return data

    def semantic_hash(self) -> str:
        payload = json.dumps(
            self.semantic_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ChangeControlAuditEvent(Model):
    event_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    change_id: Identifier
    action: Literal["PROPOSED", "IMPACT_REVIEWED", "APPROVED", "REJECTED", "APPLIED"]
    actor_id: str = Field(min_length=1, max_length=256)
    assessment_id: Identifier | None = None
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=1000)
    occurred_at: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("CHANGE_CONTROL_AUDIT_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self
