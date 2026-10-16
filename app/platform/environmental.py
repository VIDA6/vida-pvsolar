"""Evidence-based environmental metric contracts for Vida Energy Intelligence."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import ConfidenceLevel, NonNegative, SourceQuality
from .models import Identifier, Model


EnvironmentalMetric = Literal[
    "OPERATIONAL_GHG_CO2E",
    "EMBODIED_GHG_CO2E",
    "WATER_WITHDRAWAL",
    "WATER_CONSUMPTION",
]

GHGScope = Literal["SCOPE_1", "SCOPE_2", "SCOPE_3", "NOT_APPLICABLE"]
LifecycleStage = Literal[
    "OPERATIONS",
    "MANUFACTURING",
    "TRANSPORT",
    "CONSTRUCTION",
    "REPLACEMENT",
    "END_OF_LIFE",
    "OTHER",
    "NOT_APPLICABLE",
]


class EnvironmentalFactor(Model):
    factor_id: Identifier
    metric: EnvironmentalMetric
    activity_unit: str = Field(min_length=1, max_length=64)
    factor_value: NonNegative
    factor_numerator_unit: Literal["kgCO2e", "m3"]
    ghg_scope: GHGScope = "NOT_APPLICABLE"
    lifecycle_stage: LifecycleStage = "NOT_APPLICABLE"
    geography: str | None = Field(default=None, max_length=256)
    technology_or_carrier: str | None = Field(default=None, max_length=256)
    effective_date: date | None = None
    source: str = Field(min_length=1, max_length=512)
    source_quality: SourceQuality = "USER_PROVIDED"
    confidence: ConfidenceLevel = "UNKNOWN"
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="after")
    def coherent_factor(self):
        if self.metric in {"OPERATIONAL_GHG_CO2E", "EMBODIED_GHG_CO2E"}:
            if self.factor_numerator_unit != "kgCO2e":
                raise ValueError("GHG factor numerator unit must be kgCO2e")
        else:
            if self.factor_numerator_unit != "m3":
                raise ValueError("Water factor numerator unit must be m3")

        if self.metric == "OPERATIONAL_GHG_CO2E":
            if self.ghg_scope == "NOT_APPLICABLE":
                raise ValueError(
                    "Operational GHG factor requires explicit GHG scope"
                )
        elif self.metric == "EMBODIED_GHG_CO2E":
            if self.ghg_scope not in {"SCOPE_3", "NOT_APPLICABLE"}:
                raise ValueError(
                    "Embodied GHG factor may only use SCOPE_3 or NOT_APPLICABLE"
                )
        elif self.ghg_scope != "NOT_APPLICABLE":
            raise ValueError("Water factors must use ghg_scope=NOT_APPLICABLE")

        if (
            self.metric == "EMBODIED_GHG_CO2E"
            and self.lifecycle_stage == "NOT_APPLICABLE"
        ):
            raise ValueError(
                "Embodied GHG factor requires explicit lifecycle_stage"
            )
        if (
            self.metric == "OPERATIONAL_GHG_CO2E"
            and self.lifecycle_stage not in {"OPERATIONS", "NOT_APPLICABLE"}
        ):
            raise ValueError(
                "Operational GHG lifecycle_stage must be OPERATIONS or NOT_APPLICABLE"
            )
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate environmental factor evidence_id")
        return self


class EnvironmentalActivity(Model):
    activity_id: Identifier
    activity_value: NonNegative
    activity_unit: str = Field(min_length=1, max_length=64)
    factor: EnvironmentalFactor
    asset_id: Identifier | None = None
    region: str | None = Field(default=None, max_length=256)
    reporting_period: str | None = Field(default=None, max_length=128)
    source: str = Field(min_length=1, max_length=512)
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="after")
    def unit_match(self):
        if self.activity_unit.strip() != self.factor.activity_unit.strip():
            raise ValueError(
                "Environmental activity_unit must exactly match factor activity_unit"
            )
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate environmental activity evidence_id")
        return self


class ESGBoundary(Model):
    organizational_boundary: str = Field(min_length=1, max_length=1000)
    operational_boundary: str = Field(min_length=1, max_length=1000)
    reporting_period: str | None = Field(default=None, max_length=128)
    methodology_source: str | None = Field(default=None, max_length=512)
    included_categories: list[str] = Field(default_factory=list, max_length=100)
    excluded_categories: list[str] = Field(default_factory=list, max_length=100)
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="after")
    def boundary_integrity(self):
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Duplicate ESG boundary evidence_id")
        overlap = set(self.included_categories) & set(self.excluded_categories)
        if overlap:
            raise ValueError(
                "ESG boundary category cannot be both included and excluded"
            )
        return self


class EnvironmentalAssessmentRequest(Model):
    study_id: Identifier
    activities: list[EnvironmentalActivity] = Field(
        min_length=1,
        max_length=100000,
    )
    esg_boundary: ESGBoundary | None = None
    functional_output_value: NonNegative | None = None
    functional_output_unit: str | None = Field(default=None, max_length=64)
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def request_integrity(self):
        ids = [item.activity_id for item in self.activities]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate environmental activity_id")
        if (self.functional_output_value is None) != (
            self.functional_output_unit is None
        ):
            raise ValueError(
                "functional_output_value and functional_output_unit must be supplied together"
            )
        return self


class EnvironmentalActivityResult(Model):
    activity_id: Identifier
    metric: EnvironmentalMetric
    activity_value: NonNegative
    activity_unit: str
    factor_value: NonNegative
    result_value: NonNegative
    result_unit: Literal["kgCO2e", "m3"]
    ghg_scope: GHGScope
    lifecycle_stage: LifecycleStage
    factor_source: str
    factor_source_quality: SourceQuality
    factor_confidence: ConfidenceLevel
    warnings: list[str] = Field(default_factory=list)


class EnvironmentalAssessmentResult(Model):
    study_id: Identifier
    activity_results: list[EnvironmentalActivityResult]
    total_operational_ghg_kgco2e: NonNegative
    total_embodied_ghg_kgco2e: NonNegative
    total_ghg_kgco2e: NonNegative
    total_water_withdrawal_m3: NonNegative
    total_water_consumption_m3: NonNegative
    ghg_by_scope_kgco2e: dict[str, NonNegative] = Field(default_factory=dict)
    embodied_ghg_by_lifecycle_stage_kgco2e: dict[str, NonNegative] = Field(
        default_factory=dict
    )
    intensity_by_functional_output: dict[str, NonNegative] = Field(
        default_factory=dict
    )
    esg_boundary: ESGBoundary | None = None
    esg_score_provided: Literal[False] = False
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
