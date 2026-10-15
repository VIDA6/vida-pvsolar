"""Vida-native unit commitment MILP using Pyomo + HiGHS.

This runtime intentionally implements a bounded, solver-neutral UC subset and
keeps GridPath as an external reference/cross-validation boundary.
"""
from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import math
from typing import Any

from ..platform.dispatch import (
    UnitCommitmentPoint,
    UnitCommitmentRequest,
    UnitCommitmentResult,
)


class UnitCommitmentRuntimeError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


def unit_commitment_runtime_available() -> bool:
    return (
        importlib.util.find_spec("pyomo") is not None
        and importlib.util.find_spec("highspy") is not None
    )


def _periods(hours: float, timestep_hours: float) -> int:
    if hours <= 0:
        return 0
    return int(math.ceil(hours / timestep_hours - 1e-12))


def _clean_nonnegative(value: Any, tol: float = 1e-8) -> float:
    x = float(value)
    if x < -tol:
        raise UnitCommitmentRuntimeError(
            "NEGATIVE_SOLVER_RESULT",
            f"normalized nonnegative result received {x}",
        )
    return max(0.0, x)


def _validate_runtime_scope(request: UnitCommitmentRequest) -> list[str]:
    warnings: list[str] = []

    if any(float(g.startup_time_minutes) > 0 for g in request.generators):
        offenders = [
            g.asset_id
            for g in request.generators
            if float(g.startup_time_minutes) > 0
        ]
        raise UnitCommitmentRuntimeError(
            "STARTUP_TRAJECTORY_NOT_VALIDATED",
            "nonzero startup_time_minutes requires an explicit startup trajectory: "
            + ",".join(offenders),
        )

    unsupported_reserves = sorted(
        {
            r.reserve_type
            for r in request.reserves
            if r.reserve_type in {"REGULATION_UP", "REGULATION_DOWN"}
        }
    )
    if unsupported_reserves:
        raise UnitCommitmentRuntimeError(
            "REGULATION_RESERVE_NOT_VALIDATED",
            ",".join(unsupported_reserves),
        )

    dt = float(request.timestep_hours)
    for generator in request.generators:
        for label, hours in (
            ("minimum_up_time_hours", float(generator.minimum_up_time_hours)),
            ("minimum_down_time_hours", float(generator.minimum_down_time_hours)),
        ):
            if hours > 0:
                ratio = hours / dt
                if abs(ratio - round(ratio)) > 1e-9:
                    warnings.append(
                        f"{label.upper()}_ROUNDED_UP_TO_TIMESTEP:{generator.asset_id}"
                    )

    if request.reserves:
        warnings.append("RESERVES_MODELED_AS_CAPACITY_HEADROOM_NOT_RESPONSE_DYNAMICS")
        if request.dc_network is not None:
            warnings.append(
                "RESERVE_REQUIREMENTS_ARE_SYSTEM_WIDE_NOT_NETWORK_DELIVERABILITY_CONSTRAINED"
            )
    for generator in request.generators:
        if generator.piecewise_cost_curve is not None:
            warnings.append(
                f"SCALAR_MARGINAL_COST_IGNORED_FOR_PIECEWISE_CURVE:{generator.asset_id}"
            )

    return sorted(set(warnings))


