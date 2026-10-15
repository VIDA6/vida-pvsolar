"""Vida-native thermal / steam network contracts."""
from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


ThermalComponentKind = Literal[
    'SOURCE',
    'SINK',
    'BOILER',
    'HEAT_EXCHANGER',
    'TURBINE',
    'COMPRESSOR',
    'PUMP',
    'PIPE',
    'HEAT_PUMP',
    'CHILLER',
    'STEAM_HEADER',
]


class ThermalComponent(Model):
    component_id: Identifier
    kind: ThermalComponentKind
    parameters: dict[str, float | str | bool | None] = Field(default_factory=dict)


class ThermalConnection(Model):
    connection_id: Identifier
    from_component: Identifier
    from_port: str = Field(min_length=1, max_length=32)
    to_component: Identifier
    to_port: str = Field(min_length=1, max_length=32)
    fluid: str = Field(min_length=1, max_length=128)
    mass_flow_kg_s: NonNegative | None = None
    temperature_k: Positive | None = None
    pressure_bar: Positive | None = None
    enthalpy_kj_per_kg: float | None = None


class ThermalNetwork(Model):
    network_id: Identifier
    components: list[ThermalComponent] = Field(min_length=2, max_length=10000)
    connections: list[ThermalConnection] = Field(min_length=1, max_length=20000)
    source: str

    @model_validator(mode='after')
    def references(self):
        ids = [c.component_id for c in self.components]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate thermal component_id')
        idset = set(ids)
        conn_ids = [c.connection_id for c in self.connections]
        if len(conn_ids) != len(set(conn_ids)):
            raise ValueError('Duplicate thermal connection_id')
        for conn in self.connections:
            if conn.from_component not in idset or conn.to_component not in idset:
                raise ValueError(f'Thermal connection {conn.connection_id} references unknown component')
            if conn.from_component == conn.to_component:
                raise ValueError(f'Thermal connection {conn.connection_id} cannot self-connect')
        return self


class ThermalNetworkStudyRequest(Model):
    study_id: Identifier
    network: ThermalNetwork
    mode: Literal['DESIGN', 'OFFDESIGN'] = 'DESIGN'


class ThermalConnectionResult(Model):
    connection_id: Identifier
    mass_flow_kg_s: float | None = None
    temperature_k: float | None = None
    pressure_bar: float | None = None
    enthalpy_kj_per_kg: float | None = None
    entropy_kj_per_kg_k: float | None = None


class ThermalNetworkStudyResult(Model):
    study_id: Identifier
    solver: str
    solver_version: str | None = None
    status: Literal[
        'CONVERGED',
        'NON_CONVERGED',
        'SOLVER_FAILED',
        'MODE_NOT_VALIDATED',
        'UNSUPPORTED_COMPONENT',
    ]
    converged: bool
    connections: list[ThermalConnectionResult]
    component_results: dict[str, dict[str, float | str | bool | None]]
    max_component_mass_balance_residual_kg_s: NonNegative | None = None
    max_component_energy_balance_residual_w: NonNegative | None = None
    source: str | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


PropertyKey = Literal[
    'TEMPERATURE_K',
    'PRESSURE_PA',
    'ENTHALPY_J_PER_KG',
    'ENTROPY_J_PER_KG_K',
    'DENSITY_KG_PER_M3',
    'SPECIFIC_HEAT_J_PER_KG_K',
    'QUALITY',
]


class FluidPropertyInput(Model):
    key: PropertyKey
    value: float

    @model_validator(mode='after')
    def validate_value(self):
        if self.key == 'TEMPERATURE_K' and self.value <= 0:
            raise ValueError('TEMPERATURE_K must be > 0 K')
        if self.key == 'PRESSURE_PA' and self.value <= 0:
            raise ValueError('PRESSURE_PA must be > 0 Pa')
        if self.key == 'QUALITY' and not 0 <= self.value <= 1:
            raise ValueError('QUALITY must be between 0 and 1')
        return self


class FluidPropertyRequest(Model):
    fluid: str = Field(min_length=1, max_length=128)
    input_a: FluidPropertyInput
    input_b: FluidPropertyInput
    outputs: list[PropertyKey] = Field(min_length=1, max_length=7)

    @model_validator(mode='after')
    def independent_inputs(self):
        if self.input_a.key == self.input_b.key:
            raise ValueError('Thermophysical property inputs must use two distinct properties')
        if len(self.outputs) != len(set(self.outputs)):
            raise ValueError('Duplicate thermophysical output property')
        return self


class FluidPropertyResult(Model):
    fluid: str
    input_a: FluidPropertyInput
    input_b: FluidPropertyInput
    values: dict[str, float]
    output_units: dict[str, str]
    phase: str | None = None
    reference_state_note: str
    solver: Literal['CoolProp']
    solver_version: str | None = None
    warnings: list[str] = Field(default_factory=list)


class PsychrometricStateRequest(Model):
    """Vida-owned humid-air state contract using SI units."""

    dry_bulb_temperature_k: Positive
    relative_humidity_fraction: float = Field(gt=0.0, le=1.0)
    pressure_pa: Positive
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode='after')
    def finite_state(self):
        values = (
            float(self.dry_bulb_temperature_k),
            float(self.relative_humidity_fraction),
            float(self.pressure_pa),
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError('Psychrometric inputs must be finite')
        return self


class PsychrometricStateResult(Model):
    dry_bulb_temperature_k: Positive
    wet_bulb_temperature_k: Positive
    dew_point_temperature_k: Positive
    relative_humidity_fraction: float = Field(ge=0.0, le=1.0)
    humidity_ratio_kg_water_per_kg_dry_air: NonNegative
    enthalpy_j_per_kg_dry_air: float
    specific_volume_m3_per_kg_dry_air: Positive
    pressure_pa: Positive
    source: str
    solver: Literal['CoolProp']
    solver_version: str | None = None
    validation_reference: str
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class VaporCompressionCycleRequest(Model):
    study_id: Identifier
    working_fluid: str = Field(min_length=1, max_length=128)
    mass_flow_kg_s: Positive
    evaporating_pressure_bar: Positive
    condensing_pressure_bar: Positive
    compressor_isentropic_efficiency: float = Field(gt=0, le=1)
    condenser_pressure_ratio: float = Field(default=0.98, gt=0, le=1)
    evaporator_pressure_ratio: float = Field(default=0.98, gt=0, le=1)
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def pressure_levels(self):
        if self.condensing_pressure_bar <= self.evaporating_pressure_bar:
            raise ValueError(
                "Vapor-compression cycle requires condensing pressure "
                "> evaporating pressure"
            )
        return self


class VaporCompressionStateResult(Model):
    state_id: Identifier
    pressure_bar: Positive
    temperature_k: Positive
    enthalpy_kj_per_kg: float
    entropy_kj_per_kg_k: float | None = None
    quality: float | None = None


class VaporCompressionCycleResult(Model):
    study_id: Identifier
    solver: Literal["TESPy"]
    solver_version: str | None = None
    working_fluid: str
    mass_flow_kg_s: Positive
    compressor_power_w: Positive
    condenser_heat_rejection_w: Positive
    evaporator_heat_absorption_w: Positive
    heating_cop: Positive
    cooling_cop: Positive
    energy_balance_residual_w: float
    states: list[VaporCompressionStateResult]
    source: str
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

