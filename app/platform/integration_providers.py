"""Provider-neutral contracts for external API integrations.

These models preserve external identity and provenance before data is promoted
into Vida domain truth. Provider records must never be merged by display name.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, Field, model_validator

from .models import Identifier, Model


ProviderId = Annotated[
    str,
    Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9_.:-]{0,126}[A-Za-z0-9])?$",
    ),
]
ProviderQuality = Literal["UNVERIFIED", "VERIFIED", "MEASURED"]
CoordinateQuality = Literal[
    "VALID",
    "NOT_PROVIDED",
    "INVALID_PROVIDER_COORDINATES",
]
ProviderConnectionState = Literal[
    "CONFIG_MISSING",
    "AUTH_FAILED",
    "PERMISSION_DENIED",
    "PROVIDER_UNREACHABLE",
    "INVALID_RESPONSE",
    "CONNECTED",
]
CanonicalProviderKind = Literal[
    "INCOMING_REQUEST",
    "PROJECT_SITE",
    "EXTERNAL_ASSET",
    "MEASUREMENT_EVIDENCE",
    "COMMERCIAL_RECORD",
    "PROVIDER_RECORD",
]


class ExternalIdentity(Model):
    provider: ProviderId = Field(
        validation_alias=AliasChoices("provider", "provider_id")
    )
    resource_type: str = Field(min_length=1, max_length=128)
    external_id: str = Field(min_length=1, max_length=256)

    @property
    def provider_id(self) -> ProviderId:
        return self.provider


class ProviderProvenance(Model):
    provider: ProviderId = Field(
        validation_alias=AliasChoices("provider", "provider_id")
    )
    external_id: str = Field(min_length=1, max_length=256)
    source_endpoint: str = Field(min_length=1, max_length=512)
    retrieved_at: datetime
    source_revision: str | None = Field(default=None, max_length=256)
    source_version: str | None = Field(default=None, max_length=256)
    quality: ProviderQuality = "UNVERIFIED"

    @property
    def provider_id(self) -> ProviderId:
        return self.provider

    @model_validator(mode="after")
    def aware_timestamp(self):
        if self.retrieved_at.tzinfo is None or self.retrieved_at.utcoffset() is None:
            raise ValueError("PROVIDER_RETRIEVED_AT_MUST_BE_TIMEZONE_AWARE")
        return self


class ExternalAssetSnapshot(Model):
    """Read-only provider asset candidate.

    This is deliberately not AssetRegisterItem. Promotion into the canonical
    Asset Register requires an explicit identity binding plus lifecycle/baseline
    evidence; online/offline provider telemetry is not enough to infer that.
    """

    asset_candidate_id: Identifier
    provider: ProviderId = Field(
        validation_alias=AliasChoices("provider", "provider_id")
    )
    external_id: str = Field(min_length=1, max_length=256)
    asset_type: str = Field(min_length=1, max_length=128)
    plant_external_id: str | None = Field(default=None, max_length=256)
    manufacturer: str | None = Field(default=None, max_length=256)
    model: str | None = Field(default=None, max_length=256)
    serial_number: str | None = Field(default=None, max_length=256)
    rated_power_kw: float | None = Field(default=None, ge=0)
    online: bool | None = None
    provider_status: str | None = Field(default=None, max_length=128)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @property
    def provider_id(self) -> ProviderId:
        return self.provider


class ProviderMappedRecord(Model):
    identity: ExternalIdentity
    canonical_kind: CanonicalProviderKind
    canonical_id: Identifier
    canonical_payload: dict[str, Any]
    provenance: ProviderProvenance
    raw_payload_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @staticmethod
    def hash_payload(payload: Any) -> str:
        encoded = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


class ProviderPage(Model):
    provider: ProviderId = Field(
        validation_alias=AliasChoices("provider", "provider_id")
    )
    resource_type: str = Field(min_length=1, max_length=128)
    page: int = Field(ge=1)
    count: int = Field(ge=0)
    next_page: int | None = Field(default=None, ge=1)
    previous_page: int | None = Field(default=None, ge=1)
    records: list[ProviderMappedRecord] = Field(default_factory=list, max_length=1000)
    retrieved_at: datetime

    @property
    def provider_id(self) -> ProviderId:
        return self.provider


class ProviderConnectionResult(Model):
    state: ProviderConnectionState
    endpoint: str
    http_status: int | None = None
    response_type: str | None = None
    record_count: int | None = Field(default=None, ge=0)
    mapping_result: str | None = None
