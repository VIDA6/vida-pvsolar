"""Typed Energy Intelligence scenario overlays over the existing Scenario record."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from .models import Identifier, Model


DemandScenario = Literal['LOW', 'BASE', 'HIGH']
WeatherScenario = Literal['NORMAL', 'HOT', 'EXTREME_HOT', 'COLD']
HydroScenario = Literal['WET', 'NORMAL', 'DRY', 'SEVERE_DROUGHT']
GasScenario = Literal['NORMAL', 'MODERATE_CONSTRAINT', 'SEVERE_CONSTRAINT']
AvailabilityScenario = Literal['NORMAL', 'HIGH_OUTAGE']
RenewableScenario = Literal['BASE', 'ACCELERATED', 'AGGRESSIVE']
StorageScenario = Literal['NONE', 'MODERATE', 'HIGH']
GridScenario = Literal['CURRENT', 'PLANNED', 'EXPANDED']


class EnergyScenarioDefinition(Model):
    scenario_id: Identifier
    base_revision_id: Identifier
    demand: DemandScenario = 'BASE'
    weather: WeatherScenario = 'NORMAL'
    hydro: HydroScenario = 'NORMAL'
    gas: GasScenario = 'NORMAL'
    availability: AvailabilityScenario = 'NORMAL'
    renewable: RenewableScenario = 'BASE'
    storage: StorageScenario = 'NONE'
    grid: GridScenario = 'CURRENT'
    custom_parameters: dict[str, float | str | bool] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list, max_length=200)
    source: str


class EnergyScenarioOverlay(Model):
    demand: DemandScenario | None = None
    weather: WeatherScenario | None = None
    hydro: HydroScenario | None = None
    gas: GasScenario | None = None
    availability: AvailabilityScenario | None = None
    renewable: RenewableScenario | None = None
    storage: StorageScenario | None = None
    grid: GridScenario | None = None
    custom_parameters: dict[str, float | str | bool] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list, max_length=200)
    source: str
