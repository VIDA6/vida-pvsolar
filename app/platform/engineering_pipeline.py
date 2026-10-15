"""Unified Engineering Pipeline facade over existing Vida engines."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from .evidence import CanonicalEvidence
from .grid import GridNetwork
from .models import DesignRequirements, Identifier, Model
from .reproducibility import ArtifactReference, StudyManifest
from .rooftop import RooftopStudyRequest


PipelineState = Literal[
    "INPUT_REQUIRED",
    "READY_FOR_GEOMETRY",
    "GEOMETRY_READY",
    "LAYOUT_READY",
    "ELECTRICAL_READY",
    "SIMULATION_READY",
    "FINANCE_READY",
    "REPORT_READY",
    "BLOCKED",
]

PipelineStageStatus = Literal[
    "SUCCESS",
    "PARTIAL",
    "SKIPPED",
    "BLOCKED",
    "NOT_CHECKED",
]


class PipelineStageResult(Model):
    stage: Annotated[str, Field(min_length=1, max_length=128)]
    status: PipelineStageStatus
    reason_code: Annotated[str | None, Field(max_length=128)] = None
    reason: Annotated[str | None, Field(max_length=1024)] = None
    reference: Annotated[str | None, Field(max_length=1024)] = None


class UnifiedEngineeringPipelineRequest(Model):
    study_id: Identifier
    project_id: Identifier
    site_reference: Annotated[str | None, Field(max_length=1024)] = None
    latitude: Annotated[float | None, Field(ge=-90, le=90)] = None
    longitude: Annotated[float | None, Field(ge=-180, le=180)] = None
    rooftop: RooftopStudyRequest | None = None
    design: DesignRequirements | None = None
    grid_network: GridNetwork | None = None

    @model_validator(mode="after")
    def consistency(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        if self.design is not None and self.design.project_id != self.project_id:
            raise ValueError("design.project_id must match pipeline project_id")
        return self


class UnifiedEngineeringPipelineResult(Model):
    study_id: Identifier
    project_id: Identifier
    site_reference: str | None = None
    state: PipelineState
    stages: list[PipelineStageResult] = Field(default_factory=list, max_length=100)
    blockers: list[str] = Field(default_factory=list, max_length=200)
    warnings: list[str] = Field(default_factory=list, max_length=200)
    evidence: list[CanonicalEvidence] = Field(default_factory=list, max_length=5000)
    confidence: str | float | None = None
    layout_summary: dict[str, Any] | None = None
    electrical_summary: dict[str, Any] | None = None
    simulation_summary: dict[str, Any] | None = None
    financial_summary: dict[str, Any] | None = None
    bom_summary: list[dict[str, Any]] | None = None
    boq_summary: list[dict[str, Any]] | None = None
    engineering_package: dict[str, Any] | None = None
    engineering_package_reference: ArtifactReference | None = None
    diagram_references: list[ArtifactReference] = Field(default_factory=list, max_length=100)
    report_reference: ArtifactReference | None = None
    study_manifest: StudyManifest
    study_manifest_reference: ArtifactReference

    @model_validator(mode="after")
    def no_false_report_ready(self):
        if self.state == "REPORT_READY" and self.report_reference is None:
            raise ValueError("REPORT_READY requires report_reference")
        return self
