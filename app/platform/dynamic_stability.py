"""Vida dynamic-stability study contracts.

No dynamic solver is implemented in Vida Core. GPL-licensed ANDES remains an
external/reference boundary only.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


DynamicStudyType = Literal[
    "TIME_DOMAIN",
    "SMALL_SIGNAL",
    "FREQUENCY_RESPONSE",
    "VOLTAGE_STABILITY_SCREENING",
]


class DynamicModelReference(Model):
    asset_id: Identifier
    model_family: str = Field(min_length=1, max_length=128)
    parameter_set_id: Identifier
    source: str = Field(min_length=1, max_length=512)
    validated: bool = False


class DynamicDisturbance(Model):
    disturbance_id: Identifier
    disturbance_type: Literal[
        "GENERATOR_TRIP",
        "LOAD_STEP",
        "LINE_TRIP",
        "FAULT",
        "SETPOINT_STEP",
        "CUSTOM",
    ]
    start_time_s: NonNegative
    clearing_time_s: NonNegative | None = None
    target_ids: list[Identifier] = Field(min_length=1)
    magnitude: float | None = None
    unit: str | None = None
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def times(self):
        if (
            self.clearing_time_s is not None
            and self.clearing_time_s < self.start_time_s
        ):
            raise ValueError(
                "Dynamic disturbance clearing_time_s cannot precede start_time_s"
            )
        return self


class DynamicStabilityStudyRequest(Model):
    study_id: Identifier
    study_type: DynamicStudyType
    network_case_id: Identifier
    power_flow_case_id: Identifier
    dynamic_models: list[DynamicModelReference] = Field(default_factory=list)
    disturbances: list[DynamicDisturbance] = Field(default_factory=list)
    simulation_end_time_s: Positive | None = None
    nominal_frequency_hz: Positive
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def study_requirements(self):
        if self.study_type == "TIME_DOMAIN":
            if self.simulation_end_time_s is None:
                raise ValueError(
                    "TIME_DOMAIN study requires simulation_end_time_s"
                )
            if not self.disturbances:
                raise ValueError(
                    "TIME_DOMAIN study requires at least one disturbance"
                )
        return self


class DynamicStabilityFoundationAssessment(Model):
    study_id: Identifier
    status: Literal["FOUNDATION_ONLY"] = "FOUNDATION_ONLY"
    study_type: DynamicStudyType
    dynamic_model_count: int = Field(ge=0, strict=True)
    validated_dynamic_model_count: int = Field(ge=0, strict=True)
    disturbance_count: int = Field(ge=0, strict=True)
    data_sufficient_for_external_solver: bool
    blockers: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