def run_unit_commitment(
    request: UnitCommitmentRequest,
) -> UnitCommitmentResult:
    if not unit_commitment_runtime_available():
        raise RuntimeError("PYOMO_HIGHS_UNIT_COMMITMENT_RUNTIME_UNAVAILABLE")

    warnings = _validate_runtime_scope(request)

    pyo = importlib.import_module("pyomo.environ")
    dt = float(request.timestep_hours)
    generators = list(request.generators)
    generator_ids = [g.asset_id for g in generators]
    generator_by_id = {g.asset_id: g for g in generators}
    storages = list(request.storages)
    storage_ids = [storage.asset_id for storage in storages]
    storage_by_id = {storage.asset_id: storage for storage in storages}
    n_periods = len(request.timestamps)
    time_ids = list(range(n_periods))
    reserve_types = [r.reserve_type for r in request.reserves]
    reserve_by_type = {r.reserve_type: r for r in request.reserves}

    dc_network = request.dc_network
    dc_bus_ids: list[str] = []
    dc_line_ids: list[str] = []
    dc_load_by_bus: dict[str, list[float]] = {}
    dc_generators_by_bus: dict[str, list[str]] = {}
    dc_storages_by_bus: dict[str, list[str]] = {}
    dc_incoming_lines: dict[str, list[str]] = {}
    dc_outgoing_lines: dict[str, list[str]] = {}
    dc_line_coefficient_mw_per_rad: dict[str, float] = {}
    dc_line_limit_mw: dict[str, float] = {}
    dc_line_from_bus: dict[str, str] = {}
    dc_line_to_bus: dict[str, str] = {}
    dc_slack_bus: str | None = None
    dc_slack_angle_rad = 0.0

    if dc_network is not None:
        network = dc_network.network
        dc_bus_ids = [bus.bus_id for bus in network.buses]
        dc_load_by_bus = {
            bus_id: [0.0] * n_periods for bus_id in dc_bus_ids
        }
        dc_generators_by_bus = {bus_id: [] for bus_id in dc_bus_ids}
        dc_storages_by_bus = {bus_id: [] for bus_id in dc_bus_ids}
        dc_incoming_lines = {bus_id: [] for bus_id in dc_bus_ids}
        dc_outgoing_lines = {bus_id: [] for bus_id in dc_bus_ids}

        for load in dc_network.nodal_loads:
            for t, value in enumerate(load.load_mw):
                dc_load_by_bus[load.bus_id][t] += float(value)

        for asset_id, bus_id in dc_network.generator_bus_by_asset.items():
            dc_generators_by_bus[bus_id].append(asset_id)
        for asset_id, bus_id in dc_network.storage_bus_by_asset.items():
            dc_storages_by_bus[bus_id].append(asset_id)

        bus_by_id = {bus.bus_id: bus for bus in network.buses}
        for line in network.lines:
            if not line.in_service:
                continue
            line_id = line.line_id
            dc_line_ids.append(line_id)
            dc_line_from_bus[line_id] = line.from_bus
            dc_line_to_bus[line_id] = line.to_bus
            dc_outgoing_lines[line.from_bus].append(line_id)
            dc_incoming_lines[line.to_bus].append(line_id)
            x_ohm = float(line.x_ohm_per_km) * float(line.length_km)
            voltage_kv = float(
                bus_by_id[line.from_bus].nominal_voltage_kv
            )
            z_base_ohm = voltage_kv * voltage_kv / float(dc_network.base_mva)
            x_pu = x_ohm / z_base_ohm
            dc_line_coefficient_mw_per_rad[line_id] = (
                float(dc_network.base_mva) / x_pu
            )
            dc_line_limit_mw[line_id] = float(
                dc_network.branch_limit_mw_by_line[line_id]
            )

        reference = network.external_grids[0]
        dc_slack_bus = reference.bus_id
        dc_slack_angle_rad = math.radians(float(reference.angle_deg))

    piecewise_segment_keys: list[tuple[str, int]] = []
    piecewise_segment_width_mw: dict[tuple[str, int], float] = {}
    piecewise_segment_cost_per_mwh: dict[tuple[str, int], float] = {}
    for generator in generators:
        curve = generator.piecewise_cost_curve
        if curve is None:
            continue
        points = curve.points
        for index in range(len(points) - 1):
            key = (generator.asset_id, index)
            width = float(points[index + 1].power_mw) - float(
                points[index].power_mw
            )
            delta_cost_per_hour = float(
                points[index + 1].cumulative_variable_cost_per_hour
            ) - float(points[index].cumulative_variable_cost_per_hour)
            piecewise_segment_keys.append(key)
            piecewise_segment_width_mw[key] = width
            piecewise_segment_cost_per_mwh[key] = (
                delta_cost_per_hour / width
            )

    installed_by_id = {
        asset.asset_id: float(asset.installed_capacity_mw)
        for asset in request.portfolio.assets
    }

    model = pyo.ConcreteModel(name=f"vida_uc_{request.study_id}")
    model.G = pyo.Set(initialize=generator_ids, ordered=True)
    model.S = pyo.Set(initialize=storage_ids, ordered=True)
    model.B = pyo.Set(initialize=dc_bus_ids, ordered=True)
    model.L = pyo.Set(initialize=dc_line_ids, ordered=True)
    model.PW = pyo.Set(
        dimen=2,
        initialize=piecewise_segment_keys,
        ordered=True,
    )
    model.T = pyo.Set(initialize=time_ids, ordered=True)
    model.R = pyo.Set(initialize=reserve_types, ordered=True)

    model.commit = pyo.Var(model.G, model.T, domain=pyo.Binary)
    model.startup = pyo.Var(model.G, model.T, domain=pyo.Binary)
    model.shutdown = pyo.Var(model.G, model.T, domain=pyo.Binary)
    model.dispatch = pyo.Var(model.G, model.T, domain=pyo.NonNegativeReals)
    model.unserved = pyo.Var(model.T, domain=pyo.NonNegativeReals)
    model.nodal_unserved = pyo.Var(
        model.B,
        model.T,
        domain=pyo.NonNegativeReals,
    )
    model.bus_angle = pyo.Var(model.B, model.T, domain=pyo.Reals)
    model.branch_flow = pyo.Var(model.L, model.T, domain=pyo.Reals)
    model.storage_charge = pyo.Var(model.S, model.T, domain=pyo.NonNegativeReals)
    model.storage_discharge = pyo.Var(model.S, model.T, domain=pyo.NonNegativeReals)
    model.storage_energy = pyo.Var(model.S, model.T, domain=pyo.NonNegativeReals)
    model.storage_charge_mode = pyo.Var(model.S, model.T, domain=pyo.Binary)
    model.piecewise_dispatch = pyo.Var(
        model.PW,
        model.T,
        domain=pyo.NonNegativeReals,
    )
    model.reserve = pyo.Var(
        model.G,
        model.R,
        model.T,
        domain=pyo.NonNegativeReals,
    )
    model.reserve_shortfall = pyo.Var(
        model.R,
        model.T,
        domain=pyo.NonNegativeReals,
    )

    if dc_network is None:
        def _power_balance(m, t):
            return (
                sum(m.dispatch[g, t] for g in m.G)
                + sum(m.storage_discharge[storage, t] for storage in m.S)
                + m.unserved[t]
                == float(request.load_mw[t])
                + sum(m.storage_charge[storage, t] for storage in m.S)
            )

        model.power_balance = pyo.Constraint(model.T, rule=_power_balance)
    else:
        def _global_unserved_link(m, t):
            return m.unserved[t] == sum(
                m.nodal_unserved[bus, t] for bus in m.B
            )

        model.global_unserved_link = pyo.Constraint(
            model.T,
            rule=_global_unserved_link,
        )

        model.dc_network_constraints = pyo.ConstraintList()
        assert dc_slack_bus is not None

        for t in time_ids:
            model.dc_network_constraints.add(
                model.bus_angle[dc_slack_bus, t]
                == dc_slack_angle_rad
            )

            for line_id in dc_line_ids:
                model.dc_network_constraints.add(
                    model.branch_flow[line_id, t]
                    == dc_line_coefficient_mw_per_rad[line_id]
                    * (
                        model.bus_angle[
                            dc_line_from_bus[line_id], t
                        ]
                        - model.bus_angle[
                            dc_line_to_bus[line_id], t
                        ]
                    )
                )
                limit = dc_line_limit_mw[line_id]
                model.dc_network_constraints.add(
                    model.branch_flow[line_id, t] <= limit
                )
                model.dc_network_constraints.add(
                    model.branch_flow[line_id, t] >= -limit
                )

            for bus_id in dc_bus_ids:
                generation = sum(
                    model.dispatch[g, t]
                    for g in dc_generators_by_bus[bus_id]
                )
                discharge = sum(
                    model.storage_discharge[sid, t]
                    for sid in dc_storages_by_bus[bus_id]
                )
                charge = sum(
                    model.storage_charge[sid, t]
                    for sid in dc_storages_by_bus[bus_id]
                )
                inflow = sum(
                    model.branch_flow[line_id, t]
                    for line_id in dc_incoming_lines[bus_id]
                )
                outflow = sum(
                    model.branch_flow[line_id, t]
                    for line_id in dc_outgoing_lines[bus_id]
                )
                model.dc_network_constraints.add(
                    generation
                    + discharge
                    + model.nodal_unserved[bus_id, t]
                    + inflow
                    - outflow
                    == dc_load_by_bus[bus_id][t] + charge
                )

    def _dispatch_upper(m, g, t):
        generator = generator_by_id[g]
        return (
            m.dispatch[g, t]
            <= float(generator.available_mw[t]) * m.commit[g, t]
        )

    def _dispatch_lower(m, g, t):
        generator = generator_by_id[g]
        return (
            m.dispatch[g, t]
            >= float(generator.minimum_stable_mw) * m.commit[g, t]
        )

    model.dispatch_upper = pyo.Constraint(model.G, model.T, rule=_dispatch_upper)
    model.dispatch_lower = pyo.Constraint(model.G, model.T, rule=_dispatch_lower)

    model.piecewise_cost_constraints = pyo.ConstraintList()
    for generator in generators:
        curve = generator.piecewise_cost_curve
        if curve is None:
            continue
        g = generator.asset_id
        keys = [
            (g, index)
            for index in range(len(curve.points) - 1)
        ]
        for t in time_ids:
            model.piecewise_cost_constraints.add(
                model.dispatch[g, t]
                == sum(
                    model.piecewise_dispatch[key, t]
                    for key in keys
                )
            )
            for key in keys:
                model.piecewise_cost_constraints.add(
                    model.piecewise_dispatch[key, t]
                    <= piecewise_segment_width_mw[key]
                    * model.commit[g, t]
                )

    model.storage_constraints = pyo.ConstraintList()
    for storage in storages:
        sid = storage.asset_id
        energy_capacity = float(storage.energy_capacity_mwh)
        min_energy = float(storage.soc_min) * energy_capacity
        max_energy = float(storage.soc_max) * energy_capacity
        initial_energy = float(storage.initial_soc) * energy_capacity
        charge_eff = float(storage.charge_efficiency)
        discharge_eff = float(storage.discharge_efficiency)

        for t in time_ids:
            available = 1.0 if storage.availability[t] else 0.0
            model.storage_constraints.add(
                model.storage_charge[sid, t]
                <= float(storage.charge_capacity_mw)
                * available
                * model.storage_charge_mode[sid, t]
            )
            model.storage_constraints.add(
                model.storage_discharge[sid, t]
                <= float(storage.discharge_capacity_mw)
                * available
                * (1 - model.storage_charge_mode[sid, t])
            )
            model.storage_constraints.add(
                model.storage_energy[sid, t] >= min_energy
            )
            model.storage_constraints.add(
                model.storage_energy[sid, t] <= max_energy
            )

            previous_energy = (
                initial_energy
                if t == 0
                else model.storage_energy[sid, t - 1]
            )
            model.storage_constraints.add(
                model.storage_energy[sid, t]
                == previous_energy
                + model.storage_charge[sid, t] * charge_eff * dt
                - model.storage_discharge[sid, t] / discharge_eff * dt
            )

        if n_periods:
            final_energy = model.storage_energy[sid, n_periods - 1]
            if storage.terminal_soc_policy == "MIN_INITIAL":
                model.storage_constraints.add(final_energy >= initial_energy)
            elif storage.terminal_soc_policy == "EQUAL_INITIAL":
                model.storage_constraints.add(final_energy == initial_energy)
            elif storage.terminal_soc_policy == "FIXED":
                model.storage_constraints.add(
                    final_energy
                    == float(storage.terminal_soc) * energy_capacity
                )

    def _transition(m, g, t):
        generator = generator_by_id[g]
        if t == 0:
            previous = 1.0 if generator.initial_committed else 0.0
        else:
            previous = m.commit[g, t - 1]
        return (
            m.commit[g, t] - previous
            == m.startup[g, t] - m.shutdown[g, t]
        )

    model.transition = pyo.Constraint(model.G, model.T, rule=_transition)

    def _no_simultaneous_transition(m, g, t):
        return m.startup[g, t] + m.shutdown[g, t] <= 1

    model.no_simultaneous_transition = pyo.Constraint(
        model.G,
        model.T,
        rule=_no_simultaneous_transition,
    )

    model.operational_constraints = pyo.ConstraintList()

    for generator in generators:
        g = generator.asset_id

        ramp_up = (
            None
            if generator.ramp_up_mw_per_min is None
            else float(generator.ramp_up_mw_per_min) * 60.0 * dt
        )
        ramp_down = (
            None
            if generator.ramp_down_mw_per_min is None
            else float(generator.ramp_down_mw_per_min) * 60.0 * dt
        )

        if ramp_up is not None:
            model.operational_constraints.add(
                model.dispatch[g, 0] - float(generator.initial_dispatch_mw)
                <= ramp_up
                + float(generator.available_mw[0]) * model.startup[g, 0]
            )
            for t in time_ids[1:]:
                model.operational_constraints.add(
                    model.dispatch[g, t] - model.dispatch[g, t - 1]
                    <= ramp_up
                    + float(generator.available_mw[t]) * model.startup[g, t]
                )

        if ramp_down is not None:
            model.operational_constraints.add(
                float(generator.initial_dispatch_mw) - model.dispatch[g, 0]
                <= ramp_down
                + installed_by_id[g] * model.shutdown[g, 0]
            )
            for t in time_ids[1:]:
                model.operational_constraints.add(
                    model.dispatch[g, t - 1] - model.dispatch[g, t]
                    <= ramp_down
                    + float(generator.available_mw[t - 1])
                    * model.shutdown[g, t]
                )

        min_up_periods = _periods(
            float(generator.minimum_up_time_hours),
            dt,
        )
        if min_up_periods > 0:
            for t in time_ids:
                first = max(0, t - min_up_periods + 1)
                model.operational_constraints.add(
                    sum(model.startup[g, k] for k in range(first, t + 1))
                    <= model.commit[g, t]
                )

        min_down_periods = _periods(
            float(generator.minimum_down_time_hours),
            dt,
        )
        if min_down_periods > 0:
            for t in time_ids:
                first = max(0, t - min_down_periods + 1)
                model.operational_constraints.add(
                    sum(model.shutdown[g, k] for k in range(first, t + 1))
                    <= 1 - model.commit[g, t]
                )

        if generator.initial_committed:
            remaining_up = max(
                0.0,
                float(generator.minimum_up_time_hours)
                - float(generator.initial_state_duration_hours),
            )
            for t in range(min(n_periods, _periods(remaining_up, dt))):
                model.operational_constraints.add(model.commit[g, t] == 1)
        else:
            remaining_down = max(
                0.0,
                float(generator.minimum_down_time_hours)
                - float(generator.initial_state_duration_hours),
            )
            for t in range(min(n_periods, _periods(remaining_down, dt))):
                model.operational_constraints.add(model.commit[g, t] == 0)

    up_types = {"SPINNING_UP", "LOAD_FOLLOWING_UP"}
    down_types = {"LOAD_FOLLOWING_DOWN"}

    def _eligible(generator, reserve_type: str) -> bool:
        if reserve_type == "SPINNING_UP":
            return bool(generator.can_provide_spinning_reserve)
        if reserve_type == "LOAD_FOLLOWING_UP":
            return bool(generator.can_provide_load_following_up)
        if reserve_type == "LOAD_FOLLOWING_DOWN":
            return bool(generator.can_provide_load_following_down)
        return False

    model.reserve_constraints = pyo.ConstraintList()

    for g in generator_ids:
        generator = generator_by_id[g]
        for reserve_type in reserve_types:
            if not _eligible(generator, reserve_type):
                for t in time_ids:
                    model.reserve_constraints.add(
                        model.reserve[g, reserve_type, t] == 0
                    )

        for t in time_ids:
            present_up = [r for r in reserve_types if r in up_types]
            if present_up:
                model.reserve_constraints.add(
                    sum(model.reserve[g, r, t] for r in present_up)
                    <= float(generator.available_mw[t]) * model.commit[g, t]
                    - model.dispatch[g, t]
                )
            present_down = [r for r in reserve_types if r in down_types]
            if present_down:
                model.reserve_constraints.add(
                    sum(model.reserve[g, r, t] for r in present_down)
                    <= model.dispatch[g, t]
                    - float(generator.minimum_stable_mw) * model.commit[g, t]
                )

    for reserve_type in reserve_types:
        requirement = reserve_by_type[reserve_type]
        for t in time_ids:
            model.reserve_constraints.add(
                sum(
                    model.reserve[g, reserve_type, t]
                    for g in generator_ids
                )
                + model.reserve_shortfall[reserve_type, t]
                >= float(requirement.required_mw[t])
            )

    variable_terms = []
    for g in generator_ids:
        generator = generator_by_id[g]
        for t in time_ids:
            if generator.piecewise_cost_curve is None:
                variable_terms.append(
                    (
                        float(generator.marginal_cost_per_mwh)
                        + float(generator.variable_om_per_mwh)
                    )
                    * model.dispatch[g, t]
                    * dt
                )
            else:
                variable_terms.append(
                    float(generator.variable_om_per_mwh)
                    * model.dispatch[g, t]
                    * dt
                )
                for index in range(
                    len(generator.piecewise_cost_curve.points) - 1
                ):
                    key = (g, index)
                    variable_terms.append(
                        piecewise_segment_cost_per_mwh[key]
                        * model.piecewise_dispatch[key, t]
                        * dt
                    )
    variable_expr = sum(variable_terms)
    no_load_expr = sum(
        float(generator_by_id[g].no_load_cost_per_hour)
        * model.commit[g, t]
        * dt
        for g in generator_ids
        for t in time_ids
    )
    startup_expr = sum(
        float(generator_by_id[g].startup_cost) * model.startup[g, t]
        for g in generator_ids
        for t in time_ids
    )
    shutdown_expr = sum(
        float(generator_by_id[g].shutdown_cost) * model.shutdown[g, t]
        for g in generator_ids
        for t in time_ids
    )
    unserved_expr = sum(
        float(request.unserved_energy_penalty_per_mwh)
        * model.unserved[t]
        * dt
        for t in time_ids
    )
    reserve_shortfall_expr = sum(
        float(request.reserve_shortfall_penalty_per_mwh)
        * model.reserve_shortfall[r, t]
        * dt
        for r in reserve_types
        for t in time_ids
    )
    storage_throughput_expr = sum(
        float(storage_by_id[sid].throughput_cost_per_mwh)
        * (
            model.storage_charge[sid, t]
            + model.storage_discharge[sid, t]
        )
        * dt
        for sid in storage_ids
        for t in time_ids
    )

    model.objective = pyo.Objective(
        expr=(
            variable_expr
            + no_load_expr
            + startup_expr
            + shutdown_expr
            + unserved_expr
            + reserve_shortfall_expr
            + storage_throughput_expr
        ),
        sense=pyo.minimize,
    )

    solver = pyo.SolverFactory("highs")
    if not solver.available(False):
        raise RuntimeError("HIGHS_SOLVER_UNAVAILABLE")

    try:
        solve_result = solver.solve(model)
    except Exception as exc:
        raise UnitCommitmentRuntimeError(
            "SOLVER_FAILED",
            f"{exc.__class__.__name__}: {exc}",
        ) from exc

    termination = str(solve_result.solver.termination_condition).lower()
    if termination != "optimal":
        raise UnitCommitmentRuntimeError(
            "NON_OPTIMAL_SOLUTION",
            f"termination_condition={termination}",
        )

    points: list[UnitCommitmentPoint] = []
    total_variable_cost = 0.0
    total_startup_cost = 0.0
    total_shutdown_cost = 0.0
    total_no_load_cost = 0.0
    total_unserved_energy = 0.0
    total_unserved_cost = 0.0
    reserve_shortfall_mwh = {r: 0.0 for r in reserve_types}
    total_reserve_shortfall_cost = 0.0
    total_storage_throughput_cost = 0.0
    storage_charge_input_mwh = {sid: 0.0 for sid in storage_ids}
    storage_discharge_output_mwh = {sid: 0.0 for sid in storage_ids}
    storage_conversion_loss_mwh = {sid: 0.0 for sid in storage_ids}
    storage_final_soc = {}
    maximum_absolute_branch_flow_mw = {
        line_id: 0.0 for line_id in dc_line_ids
    }

    for t, timestamp in enumerate(request.timestamps):
        committed: dict[str, bool] = {}
        startup: dict[str, bool] = {}
        shutdown: dict[str, bool] = {}
        dispatch: dict[str, float] = {}

        point_variable = 0.0
        point_startup = 0.0
        point_shutdown = 0.0
        point_no_load = 0.0
        point_storage_cost = 0.0
        storage_charge: dict[str, float] = {}
        storage_discharge: dict[str, float] = {}
        storage_energy: dict[str, float] = {}
        storage_soc: dict[str, float] = {}

        for g in generator_ids:
            generator = generator_by_id[g]
            is_committed = float(pyo.value(model.commit[g, t])) >= 0.5
            did_start = float(pyo.value(model.startup[g, t])) >= 0.5
            did_shutdown = float(pyo.value(model.shutdown[g, t])) >= 0.5
            dispatch_mw = _clean_nonnegative(
                pyo.value(model.dispatch[g, t])
            )

            committed[g] = is_committed
            startup[g] = did_start
            shutdown[g] = did_shutdown
            dispatch[g] = dispatch_mw

            if generator.piecewise_cost_curve is None:
                point_variable += (
                    float(generator.marginal_cost_per_mwh)
                    + float(generator.variable_om_per_mwh)
                ) * dispatch_mw * dt
            else:
                point_variable += (
                    float(generator.variable_om_per_mwh)
                    * dispatch_mw
                    * dt
                )
                for index in range(
                    len(generator.piecewise_cost_curve.points) - 1
                ):
                    key = (g, index)
                    segment_mw = _clean_nonnegative(
                        pyo.value(model.piecewise_dispatch[key, t])
                    )
                    point_variable += (
                        piecewise_segment_cost_per_mwh[key]
                        * segment_mw
                        * dt
                    )
            point_no_load += (
                float(generator.no_load_cost_per_hour)
                * (1.0 if is_committed else 0.0)
                * dt
            )
            point_startup += (
                float(generator.startup_cost)
                * (1.0 if did_start else 0.0)
            )
            point_shutdown += (
                float(generator.shutdown_cost)
                * (1.0 if did_shutdown else 0.0)
            )

        for sid in storage_ids:
            storage = storage_by_id[sid]
            charge_mw = _clean_nonnegative(
                pyo.value(model.storage_charge[sid, t])
            )
            discharge_mw = _clean_nonnegative(
                pyo.value(model.storage_discharge[sid, t])
            )
            energy_mwh = _clean_nonnegative(
                pyo.value(model.storage_energy[sid, t])
            )
            soc = energy_mwh / float(storage.energy_capacity_mwh)
            storage_charge[sid] = charge_mw
            storage_discharge[sid] = discharge_mw
            storage_energy[sid] = energy_mwh
            storage_soc[sid] = soc
            storage_charge_input_mwh[sid] += charge_mw * dt
            storage_discharge_output_mwh[sid] += discharge_mw * dt
            stored_gain = charge_mw * float(storage.charge_efficiency) * dt
            stored_draw = (
                discharge_mw / float(storage.discharge_efficiency) * dt
            )
            storage_conversion_loss_mwh[sid] += (
                charge_mw * dt - stored_gain
                + stored_draw - discharge_mw * dt
            )
            point_storage_cost += (
                float(storage.throughput_cost_per_mwh)
                * (charge_mw + discharge_mw)
                * dt
            )
            if t == n_periods - 1:
                storage_final_soc[sid] = soc

        bus_angle: dict[str, float] = {}
        branch_flow: dict[str, float] = {}
        unserved_by_bus: dict[str, float] = {}
        if dc_network is not None:
            for bus_id in dc_bus_ids:
                bus_angle[bus_id] = float(
                    pyo.value(model.bus_angle[bus_id, t])
                )
                unserved_by_bus[bus_id] = _clean_nonnegative(
                    pyo.value(model.nodal_unserved[bus_id, t])
                )
            for line_id in dc_line_ids:
                flow = float(pyo.value(model.branch_flow[line_id, t]))
                branch_flow[line_id] = flow
                maximum_absolute_branch_flow_mw[line_id] = max(
                    maximum_absolute_branch_flow_mw[line_id],
                    abs(flow),
                )

        unserved_mw = _clean_nonnegative(pyo.value(model.unserved[t]))
        point_unserved_cost = (
            float(request.unserved_energy_penalty_per_mwh)
            * unserved_mw
            * dt
        )
        total_unserved_energy += unserved_mw * dt
        total_unserved_cost += point_unserved_cost

        reserve_mw_by_type: dict[str, float] = {}
        reserve_shortfall_by_type: dict[str, float] = {}
        point_reserve_shortfall_cost = 0.0
        for reserve_type in reserve_types:
            scheduled = math.fsum(
                _clean_nonnegative(
                    pyo.value(model.reserve[g, reserve_type, t])
                )
                for g in generator_ids
            )
            shortfall = _clean_nonnegative(
                pyo.value(model.reserve_shortfall[reserve_type, t])
            )
            reserve_mw_by_type[reserve_type] = scheduled
            reserve_shortfall_by_type[reserve_type] = shortfall
            reserve_shortfall_mwh[reserve_type] += shortfall * dt
            point_reserve_shortfall_cost += (
                float(request.reserve_shortfall_penalty_per_mwh)
                * shortfall
                * dt
            )

        total_variable_cost += point_variable
        total_startup_cost += point_startup
        total_shutdown_cost += point_shutdown
        total_no_load_cost += point_no_load
        total_reserve_shortfall_cost += point_reserve_shortfall_cost
        total_storage_throughput_cost += point_storage_cost

        points.append(
            UnitCommitmentPoint(
                timestamp=timestamp,
                load_mw=float(request.load_mw[t]),
                committed_by_asset=committed,
                startup_by_asset=startup,
                shutdown_by_asset=shutdown,
                dispatch_mw_by_asset=dispatch,
                storage_charge_mw_by_asset=storage_charge,
                storage_discharge_mw_by_asset=storage_discharge,
                storage_energy_mwh_by_asset=storage_energy,
                storage_soc_by_asset=storage_soc,
                bus_angle_rad_by_bus=bus_angle,
                branch_flow_mw_by_line=branch_flow,
                unserved_mw_by_bus=unserved_by_bus,
                reserve_mw_by_type=reserve_mw_by_type,
                unserved_mw=unserved_mw,
                reserve_shortfall_mw_by_type=reserve_shortfall_by_type,
                production_cost=(
                    point_variable
                    + point_startup
                    + point_shutdown
                    + point_no_load
                    + point_unserved_cost
                    + point_reserve_shortfall_cost
                    + point_storage_cost
                ),
            )
        )

    total_cost = (
        total_variable_cost
        + total_startup_cost
        + total_shutdown_cost
        + total_no_load_cost
        + total_unserved_cost
        + total_reserve_shortfall_cost
        + total_storage_throughput_cost
    )
    objective_value = float(pyo.value(model.objective))
    tolerance = 1e-5 * max(1.0, abs(total_cost), abs(objective_value))
    if abs(total_cost - objective_value) > tolerance:
        raise UnitCommitmentRuntimeError(
            "OBJECTIVE_RECONCILIATION_FAILED",
            f"normalized={total_cost} solver={objective_value}",
        )

    solver_time = getattr(solve_result.solver, "time", None)
    metadata: dict[str, str | float | bool | None] = {
        "pyomo_version": importlib.metadata.version("Pyomo"),
        "highspy_version": importlib.metadata.version("highspy"),
        "termination_condition": termination,
        "transmission_constrained": dc_network is not None,
    }
    if dc_network is not None:
        metadata["dc_network_id"] = dc_network.network.network_id
        metadata["dc_slack_bus"] = dc_slack_bus
        metadata["dc_branch_count"] = float(len(dc_line_ids))
    if solver_time is not None:
        try:
            metadata["solver_time_seconds"] = float(solver_time)
        except (TypeError, ValueError):
            pass

    return UnitCommitmentResult(
        method=(
            "vida_pyomo_highs_unit_commitment_v4_dc_network"
            if dc_network is not None
            else (
                "vida_pyomo_highs_unit_commitment_v3_piecewise"
                if piecewise_segment_keys
                else (
                    "vida_pyomo_highs_unit_commitment_v2_storage"
                    if storage_ids
                    else "vida_pyomo_highs_unit_commitment_v1"
                )
            )
        ),
        solver_name="HiGHS/Pyomo",
        solver_version=importlib.metadata.version("highspy"),
        study_id=request.study_id,
        scenario_id=request.scenario_id,
        currency=request.currency,
        timestep_hours=dt,
        periods=n_periods,
        total_cost=total_cost,
        variable_cost=total_variable_cost,
        startup_cost=total_startup_cost,
        shutdown_cost=total_shutdown_cost,
        no_load_cost=total_no_load_cost,
        unserved_energy_mwh=total_unserved_energy,
        unserved_energy_cost=total_unserved_cost,
        reserve_shortfall_mwh_by_type=reserve_shortfall_mwh,
        reserve_shortfall_cost=total_reserve_shortfall_cost,
        storage_charge_input_mwh_by_asset=storage_charge_input_mwh,
        storage_discharge_output_mwh_by_asset=storage_discharge_output_mwh,
        storage_conversion_loss_mwh_by_asset=storage_conversion_loss_mwh,
        storage_final_soc_by_asset=storage_final_soc,
        storage_throughput_cost=total_storage_throughput_cost,
        transmission_constrained=dc_network is not None,
        maximum_absolute_branch_flow_mw_by_line=maximum_absolute_branch_flow_mw,
        solver_metadata=metadata,
        source=request.input_source,
        points=points,
        warnings=warnings,
        limitations=[
            "Vida-native MILP runtime; GridPath remains an external reference/cross-validation boundary.",
            "Nonzero startup_time_minutes/startup trajectories are not validated and are rejected.",
            "Spinning/load-following reserves are capacity-headroom constraints only; reserve response-time and ramp deliverability are not modeled.",
            "Regulation reserves are not validated in this runtime.",
            "Storage charging/discharging/SOC is modeled chronologically with explicit power/energy limits, efficiencies, availability and terminal policy. Storage reserve provision is not modeled in this increment.",
            "Convex piecewise generation-cost curves are supported. Piecewise fuel-input/heat-rate curves are not yet converted automatically and remain a separate validated-data path.",
            (
                "Transmission-constrained UC uses a connected lossless linear DC "
                "active-power model over GridLine branches with explicit MW limits "
                "and one angle-reference bus. Resistance losses, reactive power, "
                "voltage magnitudes, transformers, contingency/N-1 and AC security "
                "are outside this UC formulation and remain pandapower-study scope."
                if dc_network is not None
                else
                "No transmission network constraint is modeled in this run."
            ),
            "No hydro energy budget, fuel-network balance, emissions or stochastic commitment is modeled.",
            "No explicit over-generation/spillage variable is present; forced minimum-load surplus can make a case infeasible.",
            "Startup/shutdown transitions may use full available-capacity transition allowance in addition to normal ramp limits; detailed startup/shutdown trajectories are outside scope.",
        ],
    )
