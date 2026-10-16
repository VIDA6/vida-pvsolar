"""Solver-neutral Energy Intelligence domain models.

This module extends the existing app/platform architecture. It does not embed a
production-cost, adequacy, gas, thermal, or planning solver. Unknown engineering
values remain None and are never silently replaced with zeros/defaults.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Fraction, Identifier, Model


NonNegative = Annotated[float, Field(ge=0)]
Positive = Annotated[float, Field(gt=0)]
Year = Annotated[int, Field(ge=1800, le=2500, strict=True)]

SourceQuality = Literal[
    'MEASURED',
    'VERIFIED',
    'OFFICIAL',
    'PEER_REVIEWED',
    'USER_PROVIDED',
    'ESTIMATED',
    'ASSUMED',
    'UNVERIFIED',
]
ConfidenceLevel = Literal['HIGH', 'MEDIUM', 'LOW', 'UNKNOWN']
StudyMaturity = Literal[
    'SCREENING',
    'PRE_FEASIBILITY',
    'DETAILED_FEASIBILITY',
    'INVESTMENT_GRADE_SUPPORT',
]
AssetKind = Literal[
    'GENERATION',
    'STORAGE',
    'DEMAND',
    'CONVERTER',
    'NETWORK',
    'IMPORT',
    'EXPORT',
]
EnergyCarrier = Literal[
    'ELECTRICITY',
    'NATURAL_GAS',
    'STEAM',
    'HEAT',
    'COOLING',
    'HYDROGEN',
    'LIQUID_FUEL',
    'OTHER',
]


class EnergyProvenance(Model):
    """Source metadata for an energy-system input or normalized record."""

    source: Annotated[str, Field(min_length=1, max_length=512)]
    source_quality: SourceQuality
    source_date: date | None = None
    confidence: ConfidenceLevel = 'UNKNOWN'
    evidence_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    notes: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode='after')
    def confidence_boundary(self):
        if self.source_quality in {'ASSUMED', 'UNVERIFIED'} and self.confidence == 'HIGH':
            raise ValueError('ASSUMED/UNVERIFIED inputs cannot be labeled HIGH confidence')
        return self


class EnergyStudyContext(Model):
    """Stable study/scenario metadata shared by future energy engines."""

    study_id: Identifier
    scenario_id: Identifier
    maturity: StudyMaturity
    timezone: Annotated[str, Field(min_length=1, max_length=128)]
    assumptions: list[str] = Field(default_factory=list, max_length=200)
    provenance: EnergyProvenance


class EnergyAssetLocation(Model):
    """Country-neutral asset location. Coordinates are optional but paired."""

    country_code: Annotated[str, Field(min_length=2, max_length=3)] | None = None
    region: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    latitude_deg: float | None = Field(default=None, ge=-90, le=90)
    longitude_deg: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode='after')
    def paired_coordinates(self):
        if (self.latitude_deg is None) != (self.longitude_deg is None):
            raise ValueError('Latitude and longitude must be supplied together')
        return self


class EnergyAsset(Model):
    """Vida-native asset record independent of any external solver schema."""

    asset_id: Identifier
    plant_id: Identifier | None = None
    unit_id: Identifier | None = None
    asset_kind: AssetKind
    technology: Annotated[str, Field(min_length=1, max_length=128)]
    carrier: EnergyCarrier
    fuel: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    region: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    location: EnergyAssetLocation | None = None

    installed_capacity_mw: NonNegative
    available_capacity_mw: NonNegative | None = None
    dependable_capacity_mw: NonNegative | None = None
    firm_capacity_mw: NonNegative | None = None
    energy_capacity_mwh: NonNegative | None = None

    efficiency: Fraction | None = None
    heat_rate_mmbtu_per_mwh: Positive | None = None
    minimum_load_mw: NonNegative | None = None
    ramp_up_mw_per_min: NonNegative | None = None
    ramp_down_mw_per_min: NonNegative | None = None
    startup_time_minutes: NonNegative | None = None
    minimum_up_time_hours: NonNegative | None = None
    minimum_down_time_hours: NonNegative | None = None

    forced_outage_rate: Fraction | None = None
    planned_outage_fraction: Fraction | None = None
    availability_fraction: Fraction | None = None

    commissioning_year: Year | None = None
    retirement_year: Year | None = None
    fuel_dependency: str | None = None
    water_dependency: str | None = None

    provenance: EnergyProvenance
    assumptions: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode='after')
    def engineering_bounds(self):
        for field_name in (
            'available_capacity_mw',
            'dependable_capacity_mw',
            'firm_capacity_mw',
            'minimum_load_mw',
        ):
            value = getattr(self, field_name)
            if value is not None and value > self.installed_capacity_mw:
                raise ValueError(f'{field_name} cannot exceed installed_capacity_mw')

        if (
            self.commissioning_year is not None
            and self.retirement_year is not None
            and self.retirement_year < self.commissioning_year
        ):
            raise ValueError('retirement_year cannot precede commissioning_year')

        if self.asset_kind == 'STORAGE' and self.energy_capacity_mwh is None:
            raise ValueError('STORAGE assets require energy_capacity_mwh')

        return self


class EnergyAssetPortfolio(Model):
    portfolio_id: Identifier
    scenario_id: Identifier
    assets: list[EnergyAsset] = Field(min_length=1, max_length=10000)

    @model_validator(mode='after')
    def unique_assets(self):
        ids = [asset.asset_id for asset in self.assets]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate energy asset_id in portfolio')
        return self


class CapacitySummary(Model):
    asset_count: int = Field(ge=0, strict=True)
    installed_capacity_mw: NonNegative
    known_available_capacity_mw: NonNegative
    known_dependable_capacity_mw: NonNegative
    known_firm_capacity_mw: NonNegative
    available_capacity_complete: bool
    dependable_capacity_complete: bool
    firm_capacity_complete: bool
    available_capacity_gap_mw: NonNegative | None = None
    dependable_capacity_gap_mw: NonNegative | None = None
    firm_capacity_gap_mw: NonNegative | None = None
    installed_by_technology_mw: dict[str, NonNegative]
    warnings: list[str] = Field(default_factory=list)


def summarize_capacity(portfolio: EnergyAssetPortfolio) -> CapacitySummary:
    """Summarize capacity without treating unknown values as zero.

    Known-value sums are always reported. Gap metrics are only emitted when the
    corresponding capacity field is complete for every asset.
    """

    assets = portfolio.assets
    installed = sum(asset.installed_capacity_mw for asset in assets)
    available_known = sum(
        asset.available_capacity_mw
        for asset in assets
        if asset.available_capacity_mw is not None
    )
    dependable_known = sum(
        asset.dependable_capacity_mw
        for asset in assets
        if asset.dependable_capacity_mw is not None
    )
    firm_known = sum(
        asset.firm_capacity_mw
        for asset in assets
        if asset.firm_capacity_mw is not None
    )

    available_complete = all(asset.available_capacity_mw is not None for asset in assets)
    dependable_complete = all(asset.dependable_capacity_mw is not None for asset in assets)
    firm_complete = all(asset.firm_capacity_mw is not None for asset in assets)

    by_technology: dict[str, float] = {}
    for asset in assets:
        by_technology[asset.technology] = (
            by_technology.get(asset.technology, 0.0) + asset.installed_capacity_mw
        )

    warnings: list[str] = []
    if not available_complete:
        warnings.append('AVAILABLE_CAPACITY_INCOMPLETE')
    if not dependable_complete:
        warnings.append('DEPENDABLE_CAPACITY_INCOMPLETE')
    if not firm_complete:
        warnings.append('FIRM_CAPACITY_INCOMPLETE')

    return CapacitySummary(
        asset_count=len(assets),
        installed_capacity_mw=installed,
        known_available_capacity_mw=available_known,
        known_dependable_capacity_mw=dependable_known,
        known_firm_capacity_mw=firm_known,
        available_capacity_complete=available_complete,
        dependable_capacity_complete=dependable_complete,
        firm_capacity_complete=firm_complete,
        available_capacity_gap_mw=(installed - available_known) if available_complete else None,
        dependable_capacity_gap_mw=(installed - dependable_known) if dependable_complete else None,
        firm_capacity_gap_mw=(installed - firm_known) if firm_complete else None,
        installed_by_technology_mw=dict(sorted(by_technology.items())),
        warnings=warnings,
    )
