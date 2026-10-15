"""Vida-native CRM domain contracts.

Corteza is an architecture reference only. These contracts remain Vida-owned and
use stable customer/company/site/project/study identifiers already present in Vida.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from .models import Identifier, Model


CRMSource = Literal["PARS_ENERGY", "SOLARSANJ", "MANUAL", "OTHER"]
CRMSubjectType = Literal[
    "LEAD", "CUSTOMER", "COMPANY", "OPPORTUNITY", "PROJECT", "STUDY"
]


class Lead(Model):
    lead_id: Identifier
    source: CRMSource
    correlation_id: str | None = Field(default=None, max_length=256)
    source_request_id: str | None = Field(default=None, max_length=256)
    integration_request_id: Identifier | None = None
    customer_id: Identifier | None = None
    company_id: Identifier | None = None
    site_id: Identifier | None = None
    status: Literal["NEW", "QUALIFYING", "QUALIFIED", "DISQUALIFIED", "CONVERTED"]
    created_at: datetime


class Customer(Model):
    customer_id: Identifier
    name: str = Field(min_length=1, max_length=256)
    phone: str | None = Field(default=None, max_length=128)
    email: str | None = Field(default=None, max_length=320)


class Company(Model):
    company_id: Identifier
    name: str = Field(min_length=1, max_length=256)


class Opportunity(Model):
    opportunity_id: Identifier
    lead_id: Identifier | None = None
    customer_id: Identifier | None = None
    company_id: Identifier | None = None
    site_id: Identifier | None = None
    project_id: Identifier | None = None
    study_id: Identifier | None = None
    owner_id: Identifier | None = None
    status: Literal["OPEN", "QUALIFIED", "PROPOSAL", "WON", "LOST"]
    created_at: datetime


class ProjectReference(Model):
    project_id: Identifier
    correlation_id: str | None = Field(default=None, max_length=256)
    source_request_ids: list[str] = Field(default_factory=list, max_length=100)
    study_ids: list[Identifier] = Field(default_factory=list, max_length=100)


class FollowUp(Model):
    follow_up_id: Identifier
    subject_type: CRMSubjectType
    subject_id: Identifier
    due_at: datetime | None = None
    status: Literal["OPEN", "DONE", "CANCELLED"] = "OPEN"
    note: str | None = Field(default=None, max_length=2000)


class Ticket(Model):
    """Canonical Vida support ticket linked to stable CRM/project IDs."""

    ticket_id: Identifier
    subject_type: Literal["CUSTOMER", "COMPANY", "PROJECT"]
    subject_id: Identifier
    status: Literal[
        "OPEN", "IN_PROGRESS", "WAITING_CUSTOMER", "RESOLVED", "CLOSED"
    ]
    title: str = Field(min_length=1, max_length=512)
    priority: Literal["LOW", "NORMAL", "HIGH", "URGENT"] = "NORMAL"
    channel: Literal["WEB", "EMAIL", "PHONE", "API", "INTERNAL"] = "INTERNAL"
    assigned_to: Identifier | None = None
    sla_first_response_due_at: datetime | None = None
    sla_resolution_due_at: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None


class CRMActivity(Model):
    activity_id: Identifier
    subject_type: CRMSubjectType
    subject_id: Identifier
    activity_type: Literal["NOTE", "CALL", "EMAIL", "MEETING", "STATUS_CHANGE"]
    occurred_at: datetime
    actor_id: str = Field(min_length=1, max_length=256)
    note: str | None = Field(default=None, max_length=4000)


class CRMTask(Model):
    task_id: Identifier
    subject_type: CRMSubjectType
    subject_id: Identifier
    title: str = Field(min_length=1, max_length=512)
    status: Literal["OPEN", "IN_PROGRESS", "DONE", "CANCELLED"] = "OPEN"
    priority: Literal["LOW", "NORMAL", "HIGH", "URGENT"] = "NORMAL"
    owner_id: Identifier | None = None
    due_at: datetime | None = None
    created_at: datetime


CRMScalar = str | int | float | bool | None


class CRMCustomField(Model):
    subject_type: CRMSubjectType
    subject_id: Identifier
    field_key: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$"
    )
    value: CRMScalar
    updated_at: datetime


class CRMOwnership(Model):
    subject_type: CRMSubjectType
    subject_id: Identifier
    owner_type: Literal["USER", "TEAM"]
    owner_id: Identifier
    assigned_at: datetime


class CRMAuditEvent(Model):
    event_id: Identifier
    subject_type: CRMSubjectType
    subject_id: Identifier
    action: Literal["CREATE", "UPDATE", "LINK"]
    actor_id: str = Field(min_length=1, max_length=256)
    occurred_at: datetime
    before_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    after_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    changed_fields: list[str] = Field(default_factory=list, max_length=200)


class CRMIntegrationHandoff(Model):
    lead: Lead
    customer: Customer | None = None
    company: Company | None = None
    project: ProjectReference | None = None
    idempotent_replay: bool
