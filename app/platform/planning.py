"""Solver-neutral capacity-expansion planning contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import EnergyCarrier, NonNegative, Positive
from .models import Fraction, Identifier, Model


class PlanningExistingAsset(Model):
    asset_id: Identifier
    technology: str
    carrier: EnergyCarrier
    region: str
    capacity_mw: NonNegative
    energy_capacity_mwh: NonNegative | None = None
    efficiency: Fraction | None = None
    availability_fraction: Fraction | None = None
    availability_profile: list[Fraction] | None = Field(
        default=None, min_length=1, max_length=100000
    )
    variable_opex_per_mwh: NonNegative = 0.0
    fixed_opex_per_mw_year: NonNegative = 0.0
    retirement_year: int | None = Field(default=None, ge=1800, le=2500)
    source: str


class PlanningCandidateAsset(Model):
    candidate_id: Identifier
    technology: str
    carrier: EnergyCarrier
    region: str
    maximum_new_capacity_mw: NonNegative
    maximum_new_energy_capacity_mwh: NonNegative | None = None
    capex_per_mw: NonNegative
    capex_per_mwh: NonNegative | None = None
    variable_opex_per_mwh: NonNegative = 0.0
    fixed_opex_per_mw_year: NonNegative = 0.0
    fuel_cost_per_mwh_fuel: NonNegative | None = None
    efficiency: Fraction | None = None
    storage_charge_efficiency: Fraction | None = None
    storage_discharge_efficiency: Fraction | None = None
    storage_soc_min: Fraction | None = None
    storage_soc_max: Fraction | None = None
    storage_initial_soc: Fraction | None = None
    storage_loss_rate_per_hour: Fraction | None = None
    storage_terminal_policy: Literal['EQUAL_INITIAL'] | None = None
    availability_fraction: Fraction | None = None
    availability_profile: list[Fraction] | None = Field(
        default=None, min_length=1, max_length=100000
    )
    lifetime_years: Positive
    construction_time_years: NonNegative = 0.0
    source: str

    @model_validator(mode='after')
    def candidate_integrity(self):
        energy_declared = self.maximum_new_energy_capacity_mwh is not None
        if energy_declared != (self.capex_per_mwh is not None):
            raise ValueError(
                'Storage planning candidate requires both maximum_new_energy_capacity_mwh and capex_per_mwh'
            )
        storage_fields = (
            self.storage_charge_efficiency,
            self.storage_discharge_efficiency,
            self.storage_soc_min,
            self.storage_soc_max,
            self.storage_initial_soc,
            self.storage_loss_rate_per_hour,
            self.storage_terminal_policy,
        )
        if any(value is not None for value in storage_fields) and not energy_declared:
            raise ValueError(
                'Storage operating parameters require an energy-capacity candidate'
            )
        if energy_declared:
            if float(self.maximum_new_capacity_mw) <= 0:
                raise ValueError('Storage planning candidate requires positive MW capacity')
            if float(self.maximum_new_energy_capacity_mwh or 0) <= 0:
                raise ValueError('Storage planning candidate requires positive MWh capacity')
            if self.fuel_cost_per_mwh_fuel is not None:
                raise ValueError('Storage planning candidate cannot declare fuel cost')
            if self.efficiency is not None:
                raise ValueError(
                    'Storage planning candidate must use explicit charge/discharge efficiencies'
                )
            if (
                self.storage_soc_min is not None
                and self.storage_soc_max is not None
                and self.storage_soc_min >= self.storage_soc_max
            ):
                raise ValueError('Storage planning candidate requires soc_min < soc_max')
            if self.storage_initial_soc is not None:
                if self.storage_soc_min is None or self.storage_soc_max is None:
                    raise ValueError('Storage initial SOC requires explicit soc_min and soc_max')
                if not self.storage_soc_min <= self.storage_initial_soc <= self.storage_soc_max:
                    raise ValueError('Storage initial SOC must lie within SOC bounds')
            for name in ('storage_charge_efficiency', 'storage_discharge_efficiency'):
                value = getattr(self, name)
                if value is not None and float(value) <= 0:
                    raise ValueError(f'{name} must be positive')
        return self


class PlanningDemandSeries(Model):
    demand_id: Identifier
    region: str
    carrier: EnergyCarrier
    timestamps: list[datetime] = Field(min_length=1, max_length=100000)
    demand_mw: list[NonNegative] = Field(min_length=1, max_length=100000)

    @model_validator(mode='after')
    def aligned(self):
        if len(self.timestamps) != len(self.demand_mw):
            raise ValueError('Planning demand timestamps and demand_mw must align')
        if any(ts.tzinfo is None or ts.utcoffset() is None for ts in self.timestamps):
            raise ValueError('Planning demand timestamps must be timezone-aware')
        return self


class PlanningTransfer(Model):
    transfer_id: Identifier
    carrier: EnergyCarrier
    from_region: str
    to_region: str
    existing_capacity_mw: NonNegative
    maximum_new_capacity_mw: NonNegative = 0.0
    capex_per_mw: NonNegative | None = None
    fixed_opex_per_mw_year: NonNegative = 0.0
    variable_opex_per_mwh: NonNegative = 0.0
    lifetime_years: Positive | None = None
    efficiency: Fraction = 1.0

    @model_validator(mode='after')
    def distinct_regions(self):
        if self.from_region == self.to_region:
            raise ValueError('Planning transfer requires distinct regions')
        if float(self.efficiency) <= 0:
            raise ValueError('Planning transfer efficiency must be positive')
        if float(self.maximum_new_capacity_mw) > 0:
            if self.capex_per_mw is None:
                raise ValueError('Transfer expansion requires capex_per_mw')
            if self.lifetime_years is None:
                raise ValueError('Transfer expansion requires lifetime_years')
        return self


class PlanningPolicyConstraint(Model):
    constraint_id: Identifier
    metric: Literal[
        'MIN_RENEWABLE_SHARE',
        'MAX_EMISSIONS',
        'MIN_FIRM_CAPACITY',
        'MAX_UNSERVED_ENERGY',
        'CUSTOM',
    ]
    lower_bound: float | None = None
    upper_bound: float | None = None
    unit: str
    source: str

    @model_validator(mode='after')
    def bounds(self):
        if self.lower_bound is None and self.upper_bound is None:
            raise ValueError('Planning policy constraint requires a lower or upper bound')
        if (
            self.lower_bound is not None
            and self.upper_bound is not None
            and self.lower_bound > self.upper_bound
        ):
            raise ValueError('Planning policy lower_bound cannot exceed upper_bound')
        return self


class CapacityExpansionRequest(Model):
    study_id: Identifier
    scenario_id: Identifier
    currency: str = Field(min_length=1, max_length=32)
    discount_rate: Fraction
    planning_start_year: int = Field(ge=1800, le=2500)
    planning_end_year: int = Field(ge=1800, le=2500)
    existing_assets: list[PlanningExistingAsset] = Field(default_factory=list)
    candidate_assets: list[PlanningCandidateAsset] = Field(min_length=1, max_length=10000)
    demand: list[PlanningDemandSeries] = Field(min_length=1, max_length=1000)
    transfers: list[PlanningTransfer] = Field(default_factory=list, max_length=10000)
    policy_constraints: list[PlanningPolicyConstraint] = Field(default_factory=list, max_length=1000)
    input_source: str

    @model_validator(mode='after')
    def planning_integrity(self):
        if self.planning_start_year > self.planning_end_year:
            raise ValueError('planning_start_year cannot exceed planning_end_year')
        ids = [a.asset_id for a in self.existing_assets]
        ids += [a.candidate_id for a in self.candidate_assets]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate planning asset/candidate identifier')
        transfer_ids = [transfer.transfer_id for transfer in self.transfers]
        if len(transfer_ids) != len(set(transfer_ids)):
            raise ValueError('Duplicate planning transfer identifier')
        demand_time_axes = [tuple(d.timestamps) for d in self.demand]
        if demand_time_axes and any(axis != demand_time_axes[0] for axis in demand_time_axes[1:]):
            raise ValueError('Planning demand series must share one chronology')
        chronology_length = len(self.demand[0].timestamps)
        for asset in [*self.existing_assets, *self.candidate_assets]:
            profile = asset.availability_profile
            if profile is not None:
                if len(profile) != chronology_length:
                    asset_id = getattr(
                        asset,
                        'asset_id',
                        getattr(asset, 'candidate_id', '?'),
                    )
                    raise ValueError(
                        f'Planning availability profile for {asset_id} '
                        'must align with demand chronology'
                    )
                if asset.availability_fraction is not None:
                    raise ValueError(
                        'Planning asset cannot provide both availability_fraction '
                        'and availability_profile'
                    )
        return self


class CapacityBuildDecision(Model):
    candidate_id: Identifier
    build_year: int = Field(ge=1800, le=2500)
    new_capacity_mw: NonNegative
    new_energy_capacity_mwh: NonNegative | None = None


class RetirementDecision(Model):
    asset_id: Identifier
    retirement_year: int = Field(ge=1800, le=2500)


class CapacityExpansionResult(Model):
    study_id: Identifier
    solver: str
    solver_version: str | None = None
    status: Literal['OPTIMAL', 'INFEASIBLE', 'SOLVER_FAILED', 'OUT_OF_SCOPE'] = 'OPTIMAL'
    planning_year: int | None = Field(default=None, ge=1800, le=2500)
    modeled_hours: NonNegative | None = None
    objective_system_cost: NonNegative | None = None
    objective_cost_basis: str | None = None
    builds: list[CapacityBuildDecision] = Field(default_factory=list)
    retirements: list[RetirementDecision] = Field(default_factory=list)
    transfer_builds_mw: dict[str, NonNegative] = Field(default_factory=dict)
    transfer_energy_mwh: dict[str, NonNegative] = Field(default_factory=dict)
    annualized_transfer_cost_per_mw: dict[str, NonNegative] = Field(default_factory=dict)
    dispatch_energy_mwh: dict[str, NonNegative] = Field(default_factory=dict)
    annualized_candidate_cost_per_mw: dict[str, NonNegative] = Field(default_factory=dict)
    annualized_candidate_energy_cost_per_mwh: dict[str, NonNegative] = Field(default_factory=dict)
    storage_charge_energy_mwh: dict[str, NonNegative] = Field(default_factory=dict)
    storage_discharge_energy_mwh: dict[str, NonNegative] = Field(default_factory=dict)
    storage_final_soc_mwh: dict[str, NonNegative] = Field(default_factory=dict)
    reliability_metrics: dict[str, float] = Field(default_factory=dict)
    solver_metadata: dict[str, str | float | bool | None] = Field(default_factory=dict)
    source: str | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
