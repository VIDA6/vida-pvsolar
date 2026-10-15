"""Vida-native electrical-network contracts.

These models are solver-neutral. They represent steady-state network inputs and
results without importing pandapower or any other external solver.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Fraction, Identifier, Model


class GridBus(Model):
    bus_id: Identifier
    nominal_voltage_kv: Positive
    min_vm_pu: Positive = 0.9
    max_vm_pu: Positive = 1.1
    zone: str | None = None

    @model_validator(mode='after')
    def voltage_bounds(self):
        if self.min_vm_pu >= self.max_vm_pu:
            raise ValueError('Grid bus requires min_vm_pu < max_vm_pu')
        return self


class GridLine(Model):
    line_id: Identifier
    from_bus: Identifier
    to_bus: Identifier
    length_km: Positive
    r_ohm_per_km: NonNegative
    x_ohm_per_km: float
    c_nf_per_km: NonNegative = 0.0
    max_current_ka: Positive
    max_loading_percent: Positive = 100.0
    in_service: bool = True


class GridTransformer2W(Model):
    transformer_id: Identifier
    hv_bus: Identifier
    lv_bus: Identifier
    rated_power_mva: Positive
    hv_voltage_kv: Positive
    lv_voltage_kv: Positive
    short_circuit_voltage_percent: Positive
    copper_loss_voltage_percent: NonNegative
    iron_loss_kw: NonNegative = 0.0
    no_load_current_percent: NonNegative = 0.0
    phase_shift_degree: float = 0.0
    max_loading_percent: Positive = 100.0
    in_service: bool = True


class GridLoad(Model):
    load_id: Identifier
    bus_id: Identifier
    p_mw: NonNegative
    q_mvar: float = 0.0
    controllable: bool = False


class GridGenerator(Model):
    generator_id: Identifier
    bus_id: Identifier
    kind: Literal['GENERATOR', 'STATIC_GENERATOR'] = 'STATIC_GENERATOR'
    p_mw: float
    q_mvar: float = 0.0
    voltage_setpoint_pu: Positive | None = None
    min_p_mw: float | None = None
    max_p_mw: float | None = None
    min_q_mvar: float | None = None
    max_q_mvar: float | None = None
    controllable: bool = False

    @model_validator(mode='after')
    def limits(self):
        if self.min_p_mw is not None and self.max_p_mw is not None:
            if self.min_p_mw > self.max_p_mw:
                raise ValueError('Generator min_p_mw cannot exceed max_p_mw')
        if self.min_q_mvar is not None and self.max_q_mvar is not None:
            if self.min_q_mvar > self.max_q_mvar:
                raise ValueError('Generator min_q_mvar cannot exceed max_q_mvar')
        return self


class GridStorage(Model):
    storage_id: Identifier
    bus_id: Identifier
    p_mw: float
    power_sign_convention: Literal['POSITIVE_CHARGING'] = 'POSITIVE_CHARGING'
    energy_capacity_mwh: Positive
    soc_fraction: Fraction | None = None
    q_mvar: float = 0.0
    min_p_mw: float | None = None
    max_p_mw: float | None = None
    min_q_mvar: float | None = None
    max_q_mvar: float | None = None
    controllable: bool = False


class GridExternalGrid(Model):
    external_grid_id: Identifier
    bus_id: Identifier
    voltage_pu: Positive = 1.0
    angle_deg: float = 0.0


class GridNetwork(Model):
    network_id: Identifier
    frequency_hz: Positive = 50.0
    buses: list[GridBus] = Field(min_length=1, max_length=100000)
    lines: list[GridLine] = Field(default_factory=list, max_length=200000)
    transformers: list[GridTransformer2W] = Field(default_factory=list, max_length=100000)
    loads: list[GridLoad] = Field(default_factory=list, max_length=100000)
    generators: list[GridGenerator] = Field(default_factory=list, max_length=100000)
    storage: list[GridStorage] = Field(default_factory=list, max_length=100000)
    external_grids: list[GridExternalGrid] = Field(default_factory=list, max_length=1000)
    source: str

    @model_validator(mode='after')
    def topology_integrity(self):
        buses = [bus.bus_id for bus in self.buses]
        if len(buses) != len(set(buses)):
            raise ValueError('Duplicate grid bus_id')
        bus_ids = set(buses)
        element_ids: list[str] = []
        for line in self.lines:
            element_ids.append(line.line_id)
            if line.from_bus == line.to_bus:
                raise ValueError(f'Grid line {line.line_id} cannot connect a bus to itself')
            if line.from_bus not in bus_ids or line.to_bus not in bus_ids:
                raise ValueError(f'Grid line {line.line_id} references unknown bus')
        for trafo in self.transformers:
            element_ids.append(trafo.transformer_id)
            if trafo.hv_bus == trafo.lv_bus:
                raise ValueError(f'Transformer {trafo.transformer_id} cannot use one bus on both sides')
            if trafo.hv_bus not in bus_ids or trafo.lv_bus not in bus_ids:
                raise ValueError(f'Transformer {trafo.transformer_id} references unknown bus')
        for collection, id_field in (
            (self.loads, 'load_id'),
            (self.generators, 'generator_id'),
            (self.storage, 'storage_id'),
            (self.external_grids, 'external_grid_id'),
        ):
            for element in collection:
                element_ids.append(getattr(element, id_field))
                if element.bus_id not in bus_ids:
                    raise ValueError(f'{getattr(element, id_field)} references unknown bus')
        if len(element_ids) != len(set(element_ids)):
            raise ValueError('Duplicate grid element identifier')
        if not self.external_grids:
            raise ValueError('Grid network requires at least one external/slack grid reference')
        return self


class PowerFlowRequest(Model):
    study_id: Identifier
    network: GridNetwork
    method: Literal['AC_NR', 'AC_BFSW', 'DC'] = 'AC_NR'
    calculate_voltage_angles: bool = True
    check_connectivity: bool = True


class BusPowerFlowResult(Model):
    bus_id: Identifier
    voltage_pu: Positive
    angle_deg: float | None = None
    p_mw: float | None = None
    q_mvar: float | None = None
    within_voltage_limits: bool | None = None


class BranchPowerFlowResult(Model):
    element_id: Identifier
    element_type: Literal['LINE', 'TRANSFORMER']
    loading_percent: NonNegative | None = None
    p_from_mw: float | None = None
    p_to_mw: float | None = None
    q_from_mvar: float | None = None
    q_to_mvar: float | None = None
    active_loss_mw: float | None = None
    reactive_loss_mvar: float | None = None
    within_loading_limit: bool | None = None


class PowerFlowResult(Model):
    study_id: Identifier
    solver: str
    solver_version: str | None = None
    status: Literal['CONVERGED', 'NON_CONVERGED', 'INVALID_TOPOLOGY', 'SOLVER_FAILED']
    converged: bool
    iterations: int | None = None
    buses: list[BusPowerFlowResult]
    branches: list[BranchPowerFlowResult]
    total_active_loss_mw: float | None = None
    total_reactive_loss_mvar: float | None = None
    active_power_balance_residual_mw: float | None = None
    reactive_power_balance_residual_mvar: float | None = None
    source: str | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
