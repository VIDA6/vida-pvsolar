"""Canonical project Asset Registry hierarchy over existing AssetRegisterItem truth.

The registry stores hierarchy and references only. Physical asset status, serial number,
equipment model, datasheet revision and evidence remain owned by AssetRegisterItem.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .lifecycle_records import AssetRegisterItem
from .models import Identifier, Model


AssetHierarchyLevel = Literal["SYSTEM", "SUBSYSTEM", "EQUIPMENT", "COMPONENT"]


class CanonicalAssetIndex(Model):
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    assets: list[AssetRegisterItem] = Field(default_factory=list, max_length=100000)

    @model_validator(mode="after")
    def unique_assets(self):
        ids = [item.asset_id for item in self.assets]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_CANONICAL_ASSET_ID")
        return self

    def by_id(self) -> dict[str, AssetRegisterItem]:
        return {item.asset_id: item for item in self.assets}

    def require(self, asset_id: str) -> AssetRegisterItem:
        item = self.by_id().get(asset_id)
        if item is None:
            raise ValueError("UNKNOWN_CANONICAL_ASSET")
        return item


class AssetHierarchyReference(Model):
    asset_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    hierarchy_level: AssetHierarchyLevel
    parent_asset_id: Identifier | None = None
    location_reference: Identifier | None = None
    drawing_reference: Identifier | None = None
    monitoring_reference: Identifier | None = None
    document_references: list[Identifier] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def unique_documents(self):
        if len(self.document_references) != len(set(self.document_references)):
            raise ValueError("DUPLICATE_ASSET_DOCUMENT_REFERENCE")
        return self


class AssetRegistrySnapshot(Model):
    registry_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    twin_id: Identifier | None = None
    revision: int = Field(ge=1, strict=True)
    supersedes_revision: int | None = Field(default=None, ge=1, strict=True)
    assets: list[AssetHierarchyReference] = Field(default_factory=list, max_length=100000)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def valid_registry(self):
        for value in (self.created_at, self.updated_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("ASSET_REGISTRY_TIMESTAMPS_MUST_BE_TIMEZONE_AWARE")
        if self.updated_at < self.created_at:
            raise ValueError("ASSET_REGISTRY_UPDATED_AT_PRECEDES_CREATED_AT")
        if self.revision == 1 and self.supersedes_revision is not None:
            raise ValueError("FIRST_ASSET_REGISTRY_REVISION_CANNOT_SUPERSEDE")
        if self.revision > 1 and self.supersedes_revision != self.revision - 1:
            raise ValueError("ASSET_REGISTRY_MUST_SUPERSEDE_IMMEDIATE_PREDECESSOR")

        ids = [item.asset_id for item in self.assets]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_ASSET_REGISTRY_ID")

        by_id = {item.asset_id: item for item in self.assets}
        allowed_parent_levels = {
            "SYSTEM": set(),
            "SUBSYSTEM": {"SYSTEM"},
            "EQUIPMENT": {"SYSTEM", "SUBSYSTEM"},
            "COMPONENT": {"EQUIPMENT", "COMPONENT"},
        }

        for item in self.assets:
            if item.tenant_id != self.tenant_id:
                raise ValueError("ASSET_REGISTRY_TENANT_CONTEXT_MISMATCH")
            if item.project_id != self.project_id:
                raise ValueError("ASSET_REGISTRY_PROJECT_CONTEXT_MISMATCH")
            if item.site_id != self.site_id:
                raise ValueError("ASSET_REGISTRY_SITE_CONTEXT_MISMATCH")

            if item.hierarchy_level == "SYSTEM":
                if item.parent_asset_id is not None:
                    raise ValueError("SYSTEM_ASSET_PARENT_IS_SITE_CONTEXT")
                continue

            if item.parent_asset_id is None:
                raise ValueError("NON_SYSTEM_ASSET_REQUIRES_PARENT")
            if item.parent_asset_id == item.asset_id:
                raise ValueError("ASSET_CANNOT_PARENT_ITSELF")
            parent = by_id.get(item.parent_asset_id)
            if parent is None:
                raise ValueError("UNKNOWN_PARENT_ASSET")
            if parent.hierarchy_level not in allowed_parent_levels[item.hierarchy_level]:
                raise ValueError("INVALID_ASSET_HIERARCHY_LEVEL_TRANSITION")

        parent_by_id = {item.asset_id: item.parent_asset_id for item in self.assets}
        for asset_id in by_id:
            seen: set[str] = set()
            current: str | None = asset_id
            while current is not None:
                if current in seen:
                    raise ValueError("ASSET_HIERARCHY_CYCLE")
                seen.add(current)
                current = parent_by_id.get(current)
        return self

    def semantic_payload(self) -> dict:
        data = self.model_dump(mode="json")
        data.pop("created_at", None)
        data.pop("updated_at", None)
        data["assets"] = sorted(
            [
                {
                    **item,
                    "document_references": sorted(item["document_references"]),
                }
                for item in data["assets"]
            ],
            key=lambda item: item["asset_id"],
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


class AssetRegistryAuditEvent(Model):
    event_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    registry_id: Identifier
    revision: int = Field(ge=1, strict=True)
    actor_id: str = Field(min_length=1, max_length=256)
    before_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    after_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    occurred_at: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("ASSET_REGISTRY_AUDIT_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self
