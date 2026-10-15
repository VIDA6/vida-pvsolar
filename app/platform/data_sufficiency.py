"""Study-specific Data Sufficiency contracts over Technical Intake."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


class StudyDataRequirement(Model):
    requirement_key: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$"
    )
    intake_item_key: str = Field(min_length=1, max_length=128)
    blocking: bool = True
    description: str | None = Field(default=None, max_length=1024)


class StudyRequirementSet(Model):
    study_type: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$"
    )
    version: str = Field(default="1", min_length=1, max_length=64)
    requirements: list[StudyDataRequirement] = Field(min_length=1, max_length=100)
    source_reference: str | None = Field(default=None, max_length=1024)

    @model_validator(mode="after")
    def unique_requirements(self):
        keys = [item.requirement_key for item in self.requirements]
        if len(keys) != len(set(keys)):
            raise ValueError("DUPLICATE_DATA_REQUIREMENT_KEY")
        return self


class DataSufficiencyCheck(Model):
    study_type: str
    requirement_key: str
    intake_item_key: str
    blocking: bool
    state: Literal["SATISFIED", "MISSING", "NOT_CHECKED"]
    source_reference: str | None = None


class StudySufficiencySummary(Model):
    study_type: str
    readiness: Literal["READY", "NEEDS_INFORMATION", "NOT_CHECKED"]
    required_total: int = Field(ge=0)
    required_satisfied: int = Field(ge=0)
    required_completeness: float = Field(ge=0, le=1)


class DataSufficiencyAssessment(Model):
    assessment_id: Identifier
    intake_id: Identifier
    intake_revision: int = Field(ge=1, strict=True)
    requirement_set_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    requested_studies: list[str] = Field(default_factory=list, max_length=50)
    study_summaries: list[StudySufficiencySummary] = Field(default_factory=list, max_length=50)
    checks: list[DataSufficiencyCheck] = Field(default_factory=list, max_length=5000)
    blockers: list[str] = Field(default_factory=list, max_length=500)
    readiness: Literal[
        "READY_FOR_ORCHESTRATION", "NEEDS_INFORMATION", "NOT_CHECKED", "INVALID"
    ]
    created_at: datetime
