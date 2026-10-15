"""Revisioned Technical Intake contracts bridging CRM/integration to study triage."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from .models import Identifier, Model


class TechnicalIntakeItem(Model):
    item_key: str = Field(min_length=1, max_length=128)
    category: Literal[
        "SITE", "ENERGY_BASIS", "REQUIREMENTS", "EQUIPMENT", "STUDY_SELECTION", "OTHER"
    ]
    state: Literal["PROVIDED", "MISSING", "NOT_REQUIRED", "NOT_CHECKED"]
    blocking: bool
    source_reference: str | None = Field(default=None, max_length=1024)
    note: str | None = Field(default=None, max_length=1024)


class TechnicalIntake(Model):
    intake_id: Identifier
    project_id: Identifier
    source_request_id: str = Field(min_length=1, max_length=256)
    correlation_id: str | None = Field(default=None, max_length=256)
    crm_lead_id: Identifier | None = None
    project_intake_revision: int = Field(ge=1, strict=True)
    revision: int = Field(ge=1, strict=True)
    requested_studies: list[str] = Field(default_factory=list, max_length=50)
    items: list[TechnicalIntakeItem] = Field(max_length=100)
    blockers: list[str] = Field(default_factory=list, max_length=100)
    readiness: Literal["NEEDS_INFORMATION", "READY_FOR_TRIAGE", "INVALID"]
    required_completeness: float = Field(ge=0, le=1)
    source_references: list[str] = Field(default_factory=list, max_length=100)
    created_at: datetime
