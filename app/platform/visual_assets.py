"""Vida-owned visual asset provenance and engineering annotation contracts.

Provider tools may transform or render these assets, but canonical evidence/report
truth, lineage, hashes and engineering role remain Vida-owned.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


AssetType = Literal[
    "PHOTO", "SITE_PHOTO", "SATELLITE_IMAGE", "MAP", "PV_LAYOUT", "SLD",
    "SCHEMATIC", "CHART", "DIAGRAM", "THERMAL_IMAGE", "DRONE_IMAGE",
    "EQUIPMENT_PHOTO", "REPORT_COVER", "MARKETING_VISUAL", "LOGO", "ICON", "OTHER",
]
ArtifactClass = Literal["ENGINEERING", "COMMERCIAL", "MARKETING", "INTERNAL"]
SourceType = Literal["ORIGINAL", "DERIVED", "PRESENTATION_ONLY"]
EvidenceRole = Literal[
    "ENGINEERING_EVIDENCE", "ENGINEERING_VISUALIZATION", "PRESENTATION_ART", "NONE"
]
TransformationOperation = Literal[
    "CROP", "RESIZE", "ROTATE", "PERSPECTIVE", "EXPOSURE", "CONTRAST",
    "SHARPEN", "BACKGROUND", "ANNOTATION", "REDACTION", "COMPOSITION",
    "VECTORIZE", "FORMAT_CONVERSION",
]
AnnotationType = Literal[
    "ARROW", "CALLOUT", "LABEL", "DIMENSION_REFERENCE", "EQUIPMENT_ID",
    "ISSUE_MARKER", "ZONE", "BOUNDARY", "WARNING", "NORTH_ARROW", "SCALE_REFERENCE",
]
VisualReferenceKind = Literal[
    "EVIDENCE", "REPORT", "DOCUMENT", "DRAWING", "ASSET", "SITE", "STUDY", "CAD_DOCUMENT"
]


class CanonicalVisualReference(Model):
    reference_id: Identifier
    kind: VisualReferenceKind
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    revision: int | None = Field(default=None, ge=1, strict=True)
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class CanonicalVisualReferenceIndex(Model):
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    references: list[CanonicalVisualReference] = Field(default_factory=list, max_length=100000)

    @model_validator(mode="after")
    def consistent(self):
        ids = [item.reference_id for item in self.references]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_CANONICAL_VISUAL_REFERENCE")
        for item in self.references:
            if item.tenant_id != self.tenant_id:
                raise ValueError("VISUAL_REFERENCE_TENANT_CONTEXT_MISMATCH")
            if item.project_id != self.project_id:
                raise ValueError("VISUAL_REFERENCE_PROJECT_CONTEXT_MISMATCH")
            if item.site_id != self.site_id:
                raise ValueError("VISUAL_REFERENCE_SITE_CONTEXT_MISMATCH")
        return self

    def by_id(self) -> dict[str, CanonicalVisualReference]:
        return {item.reference_id: item for item in self.references}

    def require(self, reference_id: str, *, kind: str | None = None) -> CanonicalVisualReference:
        item = self.by_id().get(reference_id)
        if item is None:
            raise ValueError("UNKNOWN_CANONICAL_VISUAL_REFERENCE")
        if kind is not None and item.kind != kind:
            raise ValueError("CANONICAL_VISUAL_REFERENCE_KIND_MISMATCH")
        return item


class VisualTransformation(Model):
    operation: TransformationOperation
    provider: str = Field(min_length=1, max_length=128)
    provider_version: str | None = Field(default=None, max_length=128)
    timestamp: datetime
    parent_asset_id: Identifier
    generative: bool = False
    destructive: bool = False
    parameters: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def aware(self):
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("VISUAL_TRANSFORMATION_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self


class VisualAsset(Model):
    asset_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    study_id: Identifier | None = None
    asset_type: AssetType
    artifact_class: ArtifactClass
    source_type: SourceType
    source_reference_id: Identifier
    mime_type: str = Field(min_length=1, max_length=128)
    width_px: int | None = Field(default=None, gt=0, le=100000, strict=True)
    height_px: int | None = Field(default=None, gt=0, le=100000, strict=True)
    dpi: float | None = Field(default=None, gt=0, le=2400)
    color_space: str | None = Field(default=None, max_length=64)
    file_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime
    revision: int = Field(default=1, ge=1, strict=True)
    supersedes_revision: int | None = Field(default=None, ge=1, strict=True)
    original_asset_id: Identifier | None = None
    parent_asset_id: Identifier | None = None
    transformation_history: list[VisualTransformation] = Field(default_factory=list, max_length=200)
    evidence_role: EvidenceRole = "NONE"
    engineering_relevance: str | None = Field(default=None, max_length=2000)
    report_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)
    approved_for_report: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def lineage_and_evidence_safety(self):
        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("VISUAL_ASSET_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        if self.revision == 1 and self.supersedes_revision is not None:
            raise ValueError("FIRST_VISUAL_ASSET_REVISION_CANNOT_SUPERSEDE")
        if self.revision > 1 and self.supersedes_revision != self.revision - 1:
            raise ValueError("VISUAL_ASSET_MUST_SUPERSEDE_IMMEDIATE_PREDECESSOR")

        if self.source_type == "ORIGINAL":
            if self.parent_asset_id is not None or self.transformation_history:
                raise ValueError("ORIGINAL_VISUAL_ASSET_CANNOT_HAVE_TRANSFORM_HISTORY")
            if self.original_asset_id not in {None, self.asset_id}:
                raise ValueError("ORIGINAL_ASSET_ID_MUST_BE_SELF_OR_NULL")
        else:
            if self.parent_asset_id is None:
                raise ValueError("DERIVED_VISUAL_ASSET_REQUIRES_PARENT")
            if self.original_asset_id is None:
                raise ValueError("DERIVED_VISUAL_ASSET_REQUIRES_ORIGINAL")
            if not self.transformation_history:
                raise ValueError("DERIVED_VISUAL_ASSET_REQUIRES_TRANSFORMATION_HISTORY")
            if self.transformation_history[-1].parent_asset_id != self.parent_asset_id:
                raise ValueError("VISUAL_TRANSFORMATION_PARENT_MISMATCH")

        if self.evidence_role == "ENGINEERING_EVIDENCE":
            forbidden = {"BACKGROUND", "COMPOSITION"}
            if any(
                item.generative or item.operation in forbidden
                for item in self.transformation_history
            ):
                raise ValueError("ENGINEERING_EVIDENCE_TRANSFORMATION_FORBIDDEN")
            if self.source_type == "PRESENTATION_ONLY":
                raise ValueError("ENGINEERING_EVIDENCE_CANNOT_BE_PRESENTATION_ONLY")

        if self.artifact_class == "ENGINEERING" and self.evidence_role == "PRESENTATION_ART":
            raise ValueError("ENGINEERING_ARTIFACT_CANNOT_BE_PRESENTATION_ART")
        if self.approved_for_report and not self.report_reference_ids:
            raise ValueError("REPORT_APPROVAL_REQUIRES_REPORT_REFERENCE")
        if len(self.report_reference_ids) != len(set(self.report_reference_ids)):
            raise ValueError("DUPLICATE_VISUAL_REPORT_REFERENCE")
        return self

    def semantic_payload(self) -> dict:
        data = self.model_dump(mode="json")
        data["report_reference_ids"] = sorted(data["report_reference_ids"])
        return data

    def semantic_hash(self) -> str:
        payload = json.dumps(
            self.semantic_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class VisualAssetIndex(Model):
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    assets: list[VisualAsset] = Field(default_factory=list, max_length=100000)

    @model_validator(mode="after")
    def valid_lineage(self):
        ids = [item.asset_id for item in self.assets]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_VISUAL_ASSET_ID")
        by_id = {item.asset_id: item for item in self.assets}
        for item in self.assets:
            if item.tenant_id != self.tenant_id:
                raise ValueError("VISUAL_ASSET_TENANT_CONTEXT_MISMATCH")
            if item.project_id != self.project_id:
                raise ValueError("VISUAL_ASSET_PROJECT_CONTEXT_MISMATCH")
            if item.site_id != self.site_id:
                raise ValueError("VISUAL_ASSET_SITE_CONTEXT_MISMATCH")
            if item.source_type != "ORIGINAL":
                parent = by_id.get(item.parent_asset_id or "")
                original = by_id.get(item.original_asset_id or "")
                if parent is None:
                    raise ValueError("UNKNOWN_VISUAL_PARENT_ASSET")
                if original is None:
                    raise ValueError("UNKNOWN_VISUAL_ORIGINAL_ASSET")
                if original.source_type != "ORIGINAL":
                    raise ValueError("VISUAL_ORIGINAL_ASSET_MUST_BE_ORIGINAL")
        return self

    def by_id(self) -> dict[str, VisualAsset]:
        return {item.asset_id: item for item in self.assets}


class AnnotationGeometry(Model):
    coordinate_space: Literal["NORMALIZED_IMAGE", "PIXEL", "LOCAL_METRIC", "GEO_REFERENCE"]
    points: list[tuple[float, float]] = Field(min_length=1, max_length=1000)
    reference_id: Identifier | None = None


class EngineeringAnnotation(Model):
    annotation_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    asset_id: Identifier
    type: AnnotationType
    geometry: AnnotationGeometry
    label: str | None = Field(default=None, max_length=1000)
    finding_id: Identifier | None = None
    equipment_id: Identifier | None = None
    study_id: Identifier | None = None
    created_at: datetime
    revision: int = Field(default=1, ge=1, strict=True)
    source_reference_id: Identifier | None = None

    @model_validator(mode="after")
    def aware(self):
        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise ValueError("VISUAL_ANNOTATION_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self


class VisualAssetAuditEvent(Model):
    event_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    asset_id: Identifier
    revision: int = Field(ge=1, strict=True)
    actor_id: str = Field(min_length=1, max_length=256)
    semantic_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    occurred_at: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("VISUAL_ASSET_AUDIT_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self
