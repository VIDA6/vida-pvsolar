"""Industrial production-impact and avoided-loss economics contracts."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from .energy_intelligence import EnergyCarrier, NonNegative, Positive
from .models import Identifier, Model
from .professional import LifecycleReplacement


UnitFraction = Annotated[float, Field(ge=0, le=1)]

ImpactMappingMethod = Literal[
    "DOWNTIME_RATE",
    "ENERGY_INTENSITY",
    "USER_SUPPLIED_LOST_PRODUCTION",
]
EconomicValueBasis = Literal[
    "CONTRIBUTION_MARGIN",
    "GROSS_PRODUCT_VALUE",
    "USER_DEFINED_LOSS_VALUE",
]


class ProductionImpactRequest(Model):
    study_id: Identifier
    carrier: EnergyCarrier
    energy_deficit_mwh: NonNegative
    deficit_duration_hours: NonNegative
    mapping_method: ImpactMappingMethod
    production_rate_units_per_hour: Positive | None = None
    energy_intensity_mwh_per_unit: Positive | None = None
    user_supplied_lost_production_units: NonNegative | None = None
    affected_production_fraction: UnitFraction = 1.0
    additional_shutdown_hours: NonNegative = 0.0
    restart_time_hours: NonNegative = 0.0
    economic_value_per_unit: NonNegative
    economic_value_basis: EconomicValueBasis
    scrap_units: NonNegative = 0.0
    scrap_cost_per_unit: NonNegative = 0.0
    restart_cost: NonNegative = 0.0
    additional_downtime_cost_per_hour: NonNegative = 0.0
    currency: str = Field(min_length=1, max_length=32)
    source: str = Field(min_length=1, max_length=512)
    assumptions: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def method_inputs(self):
        if self.mapping_method == "DOWNTIME_RATE":
            if self.production_rate_units_per_hour is None:
                raise ValueError(
                    "DOWNTIME_RATE requires production_rate_units_per_hour"
                )
        elif self.mapping_method == "ENERGY_INTENSITY":
            if self.energy_intensity_mwh_per_unit is None:
                raise ValueError(
                    "ENERGY_INTENSITY requires energy_intensity_mwh_per_unit"
                )
        elif self.mapping_method == "USER_SUPPLIED_LOST_PRODUCTION":
            if self.user_supplied_lost_production_units is None:
                raise ValueError(
                    "USER_SUPPLIED_LOST_PRODUCTION requires "
                    "user_supplied_lost_production_units"
                )
        if not self.currency.strip():
            raise ValueError("currency must be explicit")
        return self


class ProductionImpactResult(Model):
    study_id: Identifier
    carrier: EnergyCarrier
    mapping_method: ImpactMappingMethod
    energy_deficit_mwh: NonNegative
    deficit_duration_hours: NonNegative
    total_downtime_hours: NonNegative
    lost_production_units: NonNegative
    production_loss_value: NonNegative
    scrap_loss_value: NonNegative
    restart_cost: NonNegative
    additional_downtime_cost: NonNegative
    total_economic_loss: NonNegative
    cost_per_deficit_mwh: NonNegative | None = None
    economic_value_basis: EconomicValueBasis
    currency: str
    source: str
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ImpactAvoidanceFinanceRequest(Model):
    study_id: Identifier
    event_impact: ProductionImpactResult
    annual_event_frequency: NonNegative
    intervention_capex: NonNegative
    intervention_annual_opex: NonNegative
    residual_economic_loss_fraction: UnitFraction
    annual_escalation_fraction: float = Field(default=0.0, gt=-1, le=1)
    discount_rate: float = Field(default=0.0, ge=0, le=1)
    project_life_years: int = Field(ge=1, le=100, strict=True)
    replacements: list[LifecycleReplacement] = Field(default_factory=list)
    decommissioning_cost: NonNegative = 0.0
    salvage_value: NonNegative = 0.0
    residual_energy_deficit_fraction: UnitFraction | None = None
    residual_downtime_fraction: UnitFraction | None = None
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def replacement_currency_and_years(self):
        for replacement in self.replacements:
            if replacement.year > self.project_life_years:
                raise ValueError("Replacement outside project life")
        return self


class ImpactAvoidanceFinanceResult(Model):
    study_id: Identifier
    currency: str
    baseline_annual_impact_loss: NonNegative
    residual_annual_impact_loss: NonNegative
    annual_avoided_impact_loss: NonNegative
    baseline_discounted_lifecycle_cost: float
    intervention_discounted_lifecycle_cost: float
    intervention_project_discounted_lifecycle_cost: float
    incremental_npv: float
    irr: float | None = None
    irr_diagnostic: str
    simple_payback_years: float | None = None
    discounted_payback_years: float | None = None
    incremental_cashflows: list[float]
    discounted_incremental_cashflows: list[float]
    annual_avoided_deficit_mwh: NonNegative | None = None
    cost_per_avoided_deficit_mwh: NonNegative | None = None
    annual_avoided_downtime_hours: NonNegative | None = None
    cost_per_avoided_downtime_hour: NonNegative | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
