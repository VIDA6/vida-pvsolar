"""Vida-native support/ticket contracts.

Chatwoot OSS is an architecture reference only. No Chatwoot runtime or enterprise
content is embedded in Vida.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from .models import Identifier, Model


SupportChannel = Literal["WEB", "EMAIL", "PHONE", "API", "INTERNAL"]


class SupportMessage(Model):
    message_id: Identifier
    ticket_id: Identifier
    direction: Literal["INBOUND", "OUTBOUND", "INTERNAL_NOTE"]
    channel: SupportChannel
    sender_id: str = Field(min_length=1, max_length=256)
    body: str = Field(min_length=1, max_length=20000)
    created_at: datetime


class SupportInbox(Model):
    inbox_id: Identifier
    name: str = Field(min_length=1, max_length=256)
    channels: list[SupportChannel] = Field(min_length=1, max_length=10)
    active: bool = True
    updated_at: datetime


class SupportTemplate(Model):
    template_id: Identifier
    name: str = Field(min_length=1, max_length=256)
    body: str = Field(min_length=1, max_length=20000)
    active: bool = True
    updated_at: datetime


class SupportAuditEvent(Model):
    event_id: Identifier
    ticket_id: Identifier
    action: Literal[
        "CREATE", "UPDATE", "ASSIGN", "STATUS_CHANGE", "MESSAGE_ADDED"
    ]
    actor_id: str = Field(min_length=1, max_length=256)
    occurred_at: datetime
    before_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    after_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    changed_fields: list[str] = Field(default_factory=list, max_length=100)


class SupportSLAStatus(Model):
    ticket_id: Identifier
    evaluated_at: datetime
    first_response_state: Literal[
        "NOT_CHECKED", "PENDING", "MET", "BREACHED"
    ]
    resolution_state: Literal[
        "NOT_CHECKED", "PENDING", "MET", "BREACHED"
    ]
    first_response_at: datetime | None = None
    resolved_at: datetime | None = None
