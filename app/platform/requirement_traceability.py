"""Requirement traceability over canonical RequirementRecord truth.

RequirementRecord owns requirement statement, source, compliance status and canonical
compliance evidence. This module owns only trace links, review evidence references,
responsibility metadata and immutable project-scoped traceability revisions.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model
from .professional import RequirementRecord


TraceStage = Literal[
    "INPUT",
    "CALCULATION",
    "RESULT",
    "DRAWING",
    "EQUIPMENT",
    "TEST",
    "EVIDENCE",
]


class CanonicalRequirementIndex(Model):
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    requirements: list[RequirementRecord] = Field(default_factory=list, max_length=100000)

    @model_validator(mode="after")
    def unique_requirements(self):
        ids = [item.requirement_id for item in self.requirements]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_CANONICAL_REQUIREMENT_ID")
        return self

    def by_id(self) -> dict[str, RequirementRecord]:
        return {item.requirement_id: item for item in self.requirements}

    def require(self, requirement_id: str) -> RequirementRecord:
        item = self.by_id().get(requirement_id)
        if item is None:
            raise ValueError("UNKNOWN_CANONICAL_REQUIREMENT")
        return item


class CanonicalTraceReference(Model):
    reference_id: Identifier
    stage: TraceStage
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    revision: int | None = Field(default=None, ge=1, strict=True)
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class CanonicalTraceReferenceIndex(Model):
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    references: list[CanonicalTraceReference] = Field(default_factory=list, max_length=100000)

    @model_validator(mode="after")
    def consistent(self):
        ids = [item.reference_id for item in self.references]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_CANONICAL_TRACE_REFERENCE")
        for item in self.references:
            if item.tenant_id != self.tenant_id:
                raise ValueError("TRACE_REFERENCE_TENANT_CONTEXT_MISMATCH")
            if item.project_id != self.project_id:
                raise ValueError("TRACE_REFERENCE_PROJECT_CONTEXT_MISMATCH")
            if item.site_id != self.site_id:
                raise ValueError("TRACE_REFERENCE_SITE_CONTEXT_MISMATCH")
        return self

    def by_id(self) -> dict[str, CanonicalTraceReference]:
        return {item.reference_id: item for item in self.references}

    def require(self, reference_id: str, *, stage: str | None = None) -> CanonicalTraceReference:
        item = self.by_id().get(reference_id)
        if item is None:
            raise ValueError("UNKNOWN_CANONICAL_TRACE_REFERENCE")
        if stage is not None and item.stage != stage:
            raise ValueError("TRACE_REFERENCE_STAGE_MISMATCH")
        return item


class RequirementTraceLink(Model):
    stage: TraceStage
    reference_id: Identifier


class RequirementTraceEntry(Model):
    requirement_id: Identifier
    links: list[RequirementTraceLink] = Field(default_factory=list, max_length=10000)
    review_evidence_ids: list[Identifier] = Field(default_factory=list, max_length=1000)
    deviation_reference: str | None = Field(default=None, max_length=2048)
    responsible_party: Identifier | None = None

    @model_validator(mode="after")
    def unique_links(self):
        keys = [(item.stage, item.reference_id) for item in self.links]
        if len(keys) != len(set(keys)):
            raise ValueError("DUPLICATE_REQUIREMENT_TRACE_LINK")
        if len(self.review_evidence_ids) != len(set(self.review_evidence_ids)):
            raise ValueError("DUPLICATE_REQUIREMENT_REVIEW_EVIDENCE")
        return self


class RequirementTraceabilitySnapshot(Model):
    traceability_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    twin_id: Identifier | None = None
    revision: int = Field(ge=1, strict=True)
    supersedes_revision: int | None = Field(default=None, ge=1, strict=True)
    requirements: list[RequirementTraceEntry] = Field(default_factory=list, max_length=100000)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def valid_snapshot(self):
        for value in (self.created_at, self.updated_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("REQUIREMENT_TRACE_TIMESTAMPS_MUST_BE_TIMEZONE_AWARE")
        if self.updated_at < self.created_at:
            raise ValueError("REQUIREMENT_TRACE_UPDATED_AT_PRECEDES_CREATED_AT")
        if self.revision == 1 and self.supersedes_revision is not None:
            raise ValueError("FIRST_REQUIREMENT_TRACE_REVISION_CANNOT_SUPERSEDE")
        if self.revision > 1 and self.supersedes_revision != self.revision - 1:
            raise ValueError("REQUIREMENT_TRACE_MUST_SUPERSEDE_IMMEDIATE_PREDECESSOR")

        ids = [item.requirement_id for item in self.requirements]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_REQUIREMENT_TRACE_ENTRY")
        return self

    def semantic_payload(self) -> dict:
        data = self.model_dump(mode="json")
        data.pop("created_at", None)
        data.pop("updated_at", None)
        normalized = []
        for item in data["requirements"]:
            normalized.append(
                {
                    **item,
                    "links": sorted(
                        item["links"],
                        key=lambda row: (row["stage"], row["reference_id"]),
                    ),
                    "review_evidence_ids": sorted(item["review_evidence_ids"]),
                }
            )
        data["requirements"] = sorted(
            normalized,
            key=lambda item: item["requirement_id"],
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


class RequirementTraceAuditEvent(Model):
    event_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    traceability_id: Identifier
    revision: int = Field(ge=1, strict=True)
    actor_id: str = Field(min_length=1, max_length=256)
    before_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    after_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    occurred_at: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("REQUIREMENT_TRACE_AUDIT_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self
