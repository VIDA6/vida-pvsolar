"""Vida physical and component/system exergy-analysis contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


class ExergyReferenceEnvironment(Model):
    ambient_temperature_k: Positive
    ambient_pressure_pa: Positive
    fluid: str = Field(min_length=1, max_length=128)
    property_backend: str = Field(min_length=1, max_length=128)
    source: str = Field(min_length=1, max_length=512)


class PhysicalExergyRequest(Model):
    """Legacy-compatible explicit h/s physical-exergy request.

    New work should provide the reference-environment metadata fields or use
    PhysicalExergyPropertyRequest, which evaluates h/s consistently through the
    controlled thermophysical property service.
    """

    state_id: Identifier
    enthalpy_j_per_kg: float
    entropy_j_per_kg_k: float
    reference_enthalpy_j_per_kg: float
    reference_entropy_j_per_kg_k: float
    ambient_temperature_k: Positive
    ambient_pressure_pa: Positive | None = None
    fluid: str | None = None
    property_backend: str | None = None
    reference_source: str | None = None
    mass_flow_kg_s: NonNegative | None = None
    source: str = Field(min_length=1, max_length=512)


class PhysicalExergyPropertyRequest(Model):
    state_id: Identifier
    state_temperature_k: Positive
    state_pressure_pa: Positive
    reference_environment: ExergyReferenceEnvironment
    mass_flow_kg_s: NonNegative | None = None
    source: str = Field(min_length=1, max_length=512)


class PhysicalExergyResult(Model):
    state_id: Identifier
    specific_physical_exergy_j_per_kg: float
    exergy_rate_kw: float | None = None
    ambient_temperature_k: Positive
    ambient_pressure_pa: Positive | None = None
    fluid: str | None = None
    property_backend: str | None = None
    reference_source: str | None = None
    state_enthalpy_j_per_kg: float | None = None
    state_entropy_j_per_kg_k: float | None = None
    reference_enthalpy_j_per_kg: float | None = None
    reference_entropy_j_per_kg_k: float | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ExergyComponentDestruction(Model):
    component_id: Identifier
    exergy_destruction_kw: NonNegative
    source: str = Field(min_length=1, max_length=512)


class ExergyComponentBalanceRequest(Model):
    component_id: Identifier
    fuel_exergy_kw: Positive
    product_exergy_kw: NonNegative
    loss_exergy_kw: NonNegative = 0.0
    reference_environment: ExergyReferenceEnvironment
    reported_exergy_destruction_kw: NonNegative | None = None
    absolute_balance_tolerance_kw: NonNegative = 1e-6
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def plausible_balance(self):
        tolerance = float(self.absolute_balance_tolerance_kw)
        if (
            float(self.product_exergy_kw) + float(self.loss_exergy_kw)
            > float(self.fuel_exergy_kw) + tolerance
        ):
            raise ValueError(
                "Component exergy balance is inconsistent: product + loss "
                "exceeds fuel exergy"
            )
        return self


class ExergyComponentBalanceResult(Model):
    component_id: Identifier
    fuel_exergy_kw: Positive
    product_exergy_kw: NonNegative
    loss_exergy_kw: NonNegative
    exergy_destruction_kw: NonNegative
    exergy_efficiency: float = Field(ge=0, le=1)
    reported_exergy_destruction_kw: NonNegative | None = None
    reported_balance_residual_kw: float | None = None
    reference_environment: ExergyReferenceEnvironment
    source: str
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ExergyBalanceRequest(Model):
    study_id: Identifier
    fuel_exergy_kw: Positive
    product_exergy_kw: NonNegative
    loss_exergy_kw: NonNegative = 0.0
    component_destructions: list[ExergyComponentDestruction] = Field(
        default_factory=list,
        max_length=10000,
    )
    energy_loss_kw: float | None = None
    reference_environment: ExergyReferenceEnvironment | None = None
    absolute_balance_tolerance_kw: NonNegative | None = None
    source: str = Field(min_length=1, max_length=512)


class ExergyBalanceResult(Model):
    study_id: Identifier
    fuel_exergy_kw: Positive
    product_exergy_kw: NonNegative
    loss_exergy_kw: NonNegative
    exergy_destruction_kw: NonNegative
    exergy_efficiency: float = Field(ge=0)
    component_destruction_sum_kw: NonNegative | None = None
    component_balance_residual_kw: float | None = None
    energy_loss_kw: float | None = None
    reference_environment: ExergyReferenceEnvironment | None = None
    absolute_balance_tolerance_kw: NonNegative
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AdvancedExergyDecompositionFoundation(Model):
    study_id: Identifier
    stage: Literal[
        "AVOIDABLE_UNAVOIDABLE_SCHEMA",
        "ENDOGENOUS_EXOGENOUS_SCHEMA",
        "EXERGOECONOMIC_SCHEMA",
    ]
    status: Literal["FOUNDATION_ONLY"] = "FOUNDATION_ONLY"
    required_inputs: list[str]
    source: str
    limitations: list[str] = Field(default_factory=list)

class ExergoeconomicComponentBasis(Model):
    component_id: Identifier
    fuel_exergy_kw: Positive
    product_exergy_kw: NonNegative
    capital_cost_rate_per_hour: NonNegative | None = None
    om_cost_rate_per_hour: NonNegative | None = None
    supplied_fuel_exergy_cost_per_gj: NonNegative | None = None
    source: str = Field(min_length=1, max_length=512)


class ExergoeconomicFoundationRequest(Model):
    study_id: Identifier
    currency: str = Field(min_length=1, max_length=32)
    price_base_year: int | None = Field(default=None, ge=1900, le=2200)
    reference_environment: ExergyReferenceEnvironment
    methodology_source: str | None = None
    components: list[ExergoeconomicComponentBasis] = Field(
        min_length=1,
        max_length=10000,
    )
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def unique_components(self):
        ids = [item.component_id for item in self.components]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate exergoeconomic component_id")
        return self


class ExergoeconomicFoundationAssessment(Model):
    study_id: Identifier
    status: Literal["FOUNDATION_ONLY"] = "FOUNDATION_ONLY"
    currency: str
    price_base_year: int | None = None
    ready_for_future_cost_balance: bool
    blockers: list[str] = Field(default_factory=list)
    required_future_outputs: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

