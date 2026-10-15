"""Canonical Digital Project Twin reference model.

The twin is an immutable, revisioned index over existing Vida truth.
It never duplicates engineering payloads and never infers approval.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


TwinState = Literal[
    "DESIGN",
    "APPROVED_DESIGN",
    "ISSUED_FOR_CONSTRUCTION",
    "AS_BUILT",
    "CURRENT_OPERATIONAL_STATE",
]

CanonicalReferenceKind = Literal[
    "PROJECT",
    "SITE",
    "STUDY",
    "ASSET",
    "DOCUMENT",
    "DRAWING",
    "REPORT",
    "PROPOSAL",
    "QUOTE",
    "DESIGN_REVISION",
    "APPROVED_DESIGN_REVISION",
    "IFC_REVISION",
    "AS_BUILT_REVISION",
    "OPERATIONAL_REVISION",
    "COMMISSIONING",
    "EVIDENCE",
]

TwinLayer = Literal[
    "SITE",
    "WEATHER",
    "RESOURCE",
    "PV",
    "BESS",
    "ELECTRICAL",
    "STRUCTURAL",
    "CIVIL",
    "ASSETS",
    "DOCUMENTS",
    "COMMISSIONING",
    "MONITORING",
    "O_AND_M",
    "COMMERCIAL_REFERENCES",
    "SUPPORT",
]


class CanonicalTwinReference(Model):
    reference_id: Identifier
    kind: CanonicalReferenceKind
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    study_id: Identifier | None = None
    revision: int | None = Field(default=None, ge=1, strict=True)
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=100)


class CanonicalTwinIndex(Model):
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    study_id: Identifier | None = None
    references: list[CanonicalTwinReference] = Field(default_factory=list, max_length=50000)

    @model_validator(mode="after")
    def consistent(self):
        ids = [item.reference_id for item in self.references]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_CANONICAL_TWIN_REFERENCE")
        for item in self.references:
            if item.tenant_id != self.tenant_id:
                raise ValueError("CROSS_TENANT_TWIN_REFERENCE")
            if item.project_id != self.project_id:
                raise ValueError("CROSS_PROJECT_TWIN_REFERENCE")
            if item.site_id != self.site_id:
                raise ValueError("CROSS_SITE_TWIN_REFERENCE")
            if self.study_id is not None and item.study_id not in {None, self.study_id}:
                raise ValueError("CROSS_STUDY_TWIN_REFERENCE")
        return self

    def by_id(self) -> dict[str, CanonicalTwinReference]:
        return {item.reference_id: item for item in self.references}

    def require(self, reference_id: str, *, kind: str | None = None) -> CanonicalTwinReference:
        item = self.by_id().get(reference_id)
        if item is None:
            raise ValueError("UNKNOWN_CANONICAL_TWIN_REFERENCE")
        if kind is not None and item.kind != kind:
            raise ValueError("CANONICAL_TWIN_REFERENCE_KIND_MISMATCH")
        return item


class TwinLayerReference(Model):
    layer: TwinLayer
    reference_ids: list[Identifier] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def unique_references(self):
        if len(self.reference_ids) != len(set(self.reference_ids)):
            raise ValueError("DUPLICATE_TWIN_LAYER_REFERENCE")
        return self


class TwinLifecycleReference(Model):
    reference_id: Identifier
    revision: int = Field(ge=1, strict=True)
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=100)


class DigitalProjectTwin(Model):
    twin_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    study_id: Identifier | None = None
    activation_id: Identifier
    revision: int = Field(ge=1, strict=True)
    supersedes_revision: int | None = Field(default=None, ge=1, strict=True)
    lifecycle_state: TwinState = "DESIGN"
    design_revision_reference: Identifier | None = None
    approved_design: TwinLifecycleReference | None = None
    issued_for_construction: TwinLifecycleReference | None = None
    as_built: TwinLifecycleReference | None = None
    operational: TwinLifecycleReference | None = None
    layers: list[TwinLayerReference] = Field(default_factory=list, max_length=100)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def valid_twin(self):
        for value in (self.created_at, self.updated_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("TWIN_TIMESTAMPS_MUST_BE_TIMEZONE_AWARE")
        if self.updated_at < self.created_at:
            raise ValueError("TWIN_UPDATED_AT_PRECEDES_CREATED_AT")

        layer_names = [item.layer for item in self.layers]
        if len(layer_names) != len(set(layer_names)):
            raise ValueError("DUPLICATE_TWIN_LAYER")

        if self.revision == 1 and self.supersedes_revision is not None:
            raise ValueError("FIRST_TWIN_REVISION_CANNOT_SUPERSEDE")
        if self.revision > 1 and self.supersedes_revision != self.revision - 1:
            raise ValueError("TWIN_REVISION_MUST_SUPERSEDE_IMMEDIATE_PREDECESSOR")

        if self.lifecycle_state == "APPROVED_DESIGN" and self.approved_design is None:
            raise ValueError("APPROVED_DESIGN_REQUIRES_EXPLICIT_REFERENCE_EVIDENCE")
        if self.lifecycle_state == "ISSUED_FOR_CONSTRUCTION" and self.issued_for_construction is None:
            raise ValueError("IFC_REQUIRES_EXPLICIT_REFERENCE_EVIDENCE")
        if self.lifecycle_state == "AS_BUILT" and self.as_built is None:
            raise ValueError("AS_BUILT_REQUIRES_EXPLICIT_REFERENCE_EVIDENCE")
        if self.lifecycle_state == "CURRENT_OPERATIONAL_STATE" and self.operational is None:
            raise ValueError("CURRENT_OPERATIONAL_STATE_REQUIRES_EXPLICIT_REFERENCE_EVIDENCE")
        return self

    def reference_ids(self) -> list[str]:
        values: set[str] = set()
        if self.design_revision_reference:
            values.add(self.design_revision_reference)
        for item in (self.approved_design, self.issued_for_construction, self.as_built, self.operational):
            if item is not None:
                values.add(item.reference_id)
                values.update(item.evidence_ids)
        for layer in self.layers:
            values.update(layer.reference_ids)
        return sorted(values)

    def semantic_payload(self) -> dict:
        data = self.model_dump(mode="json")
        data.pop("created_at", None)
        data.pop("updated_at", None)
        data["layers"] = sorted(
            [
                {
                    **item,
                    "reference_ids": sorted(item["reference_ids"]),
                }
                for item in data["layers"]
            ],
            key=lambda item: item["layer"],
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


class TwinAuditEvent(Model):
    event_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    twin_id: Identifier
    revision: int = Field(ge=1, strict=True)
    action: Literal["CREATE", "TRANSITION"]
    actor_id: str = Field(min_length=1, max_length=256)
    from_state: TwinState | None = None
    to_state: TwinState
    before_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    after_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    occurred_at: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("TWIN_AUDIT_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        if self.action == "CREATE" and self.from_state is not None:
            raise ValueError("TWIN_CREATE_AUDIT_CANNOT_HAVE_FROM_STATE")
        if self.action == "TRANSITION" and self.from_state is None:
            raise ValueError("TWIN_TRANSITION_AUDIT_REQUIRES_FROM_STATE")
        return self
