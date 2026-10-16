"""Industrial multi-carrier balance, imbalance, and root-cause contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import (
    ConfidenceLevel,
    EnergyCarrier,
    EnergyProvenance,
    NonNegative,
)
from .models import Identifier, Model


IndustrialFlowKind = Literal[
    'PURCHASED',
    'ONSITE_GENERATED',
    'IMPORT',
    'PROCESS_CONSUMPTION',
    'UTILITY_CONSUMPTION',
    'EXPORT',
    'STORAGE_CHARGE',
    'STORAGE_DISCHARGE',
    'LOSS',
]


class IndustrialCarrierFlow(Model):
    flow_id: Identifier
    carrier: EnergyCarrier
    kind: IndustrialFlowKind
    energy_mwh: NonNegative
    capacity_mw: NonNegative | None = None
    provenance: EnergyProvenance
    assumptions: list[str] = Field(default_factory=list, max_length=50)


class IndustrialBalanceRequest(Model):
    study_id: Identifier
    scenario_id: Identifier
    period_start: datetime
    period_end: datetime
    flows: list[IndustrialCarrierFlow] = Field(min_length=1, max_length=100000)

    @model_validator(mode='after')
    def period(self):
        if self.period_start.tzinfo is None or self.period_end.tzinfo is None:
            raise ValueError('Industrial balance period timestamps must be timezone-aware')
        if self.period_start >= self.period_end:
            raise ValueError('Industrial balance requires period_start < period_end')
        ids = [flow.flow_id for flow in self.flows]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate industrial flow_id')
        return self


class CarrierBalance(Model):
    carrier: EnergyCarrier
    supply_energy_mwh: NonNegative
    demand_energy_mwh: NonNegative
    net_energy_mwh: float
    energy_deficit_mwh: NonNegative
    energy_surplus_mwh: NonNegative
    known_supply_capacity_mw: NonNegative
    known_demand_capacity_mw: NonNegative
    capacity_complete: bool
    capacity_margin_mw: float | None = None
    capacity_deficit_mw: NonNegative | None = None
    confidence: ConfidenceLevel
    source_flow_ids: list[Identifier]


class IndustrialBalanceResult(Model):
    study_id: Identifier
    scenario_id: Identifier
    period_start: datetime
    period_end: datetime
    carriers: list[CarrierBalance]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


DeficitType = Literal[
    'ELECTRICITY_CAPACITY_DEFICIT',
    'ELECTRICITY_ENERGY_DEFICIT',
    'ELECTRICITY_PEAK_DEFICIT',
    'ELECTRICITY_RAMP_DEFICIT',
    'RESERVE_DEFICIT',
    'TRANSMISSION_DELIVERABILITY_DEFICIT',
    'GAS_SUPPLY_DEFICIT',
    'GAS_DELIVERABILITY_DEFICIT',
    'THERMAL_DEFICIT',
    'STEAM_CAPACITY_DEFICIT',
    'FUEL_SECURITY_DEFICIT',
    'STORAGE_DURATION_DEFICIT',
]


class ImbalanceFinding(Model):
    finding_id: Identifier
    deficit_type: DeficitType
    carrier: EnergyCarrier
    period_start: datetime
    period_end: datetime
    magnitude_mw: NonNegative | None = None
    energy_mwh: NonNegative | None = None
    duration_hours: NonNegative | None = None
    frequency_events: int | None = Field(default=None, ge=0, strict=True)
    confidence: ConfidenceLevel
    source_data: list[Identifier]
    explanation: str


RootCauseType = Literal[
    'DEMAND_GROWTH',
    'EXTREME_TEMPERATURE',
    'CAPACITY_SHORTAGE',
    'FORCED_OUTAGE',
    'PLANNED_OUTAGE',
    'THERMAL_DERATING',
    'FUEL_SHORTAGE',
    'GAS_LIMITATION',
    'HYDRO_DROUGHT',
    'RENEWABLE_VARIABILITY',
    'TRANSMISSION_CONGESTION',
    'DISTRIBUTION_CONSTRAINT',
    'RESERVE_SHORTAGE',
    'RAMPING_SHORTAGE',
    'STORAGE_SHORTAGE',
    'IMPORT_LIMITATION',
    'PROJECT_DELAY',
    'INDUSTRIAL_PROCESS_CONSTRAINT',
    'DATA_UNCERTAINTY',
    'UNATTRIBUTED',
]


class RootCauseEvidence(Model):
    evidence_id: Identifier
    cause: RootCauseType
    affected_finding_id: Identifier
    contribution_mw: NonNegative | None = None
    contribution_mwh: NonNegative | None = None
    confidence: ConfidenceLevel
    source: str = Field(min_length=1, max_length=512)
    notes: list[str] = Field(default_factory=list, max_length=50)


class RootCauseAssessment(Model):
    finding_id: Identifier
    attributions: list[RootCauseEvidence]
    attributed_energy_mwh: NonNegative | None = None
    unattributed_energy_mwh: NonNegative | None = None
    attribution_complete: bool = False
    warnings: list[str] = Field(default_factory=list)
