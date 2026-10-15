"""Vida-native gas-network contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


class GasJunction(Model):
    junction_id: Identifier
    nominal_pressure_bar: Positive
    temperature_k: Positive
    height_m: float = 0.0


class GasPipe(Model):
    pipe_id: Identifier
    from_junction: Identifier
    to_junction: Identifier
    length_km: Positive
    inner_diameter_mm: Positive
    roughness_mm: NonNegative = 0.1
    in_service: bool = True


class GasSource(Model):
    source_id: Identifier
    junction_id: Identifier
    mass_flow_kg_s: NonNegative
    in_service: bool = True


class GasSink(Model):
    sink_id: Identifier
    junction_id: Identifier
    mass_flow_kg_s: NonNegative
    in_service: bool = True


class GasCompressor(Model):
    compressor_id: Identifier
    from_junction: Identifier
    to_junction: Identifier
    pressure_ratio: Positive
    in_service: bool = True

    @model_validator(mode='after')
    def ratio(self):
        if self.pressure_ratio < 1:
            raise ValueError('Gas compressor pressure_ratio must be >= 1')
        return self


class GasExternalGrid(Model):
    external_grid_id: Identifier
    junction_id: Identifier
    pressure_bar: Positive
    temperature_k: Positive


class GasNetwork(Model):
    network_id: Identifier
    fluid: str = Field(min_length=1, max_length=128)
    junctions: list[GasJunction] = Field(min_length=1, max_length=100000)
    pipes: list[GasPipe] = Field(default_factory=list, max_length=200000)
    sources: list[GasSource] = Field(default_factory=list, max_length=100000)
    sinks: list[GasSink] = Field(default_factory=list, max_length=100000)
    compressors: list[GasCompressor] = Field(default_factory=list, max_length=100000)
    external_grids: list[GasExternalGrid] = Field(default_factory=list, max_length=1000)
    source: str

    @model_validator(mode='after')
    def references(self):
        ids = [j.junction_id for j in self.junctions]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate gas junction_id')
        junctions = set(ids)
        element_ids: list[str] = []
        for pipe in self.pipes:
            element_ids.append(pipe.pipe_id)
            if pipe.from_junction == pipe.to_junction:
                raise ValueError(f'Gas pipe {pipe.pipe_id} cannot connect a junction to itself')
            if pipe.from_junction not in junctions or pipe.to_junction not in junctions:
                raise ValueError(f'Gas pipe {pipe.pipe_id} references unknown junction')
        for comp in self.compressors:
            element_ids.append(comp.compressor_id)
            if comp.from_junction == comp.to_junction:
                raise ValueError(f'Gas compressor {comp.compressor_id} cannot connect a junction to itself')
            if comp.from_junction not in junctions or comp.to_junction not in junctions:
                raise ValueError(f'Gas compressor {comp.compressor_id} references unknown junction')
        for collection, id_field in (
            (self.sources, 'source_id'),
            (self.sinks, 'sink_id'),
            (self.external_grids, 'external_grid_id'),
        ):
            for item in collection:
                element_ids.append(getattr(item, id_field))
                if item.junction_id not in junctions:
                    raise ValueError(f'{getattr(item, id_field)} references unknown junction')
        if len(element_ids) != len(set(element_ids)):
            raise ValueError('Duplicate gas-network element identifier')
        if not self.external_grids:
            raise ValueError('Gas network requires at least one pressure/temperature boundary')
        return self


class GasNetworkStudyRequest(Model):
    study_id: Identifier
    network: GasNetwork
    mode: Literal['HYDRAULICS', 'BIDIRECTIONAL'] = 'HYDRAULICS'


class GasJunctionResult(Model):
    junction_id: Identifier
    pressure_bar: Positive | None = None
    temperature_k: Positive | None = None


class GasPipeResult(Model):
    pipe_id: Identifier
    mass_flow_kg_s: float | None = None
    velocity_m_s: float | None = None
    p_from_bar: Positive | None = None
    p_to_bar: Positive | None = None
    pressure_drop_bar: float | None = None


class GasCompressorResult(Model):
    compressor_id: Identifier
    mass_flow_kg_s: float | None = None
    p_from_bar: Positive | None = None
    p_to_bar: Positive | None = None
    delta_p_bar: float | None = None
    power_mw: float | None = None


class GasNetworkStudyResult(Model):
    study_id: Identifier
    solver: str
    solver_version: str | None = None
    status: Literal['CONVERGED', 'NON_CONVERGED', 'INVALID_TOPOLOGY', 'SOLVER_FAILED', 'MODE_NOT_VALIDATED']
    converged: bool
    junctions: list[GasJunctionResult]
    pipes: list[GasPipeResult]
    compressors: list[GasCompressorResult] = Field(default_factory=list)
    requested_sink_mass_flow_kg_s: NonNegative | None = None
    solved_sink_mass_flow_kg_s: NonNegative | None = None
    explicit_source_mass_flow_kg_s: NonNegative | None = None
    external_grid_supply_mass_flow_kg_s: NonNegative | None = None
    external_grid_withdrawal_mass_flow_kg_s: NonNegative | None = None
    mass_balance_residual_kg_s: float | None = None
    source: str | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
