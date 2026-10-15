"""Canonical external-intake contracts for SolarSanj/Pars Energy integrations."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .catalog_search import CatalogSelectionPin
from .loads import ProjectLoadInstance
from .models import Identifier, Model

IntegrationSource = Literal["SOLARSANJ", "PARS_ENERGY"]
RequestStatus = Literal["RECEIVED", "VALIDATED", "CONVERTED", "INVALID"]
EngineeringReadiness = Literal[
    "READY_FOR_ENGINEERING", "NEEDS_INFORMATION", "INVALID"
]


class IntegrationCustomer(Model):
    customer_id: str | None = Field(default=None, max_length=256)
    full_name: str | None = Field(default=None, max_length=256)
    company: str | None = Field(default=None, max_length=256)
    phone: str | None = Field(default=None, max_length=128)
    email: str | None = Field(default=None, max_length=320)

    @model_validator(mode="after")
    def identifiable(self):
        if not any(
            (
                self.customer_id,
                self.full_name,
                self.company,
                self.phone,
                self.email,
            )
        ):
            raise ValueError(
                "Customer requires customer_id, full_name, company, phone or email"
            )
        return self


class IntegrationSite(Model):
    site_id: str | None = Field(default=None, max_length=256)
    latitude_deg: Annotated[float, Field(ge=-90, le=90)] | None = None
    longitude_deg: Annotated[float, Field(ge=-180, le=180)] | None = None
    address: str | None = Field(default=None, max_length=1024)
    province: str | None = Field(default=None, max_length=256)
    city: str | None = Field(default=None, max_length=256)
    site_type: str | None = Field(default=None, max_length=128)
    geometry: dict | None = None
    crs: str = Field(default="EPSG:4326", max_length=256)

    @model_validator(mode="after")
    def coordinates_together(self):
        if (self.latitude_deg is None) != (self.longitude_deg is None):
            raise ValueError("Site latitude/longitude must be supplied together")
        # External intake may be incomplete. Missing location is a readiness
        # blocker, not a schema-validation failure, so no placeholder location
        # is fabricated merely to persist the request.
        return self
class AttachmentReference(Model):
    name: str = Field(min_length=1, max_length=512)
    media_type: str | None = Field(default=None, max_length=256)
    reference: str | None = Field(default=None, max_length=2048)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")


class IncomingRequestPayload(Model):
    source_request_id: str = Field(min_length=1, max_length=256)
    correlation_id: str | None = Field(default=None, max_length=256)
    customer: IntegrationCustomer
    site: IntegrationSite
    loads: list[dict] = Field(default_factory=list, max_length=10000)
    bill: dict | None = None
    requirements: dict = Field(default_factory=dict)
    equipment_preferences: list[dict] = Field(default_factory=list, max_length=100)
    attachments: list[AttachmentReference] = Field(default_factory=list, max_length=100)


class IncomingRequest(Model):
    request_id: Identifier
    source: IntegrationSource
    source_request_id: str
    correlation_id: str | None = None
    customer: IntegrationCustomer
    site: IntegrationSite
    loads: list[dict]
    bill: dict | None
    requirements: dict
    equipment_preferences: list[dict]
    attachments: list[AttachmentReference]
    status: RequestStatus
    engineering_readiness: EngineeringReadiness
    blockers: list[str] = Field(default_factory=list, max_length=100)
    received_at: datetime
    raw_payload_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    payload_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    project_id: Identifier | None = None
class IncomingRequestReceipt(Model):
    request: IncomingRequest
    idempotent_replay: bool


class ProjectIntakeDraft(Model):
    project_id: Identifier
    request_id: Identifier
    source: IntegrationSource
    source_request_id: str
    correlation_id: str | None = None
    revision: int = Field(default=1, ge=1, strict=True)
    customer: IntegrationCustomer
    site: IntegrationSite
    loads: list[ProjectLoadInstance] = Field(default_factory=list, max_length=10000)
    bill_record: dict | None = None
    requirements: dict = Field(default_factory=dict)
    equipment_preferences: list[CatalogSelectionPin] = Field(default_factory=list, max_length=100)
    unresolved_equipment_preferences: list[dict] = Field(default_factory=list, max_length=100)
    blockers: list[str] = Field(default_factory=list, max_length=100)
    engineering_readiness: EngineeringReadiness
    created_at: datetime


class IntegrationInboxPage(Model):
    items: list[IncomingRequest]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    has_more: bool
