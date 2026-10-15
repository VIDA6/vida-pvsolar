"""Solver-neutral production-cost and dispatch contracts for Vida Energy Intelligence."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol

from pydantic import Field, model_validator

from .energy_intelligence import EnergyAssetPortfolio, NonNegative, Positive
from .grid import GridNetwork
from .models import Identifier, Model


DispatchMode = Literal['DISPATCHABLE', 'MUST_TAKE']


class DispatchGeneratorSeries(Model):
    asset_id: Identifier
    available_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    marginal_cost_per_mwh: NonNegative
    dispatch_mode: DispatchMode = 'DISPATCHABLE'
    source: str


class ScreeningDispatchRequest(Model):
    study_id: Identifier
    scenario_id: Identifier
    timestamps: list[datetime] = Field(min_length=1, max_length=100000)
    load_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    generators: list[DispatchGeneratorSeries] = Field(min_length=1, max_length=10000)
    timestep_hours: Positive
    timezone: str
    currency: str = Field(min_length=1, max_length=32)
    unserved_energy_penalty_per_mwh: NonNegative
    portfolio: EnergyAssetPortfolio | None = None
    input_source: str

    @model_validator(mode='after')
    def chronology_and_identity(self):
        n = len(self.timestamps)
        if len(self.load_mw) != n:
            raise ValueError('load_mw length must match timestamps')
        if any(len(g.available_mw) != n for g in self.generators):
            raise ValueError('Every generator availability series must match timestamps')
        if any(ts.tzinfo is None or ts.utcoffset() is None for ts in self.timestamps):
            raise ValueError('Dispatch timestamps must be timezone-aware')
        if len(set(self.timestamps)) != n:
            raise ValueError('Dispatch timestamps must be unique')
        if n > 1:
            expected_seconds = float(self.timestep_hours) * 3600.0
            for before, after in zip(self.timestamps, self.timestamps[1:]):
                if abs((after - before).total_seconds() - expected_seconds) > 1e-6:
                    raise ValueError('Dispatch timestamps must have exact regular spacing')
        ids = [g.asset_id for g in self.generators]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate dispatch generator asset_id')
        if self.portfolio is not None:
            by_id = {asset.asset_id: asset for asset in self.portfolio.assets}
            for generator in self.generators:
                asset = by_id.get(generator.asset_id)
                if asset is None:
                    raise ValueError(
                        f'Dispatch asset_id not found in portfolio: {generator.asset_id}'
                    )
                if asset.asset_kind not in {'GENERATION', 'IMPORT', 'CONVERTER'}:
                    raise ValueError(
                        f'Dispatch generator {generator.asset_id} has unsupported asset_kind'
                    )
            if self.portfolio.scenario_id != self.scenario_id:
                raise ValueError('Portfolio scenario_id must match dispatch scenario_id')
        return self


class DispatchPoint(Model):
    timestamp: datetime
    load_mw: NonNegative
    dispatch_mw_by_asset: dict[str, NonNegative]
    must_take_curtailment_mw: NonNegative
    unserved_mw: NonNegative
    production_cost: NonNegative
    fuel_burn_mmbtu_by_asset: dict[str, NonNegative]
    fuel_burn_complete: bool


class ScreeningDispatchResult(Model):
    method: Literal['chronological_merit_order_screening_v1'] = (
        'chronological_merit_order_screening_v1'
    )
    study_id: Identifier
    scenario_id: Identifier
    currency: str
    timestep_hours: Positive
    periods: int = Field(gt=0, strict=True)
    generation_mwh_by_asset: dict[str, NonNegative]
    total_generation_mwh: NonNegative
    load_energy_mwh: NonNegative
    unserved_energy_mwh: NonNegative
    must_take_curtailment_mwh: NonNegative
    variable_production_cost: NonNegative
    unserved_energy_cost: NonNegative
    total_screening_cost: NonNegative
    fuel_burn_mmbtu_by_asset: dict[str, NonNegative]
    fuel_burn_complete: bool
    points: list[DispatchPoint]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ProductionCostSolver(Protocol):
    """Boundary implemented by native screening and future external solvers."""

    def run(self, request: ScreeningDispatchRequest) -> ScreeningDispatchResult: ...


class ReserveRequirementSeries(Model):
    reserve_type: Literal[
        'SPINNING_UP',
        'LOAD_FOLLOWING_UP',
        'LOAD_FOLLOWING_DOWN',
        'REGULATION_UP',
        'REGULATION_DOWN',
    ]
    required_mw: list[NonNegative] = Field(min_length=1, max_length=100000)


class PiecewiseGenerationCostPoint(Model):
    power_mw: NonNegative
    cumulative_variable_cost_per_hour: NonNegative


class PiecewiseGenerationCostCurve(Model):
    points: list[PiecewiseGenerationCostPoint] = Field(
        min_length=2,
        max_length=100,
    )
    source: str

    @model_validator(mode='after')
    def convex_breakpoints(self):
        powers = [float(point.power_mw) for point in self.points]
        costs = [
            float(point.cumulative_variable_cost_per_hour)
            for point in self.points
        ]
        if abs(powers[0]) > 1e-12 or abs(costs[0]) > 1e-12:
            raise ValueError(
                'Piecewise generation cost curve must start at (0 MW, 0 cost/hour)'
            )
        if any(b <= a for a, b in zip(powers, powers[1:])):
            raise ValueError(
                'Piecewise generation cost power breakpoints must be strictly increasing'
            )
        if any(b < a for a, b in zip(costs, costs[1:])):
            raise ValueError(
                'Piecewise cumulative generation cost must be nondecreasing'
            )
        slopes = [
            (costs[i + 1] - costs[i]) / (powers[i + 1] - powers[i])
            for i in range(len(powers) - 1)
        ]
        if any(slope < -1e-12 for slope in slopes):
            raise ValueError(
                'Piecewise incremental generation cost must be nonnegative'
            )
        if any(
            later + 1e-12 < earlier
            for earlier, later in zip(slopes, slopes[1:])
        ):
            raise ValueError(
                'Piecewise incremental generation cost must be nondecreasing '
                'for the convex runtime formulation'
            )
        return self


class UnitCommitmentGeneratorSeries(Model):
    asset_id: Identifier
    available_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    marginal_cost_per_mwh: NonNegative
    piecewise_cost_curve: PiecewiseGenerationCostCurve | None = None
    variable_om_per_mwh: NonNegative = 0.0
    no_load_cost_per_hour: NonNegative = 0.0
    startup_cost: NonNegative = 0.0
    shutdown_cost: NonNegative = 0.0
    minimum_stable_mw: NonNegative = 0.0
    ramp_up_mw_per_min: NonNegative | None = None
    ramp_down_mw_per_min: NonNegative | None = None
    minimum_up_time_hours: NonNegative = 0.0
    minimum_down_time_hours: NonNegative = 0.0
    startup_time_minutes: NonNegative = 0.0
    initial_committed: bool = False
    initial_dispatch_mw: NonNegative = 0.0
    initial_state_duration_hours: NonNegative = 0.0
    can_provide_spinning_reserve: bool = False
    can_provide_load_following_up: bool = False
    can_provide_load_following_down: bool = False
    source: str

    @model_validator(mode='after')
    def operational_bounds(self):
        if self.initial_dispatch_mw > max(self.available_mw):
            raise ValueError('initial_dispatch_mw cannot exceed maximum available_mw')
        if not self.initial_committed and self.initial_dispatch_mw > 0:
            raise ValueError('initial_dispatch_mw must be zero when initial_committed is false')
        if self.initial_committed and self.initial_dispatch_mw + 1e-9 < self.minimum_stable_mw:
            raise ValueError('initial committed dispatch cannot be below minimum_stable_mw')
        if self.minimum_stable_mw > max(self.available_mw):
            raise ValueError('minimum_stable_mw cannot exceed maximum available_mw')
        if self.piecewise_cost_curve is not None:
            max_curve_power = float(
                self.piecewise_cost_curve.points[-1].power_mw
            )
            if max_curve_power + 1e-9 < max(float(x) for x in self.available_mw):
                raise ValueError(
                    'Piecewise generation cost curve must cover maximum available_mw'
                )
        return self


class UnitCommitmentStorageSeries(Model):
    asset_id: Identifier
    charge_capacity_mw: NonNegative
    discharge_capacity_mw: NonNegative
    energy_capacity_mwh: Positive
    charge_efficiency: float = Field(gt=0, le=1)
    discharge_efficiency: float = Field(gt=0, le=1)
    soc_min: float = Field(ge=0, le=1)
    soc_max: float = Field(ge=0, le=1)
    initial_soc: float = Field(ge=0, le=1)
    terminal_soc_policy: Literal[
        'FREE',
        'MIN_INITIAL',
        'EQUAL_INITIAL',
        'FIXED',
    ] = 'FREE'
    terminal_soc: float | None = Field(default=None, ge=0, le=1)
    availability: list[bool] = Field(min_length=1, max_length=100000)
    throughput_cost_per_mwh: NonNegative = 0.0
    source: str

    @model_validator(mode='after')
    def storage_bounds(self):
        if self.soc_min >= self.soc_max:
            raise ValueError('UC storage requires soc_min < soc_max')
        if not self.soc_min <= self.initial_soc <= self.soc_max:
            raise ValueError('UC storage initial_soc must lie within SOC bounds')
        if self.terminal_soc_policy == 'FIXED':
            if self.terminal_soc is None:
                raise ValueError('FIXED terminal SOC policy requires terminal_soc')
            if not self.soc_min <= self.terminal_soc <= self.soc_max:
                raise ValueError('UC storage terminal_soc must lie within SOC bounds')
        elif self.terminal_soc is not None:
            raise ValueError(
                'terminal_soc is only valid with FIXED terminal SOC policy'
            )
        return self


class UnitCommitmentNodalLoadSeries(Model):
    load_id: Identifier
    bus_id: Identifier
    load_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    source: str


class UnitCommitmentDCNetwork(Model):
    network: GridNetwork
    nodal_loads: list[UnitCommitmentNodalLoadSeries] = Field(
        min_length=1,
        max_length=100000,
    )
    generator_bus_by_asset: dict[str, Identifier]
    storage_bus_by_asset: dict[str, Identifier] = Field(default_factory=dict)
    branch_limit_mw_by_line: dict[str, Positive]
    base_mva: Positive = 100.0
    source: str

    @model_validator(mode='after')
    def mapping_integrity(self):
        if self.network.transformers:
            raise ValueError(
                'DC UC runtime v1 supports GridLine branches only; '
                'transformer formulation is not yet validated'
            )
        if len(self.network.external_grids) != 1:
            raise ValueError(
                'DC UC runtime v1 requires exactly one GridExternalGrid '
                'as the voltage-angle reference'
            )
        bus_ids = {bus.bus_id for bus in self.network.buses}
        line_ids = {
            line.line_id for line in self.network.lines if line.in_service
        }
        if len(bus_ids) > 1 and not line_ids:
            raise ValueError(
                'DC UC runtime requires a connected in-service line network'
            )
        for item in self.nodal_loads:
            if item.bus_id not in bus_ids:
                raise ValueError(
                    f'DC UC nodal load {item.load_id} references unknown bus'
                )
        load_ids = [item.load_id for item in self.nodal_loads]
        if len(load_ids) != len(set(load_ids)):
            raise ValueError('Duplicate DC UC nodal load_id')
        for asset_id, bus_id in {
            **self.generator_bus_by_asset,
            **self.storage_bus_by_asset,
        }.items():
            if bus_id not in bus_ids:
                raise ValueError(
                    f'DC UC asset {asset_id} maps to unknown bus {bus_id}'
                )
        if set(self.branch_limit_mw_by_line) != line_ids:
            raise ValueError(
                'DC UC branch_limit_mw_by_line must cover exactly all '
                'in-service GridLine identifiers'
            )
        bus_by_id = {bus.bus_id: bus for bus in self.network.buses}
        adjacency = {bus_id: set() for bus_id in bus_ids}
        for line in self.network.lines:
            if not line.in_service:
                continue
            if abs(
                float(line.x_ohm_per_km) * float(line.length_km)
            ) <= 1e-12:
                raise ValueError(
                    f'DC UC line {line.line_id} requires nonzero reactance'
                )
            from_v = float(bus_by_id[line.from_bus].nominal_voltage_kv)
            to_v = float(bus_by_id[line.to_bus].nominal_voltage_kv)
            if abs(from_v - to_v) > 1e-9:
                raise ValueError(
                    f'DC UC line {line.line_id} requires equal nominal voltage '
                    'at both ends; transformer modeling is separate'
                )
            adjacency[line.from_bus].add(line.to_bus)
            adjacency[line.to_bus].add(line.from_bus)

        if bus_ids:
            start = next(iter(bus_ids))
            seen = {start}
            stack = [start]
            while stack:
                current = stack.pop()
                for neighbor in adjacency[current]:
                    if neighbor not in seen:
                        seen.add(neighbor)
                        stack.append(neighbor)
            if seen != bus_ids:
                raise ValueError(
                    'DC UC runtime requires all buses to be connected by '
                    'in-service GridLine branches'
                )

        slack_bus = self.network.external_grids[0].bus_id
        if slack_bus not in bus_ids:
            raise ValueError('DC UC external-grid reference bus is unknown')
        return self


class UnitCommitmentRequest(Model):
    study_id: Identifier
    scenario_id: Identifier
    timestamps: list[datetime] = Field(min_length=1, max_length=100000)
    load_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    generators: list[UnitCommitmentGeneratorSeries] = Field(min_length=1, max_length=10000)
    storages: list[UnitCommitmentStorageSeries] = Field(default_factory=list, max_length=10000)
    dc_network: UnitCommitmentDCNetwork | None = None
    reserves: list[ReserveRequirementSeries] = Field(default_factory=list, max_length=20)
    timestep_hours: Positive
    timezone: str
    currency: str = Field(min_length=1, max_length=32)
    unserved_energy_penalty_per_mwh: NonNegative
    reserve_shortfall_penalty_per_mwh: NonNegative = 0.0
    portfolio: EnergyAssetPortfolio
    input_source: str

    @model_validator(mode='after')
    def chronology_and_assets(self):
        n = len(self.timestamps)
        if len(self.load_mw) != n:
            raise ValueError('load_mw length must match timestamps')
        if any(len(g.available_mw) != n for g in self.generators):
            raise ValueError('Every UC generator availability series must match timestamps')
        if any(len(storage.availability) != n for storage in self.storages):
            raise ValueError('Every UC storage availability series must match timestamps')
        if any(len(r.required_mw) != n for r in self.reserves):
            raise ValueError('Every reserve requirement series must match timestamps')
        if any(ts.tzinfo is None or ts.utcoffset() is None for ts in self.timestamps):
            raise ValueError('Unit commitment timestamps must be timezone-aware')
        if len(set(self.timestamps)) != n:
            raise ValueError('Unit commitment timestamps must be unique')
        if n > 1:
            expected_seconds = float(self.timestep_hours) * 3600.0
            for before, after in zip(self.timestamps, self.timestamps[1:]):
                if abs((after - before).total_seconds() - expected_seconds) > 1e-6:
                    raise ValueError('Unit commitment timestamps must have exact regular spacing')
        ids = [g.asset_id for g in self.generators]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate unit commitment generator asset_id')
        storage_ids = [storage.asset_id for storage in self.storages]
        if len(storage_ids) != len(set(storage_ids)):
            raise ValueError('Duplicate unit commitment storage asset_id')
        if set(ids) & set(storage_ids):
            raise ValueError('UC generator and storage asset_id values must be distinct')
        by_id = {asset.asset_id: asset for asset in self.portfolio.assets}
        if self.portfolio.scenario_id != self.scenario_id:
            raise ValueError('Portfolio scenario_id must match unit commitment scenario_id')
        for generator in self.generators:
            asset = by_id.get(generator.asset_id)
            if asset is None:
                raise ValueError(
                    f'Unit commitment asset_id not found in portfolio: {generator.asset_id}'
                )
            if asset.asset_kind not in {'GENERATION', 'IMPORT', 'CONVERTER'}:
                raise ValueError(
                    f'Unit commitment generator {generator.asset_id} has unsupported asset_kind'
                )
            if max(generator.available_mw) > asset.installed_capacity_mw + 1e-9:
                raise ValueError(
                    f'available_mw exceeds installed capacity for {generator.asset_id}'
                )
            if (
                asset.minimum_load_mw is not None
                and abs(asset.minimum_load_mw - generator.minimum_stable_mw) > 1e-9
            ):
                raise ValueError(
                    f'minimum stable load conflicts with portfolio asset {generator.asset_id}'
                )
        for storage in self.storages:
            asset = by_id.get(storage.asset_id)
            if asset is None:
                raise ValueError(
                    f'Unit commitment storage asset_id not found in portfolio: {storage.asset_id}'
                )
            if asset.asset_kind != 'STORAGE':
                raise ValueError(
                    f'Unit commitment storage {storage.asset_id} must reference STORAGE asset'
                )
            if storage.charge_capacity_mw > asset.installed_capacity_mw + 1e-9:
                raise ValueError(
                    f'UC storage charge capacity exceeds installed capacity for {storage.asset_id}'
                )
            if storage.discharge_capacity_mw > asset.installed_capacity_mw + 1e-9:
                raise ValueError(
                    f'UC storage discharge capacity exceeds installed capacity for {storage.asset_id}'
                )
            if (
                asset.energy_capacity_mwh is not None
                and abs(float(asset.energy_capacity_mwh) - float(storage.energy_capacity_mwh)) > 1e-9
            ):
                raise ValueError(
                    f'UC storage energy capacity conflicts with portfolio asset {storage.asset_id}'
                )
        if self.dc_network is not None:
            if any(
                len(item.load_mw) != n
                for item in self.dc_network.nodal_loads
            ):
                raise ValueError(
                    'Every DC UC nodal load series must match timestamps'
                )
            nodal_total = [
                sum(float(item.load_mw[t]) for item in self.dc_network.nodal_loads)
                for t in range(n)
            ]
            for t, (aggregate, nodal) in enumerate(
                zip(self.load_mw, nodal_total)
            ):
                if abs(float(aggregate) - nodal) > 1e-8:
                    raise ValueError(
                        f'DC UC nodal load total does not match aggregate load at period {t}'
                    )
            if set(self.dc_network.generator_bus_by_asset) != set(ids):
                raise ValueError(
                    'DC UC generator_bus_by_asset must cover exactly UC generators'
                )
            if set(self.dc_network.storage_bus_by_asset) != set(storage_ids):
                raise ValueError(
                    'DC UC storage_bus_by_asset must cover exactly UC storages'
                )
        reserve_types = [r.reserve_type for r in self.reserves]
        if len(reserve_types) != len(set(reserve_types)):
            raise ValueError('Duplicate reserve requirement type')
        return self


class UnitCommitmentPoint(Model):
    timestamp: datetime
    load_mw: NonNegative
    committed_by_asset: dict[str, bool]
    startup_by_asset: dict[str, bool]
    shutdown_by_asset: dict[str, bool]
    dispatch_mw_by_asset: dict[str, NonNegative]
    storage_charge_mw_by_asset: dict[str, NonNegative] = Field(default_factory=dict)
    storage_discharge_mw_by_asset: dict[str, NonNegative] = Field(default_factory=dict)
    storage_energy_mwh_by_asset: dict[str, NonNegative] = Field(default_factory=dict)
    storage_soc_by_asset: dict[str, float] = Field(default_factory=dict)
    bus_angle_rad_by_bus: dict[str, float] = Field(default_factory=dict)
    branch_flow_mw_by_line: dict[str, float] = Field(default_factory=dict)
    unserved_mw_by_bus: dict[str, NonNegative] = Field(default_factory=dict)
    reserve_mw_by_type: dict[str, NonNegative]
    unserved_mw: NonNegative
    reserve_shortfall_mw_by_type: dict[str, NonNegative]
    production_cost: NonNegative


class UnitCommitmentResult(Model):
    method: str
    solver_name: str
    solver_version: str | None = None
    study_id: Identifier
    scenario_id: Identifier
    currency: str
    timestep_hours: Positive
    periods: int = Field(gt=0, strict=True)
    total_cost: NonNegative
    variable_cost: NonNegative
    startup_cost: NonNegative
    shutdown_cost: NonNegative
    no_load_cost: NonNegative
    unserved_energy_mwh: NonNegative
    unserved_energy_cost: NonNegative = 0.0
    reserve_shortfall_mwh_by_type: dict[str, NonNegative]
    reserve_shortfall_cost: NonNegative = 0.0
    storage_charge_input_mwh_by_asset: dict[str, NonNegative] = Field(default_factory=dict)
    storage_discharge_output_mwh_by_asset: dict[str, NonNegative] = Field(default_factory=dict)
    storage_conversion_loss_mwh_by_asset: dict[str, NonNegative] = Field(default_factory=dict)
    storage_final_soc_by_asset: dict[str, float] = Field(default_factory=dict)
    storage_throughput_cost: NonNegative = 0.0
    transmission_constrained: bool = False
    maximum_absolute_branch_flow_mw_by_line: dict[str, NonNegative] = Field(
        default_factory=dict
    )
    solver_metadata: dict[str, str | float | bool | None] = Field(default_factory=dict)
    source: str | None = None
    points: list[UnitCommitmentPoint]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class UnitCommitmentSolver(Protocol):
    def run(self, request: UnitCommitmentRequest) -> UnitCommitmentResult: ...
