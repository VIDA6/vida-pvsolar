"""Typed contracts for Vida-owned resource adequacy analysis."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import EnergyAssetPortfolio, NonNegative, Positive
from .models import Fraction, Identifier, Model


class AdequacySupplySeries(Model):
    asset_id: Identifier
    available_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    source: str


class DeterministicAdequacyRequest(Model):
    study_id: Identifier
    scenario_id: Identifier
    timestamps: list[datetime] = Field(min_length=1, max_length=100000)
    load_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    supply: list[AdequacySupplySeries] = Field(min_length=1, max_length=10000)
    timestep_hours: Positive
    timezone: str
    time_basis: Literal['PARTIAL', 'CALENDAR_YEAR'] = 'PARTIAL'
    shortfall_tolerance_mw: NonNegative = 1e-9
    portfolio: EnergyAssetPortfolio | None = None
    input_source: str

    @model_validator(mode='after')
    def aligned_chronology(self):
        n = len(self.timestamps)
        if len(self.load_mw) != n:
            raise ValueError('load_mw length must match timestamps')
        if any(len(series.available_mw) != n for series in self.supply):
            raise ValueError('Every supply series must match timestamps')
        if any(ts.tzinfo is None or ts.utcoffset() is None for ts in self.timestamps):
            raise ValueError('Adequacy timestamps must be timezone-aware')
        if len(set(self.timestamps)) != n:
            raise ValueError('Adequacy timestamps must be unique')
        ids = [series.asset_id for series in self.supply]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate adequacy supply asset_id')
        if self.portfolio is not None:
            portfolio_ids = {asset.asset_id for asset in self.portfolio.assets}
            unknown = sorted(set(ids) - portfolio_ids)
            if unknown:
                raise ValueError(f'Supply asset_id not found in portfolio: {unknown[0]}')
            if self.portfolio.scenario_id != self.scenario_id:
                raise ValueError('Portfolio scenario_id must match adequacy scenario_id')
        if n > 1:
            expected_seconds = self.timestep_hours * 3600.0
            for before, after in zip(self.timestamps, self.timestamps[1:]):
                actual_seconds = (after - before).total_seconds()
                if abs(actual_seconds - expected_seconds) > 1e-6:
                    raise ValueError('Adequacy timestamps must have exact regular spacing')
        return self


class AdequacyPoint(Model):
    timestamp: datetime
    load_mw: NonNegative
    supply_mw: NonNegative
    deficit_mw: NonNegative


class DeterministicAdequacyResult(Model):
    method: Literal['deterministic_chronological_adequacy_v1'] = (
        'deterministic_chronological_adequacy_v1'
    )
    study_id: Identifier
    scenario_id: Identifier
    timestep_hours: Positive
    periods: int = Field(gt=0, strict=True)
    peak_load_mw: NonNegative
    coincident_supply_at_peak_mw: NonNegative
    peak_capacity_margin_mw: float
    peak_deficit_mw: NonNegative
    energy_deficit_mwh: NonNegative
    eue_mwh: NonNegative
    lole_event_periods: NonNegative
    lolp_fraction: Fraction
    lold_days: int = Field(ge=0, strict=True)
    adequacy_event_count: int = Field(ge=0, strict=True)
    deficit_duration_hours: NonNegative
    firm_capacity_gap_mw: NonNegative | None = None
    points: list[AdequacyPoint]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AdequacyStorageSpec(Model):
    """System-scale storage operating contract for adequacy chronology."""

    asset_id: Identifier
    charge_capacity_mw: NonNegative
    discharge_capacity_mw: NonNegative
    energy_capacity_mwh: Positive
    charge_efficiency: Fraction
    discharge_efficiency: Fraction
    soc_min: Fraction
    soc_max: Fraction
    initial_soc: Fraction
    capacity_retention_fraction: Fraction = 1.0
    availability: list[bool] = Field(min_length=1, max_length=100000)
    source: str

    @model_validator(mode='after')
    def storage_bounds(self):
        if self.soc_min >= self.soc_max:
            raise ValueError('Storage SOC requires soc_min < soc_max')
        if not self.soc_min <= self.initial_soc <= self.soc_max:
            raise ValueError('Storage initial_soc must lie within operating SOC bounds')
        if self.charge_efficiency <= 0 or self.discharge_efficiency <= 0:
            raise ValueError('Storage charge/discharge efficiencies must be positive')
        if self.capacity_retention_fraction <= 0:
            raise ValueError('Storage capacity_retention_fraction must be positive')
        return self

    @property
    def effective_energy_capacity_mwh(self) -> float:
        return self.energy_capacity_mwh * self.capacity_retention_fraction


class StorageAdequacyRequest(Model):
    base: DeterministicAdequacyRequest
    storage: AdequacyStorageSpec

    @model_validator(mode='after')
    def aligned_storage(self):
        if len(self.storage.availability) != len(self.base.timestamps):
            raise ValueError('Storage availability length must match adequacy timestamps')
        if self.storage.asset_id in {series.asset_id for series in self.base.supply}:
            raise ValueError('Storage asset_id must not duplicate a base supply series')
        if self.base.portfolio is not None:
            by_id = {asset.asset_id: asset for asset in self.base.portfolio.assets}
            asset = by_id.get(self.storage.asset_id)
            if asset is None:
                raise ValueError('Storage asset_id not found in adequacy portfolio')
            if asset.asset_kind != 'STORAGE':
                raise ValueError('Storage asset_id must reference a STORAGE portfolio asset')
            if asset.energy_capacity_mwh is not None and abs(
                asset.energy_capacity_mwh - self.storage.energy_capacity_mwh
            ) > 1e-9:
                raise ValueError('Storage energy capacity conflicts with portfolio asset')
        return self


class StorageAdequacyPoint(Model):
    timestamp: datetime
    available: bool
    base_surplus_mw: NonNegative
    base_deficit_mw: NonNegative
    charge_input_mwh: NonNegative
    discharge_output_mwh: NonNegative
    stored_energy_mwh: NonNegative
    soc: Fraction


class StorageAdequacyResult(Model):
    method: Literal['deterministic_storage_adequacy_v1'] = (
        'deterministic_storage_adequacy_v1'
    )
    study_id: Identifier
    scenario_id: Identifier
    storage_asset_id: Identifier
    before_storage: DeterministicAdequacyResult
    after_storage: DeterministicAdequacyResult
    storage_points: list[StorageAdequacyPoint]
    initial_stored_energy_mwh: NonNegative
    final_stored_energy_mwh: NonNegative
    charged_energy_input_mwh: NonNegative
    discharged_energy_output_mwh: NonNegative
    conversion_loss_mwh: NonNegative
    avoided_unserved_energy_mwh: NonNegative
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ProbabilisticAdequacyRequest(Model):
    """Exact independent capacity-state adequacy using per-period FOR."""

    base: DeterministicAdequacyRequest
    max_stochastic_assets: int = Field(default=1000, ge=1, le=10000, strict=True)
    max_capacity_states: int = Field(default=250000, ge=2, le=2000000, strict=True)

    @model_validator(mode='after')
    def probabilistic_boundary(self):
        if self.base.portfolio is None:
            raise ValueError('Probabilistic adequacy requires an EnergyAssetPortfolio')
        by_id = {asset.asset_id: asset for asset in self.base.portfolio.assets}
        stochastic = 0
        for series in self.base.supply:
            asset = by_id[series.asset_id]
            if asset.asset_kind == 'STORAGE':
                raise ValueError(
                    'Storage stochastic adequacy requires explicit storage chronology'
                )
            if asset.forced_outage_rate is not None and asset.forced_outage_rate > 0:
                stochastic += 1
        if stochastic > self.max_stochastic_assets:
            raise ValueError(
                'Exact capacity-state adequacy exceeds max_stochastic_assets; '
                'use a validated sampling/external-solver path for larger fleets'
            )
        return self


class ProbabilisticAdequacyPoint(Model):
    timestamp: datetime
    load_mw: NonNegative
    expected_available_supply_mw: NonNegative
    expected_unserved_mw: NonNegative
    lolp_fraction: Fraction
    capacity_state_count: int = Field(ge=1, strict=True)


class ProbabilisticAdequacyResult(Model):
    method: Literal['independent_capacity_state_adequacy_v1'] = (
        'independent_capacity_state_adequacy_v1'
    )
    study_id: Identifier
    scenario_id: Identifier
    periods: int = Field(gt=0, strict=True)
    timestep_hours: Positive
    stochastic_asset_count: int = Field(ge=0, strict=True)
    expected_lole_event_periods: NonNegative
    expected_unserved_energy_mwh: NonNegative
    expected_eue_mwh: NonNegative
    mean_lolp_fraction: Fraction
    maximum_period_lolp_fraction: Fraction
    maximum_expected_unserved_mw: NonNegative
    points: list[ProbabilisticAdequacyPoint]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
