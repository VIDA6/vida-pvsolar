"""pandapower execution adapter for Vida solver-neutral grid models."""
from __future__ import annotations

import importlib
import importlib.util
import math
from typing import Any, Literal

from pydantic import Field

from ..platform.grid import (
    BranchPowerFlowResult,
    BusPowerFlowResult,
    GridNetwork,
    PowerFlowRequest,
    PowerFlowResult,
)
from ..platform.models import Model


class GridSolverError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


class PandapowerPayload(Model):
    adapter: Literal["pandapower"] = "pandapower"
    adapter_version: Literal["runtime_v1"] = "runtime_v1"
    source_license: Literal["BSD-3-Clause"] = "BSD-3-Clause"
    executable: bool = True
    frequency_hz: float
    bus_records: list[dict[str, Any]]
    line_records: list[dict[str, Any]]
    transformer_records: list[dict[str, Any]]
    load_records: list[dict[str, Any]]
    generator_records: list[dict[str, Any]]
    storage_records: list[dict[str, Any]]
    external_grid_records: list[dict[str, Any]]
    run_options: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def pandapower_dependency_available() -> bool:
    return importlib.util.find_spec("pandapower") is not None


def build_pandapower_payload(request: PowerFlowRequest) -> PandapowerPayload:
    network = request.network
    method_map = {"AC_NR": "nr", "AC_BFSW": "bfsw", "DC": "dc"}
    return PandapowerPayload(
        frequency_hz=float(network.frequency_hz),
        bus_records=[
            {
                "bus_id": b.bus_id,
                "vn_kv": float(b.nominal_voltage_kv),
                "min_vm_pu": float(b.min_vm_pu),
                "max_vm_pu": float(b.max_vm_pu),
                "zone": b.zone,
            }
            for b in network.buses
        ],
        line_records=[
            {
                "line_id": x.line_id,
                "from_bus": x.from_bus,
                "to_bus": x.to_bus,
                "length_km": float(x.length_km),
                "r_ohm_per_km": float(x.r_ohm_per_km),
                "x_ohm_per_km": float(x.x_ohm_per_km),
                "c_nf_per_km": float(x.c_nf_per_km),
                "max_i_ka": float(x.max_current_ka),
                "max_loading_percent": float(x.max_loading_percent),
                "in_service": x.in_service,
            }
            for x in network.lines
        ],
        transformer_records=[
            {
                "transformer_id": x.transformer_id,
                "hv_bus": x.hv_bus,
                "lv_bus": x.lv_bus,
                "sn_mva": float(x.rated_power_mva),
                "vn_hv_kv": float(x.hv_voltage_kv),
                "vn_lv_kv": float(x.lv_voltage_kv),
                "vk_percent": float(x.short_circuit_voltage_percent),
                "vkr_percent": float(x.copper_loss_voltage_percent),
                "pfe_kw": float(x.iron_loss_kw),
                "i0_percent": float(x.no_load_current_percent),
                "shift_degree": float(x.phase_shift_degree),
                "max_loading_percent": float(x.max_loading_percent),
                "in_service": x.in_service,
            }
            for x in network.transformers
        ],
        load_records=[
            {
                "load_id": x.load_id,
                "bus_id": x.bus_id,
                "p_mw": float(x.p_mw),
                "q_mvar": float(x.q_mvar),
                "controllable": x.controllable,
            }
            for x in network.loads
        ],
        generator_records=[
            {
                "generator_id": x.generator_id,
                "bus_id": x.bus_id,
                "kind": x.kind,
                "p_mw": float(x.p_mw),
                "q_mvar": float(x.q_mvar),
                "vm_pu": None if x.voltage_setpoint_pu is None else float(x.voltage_setpoint_pu),
                "min_p_mw": x.min_p_mw,
                "max_p_mw": x.max_p_mw,
                "min_q_mvar": x.min_q_mvar,
                "max_q_mvar": x.max_q_mvar,
                "controllable": x.controllable,
            }
            for x in network.generators
        ],
        storage_records=[
            {
                "storage_id": x.storage_id,
                "bus_id": x.bus_id,
                "p_mw": float(x.p_mw),
                "max_e_mwh": float(x.energy_capacity_mwh),
                "soc_percent": None if x.soc_fraction is None else float(x.soc_fraction) * 100.0,
                "q_mvar": float(x.q_mvar),
                "min_p_mw": x.min_p_mw,
                "max_p_mw": x.max_p_mw,
                "min_q_mvar": x.min_q_mvar,
                "max_q_mvar": x.max_q_mvar,
                "controllable": x.controllable,
                "power_sign_convention": x.power_sign_convention,
            }
            for x in network.storage
        ],
        external_grid_records=[
            {
                "external_grid_id": x.external_grid_id,
                "bus_id": x.bus_id,
                "vm_pu": float(x.voltage_pu),
                "va_degree": float(x.angle_deg),
            }
            for x in network.external_grids
        ],
        run_options={
            "method": request.method,
            "pandapower_algorithm": method_map[request.method],
            "calculate_voltage_angles": request.calculate_voltage_angles,
            "check_connectivity": request.check_connectivity,
        },
        limitations=[
            "Steady-state balanced power flow only.",
            "No short-circuit, protection, harmonic or dynamic-stability claim is made.",
            "Lines/transformers use explicit electrical parameters; no standard-type name is assumed.",
            "Storage positive p_mw means charging/consumption at the bus.",
            "SimBench remains a validation dataset and is not the Vida domain model.",
        ],
    )


def _kw_if(value):
    return {} if value is None else value


def _build_network(request: PowerFlowRequest):
    pp = importlib.import_module("pandapower")
    net = pp.create_empty_network(
        name=request.network.network_id,
        f_hz=float(request.network.frequency_hz),
        sn_mva=1.0,
    )
    bus_map: dict[str, int] = {}
    bus_voltage: dict[str, float] = {}
    for b in request.network.buses:
        idx = pp.create_bus(
            net,
            vn_kv=float(b.nominal_voltage_kv),
            name=b.bus_id,
            zone=b.zone,
            min_vm_pu=float(b.min_vm_pu),
            max_vm_pu=float(b.max_vm_pu),
        )
        bus_map[b.bus_id] = int(idx)
        bus_voltage[b.bus_id] = float(b.nominal_voltage_kv)

    line_map: dict[str, int] = {}
    for x in request.network.lines:
        v1, v2 = bus_voltage[x.from_bus], bus_voltage[x.to_bus]
        if abs(v1 - v2) > max(1e-9, 1e-6 * max(v1, v2)):
            raise GridSolverError(
                "INVALID_LINE_VOLTAGE_LEVEL",
                f"line {x.line_id} connects {v1} kV to {v2} kV; use a transformer for voltage conversion",
            )
        line_map[x.line_id] = int(
            pp.create_line_from_parameters(
                net,
                bus_map[x.from_bus],
                bus_map[x.to_bus],
                length_km=float(x.length_km),
                r_ohm_per_km=float(x.r_ohm_per_km),
                x_ohm_per_km=float(x.x_ohm_per_km),
                c_nf_per_km=float(x.c_nf_per_km),
                max_i_ka=float(x.max_current_ka),
                name=x.line_id,
                in_service=x.in_service,
                max_loading_percent=float(x.max_loading_percent),
            )
        )

    trafo_map: dict[str, int] = {}
    for x in request.network.transformers:
        trafo_map[x.transformer_id] = int(
            pp.create_transformer_from_parameters(
                net,
                bus_map[x.hv_bus],
                bus_map[x.lv_bus],
                sn_mva=float(x.rated_power_mva),
                vn_hv_kv=float(x.hv_voltage_kv),
                vn_lv_kv=float(x.lv_voltage_kv),
                vkr_percent=float(x.copper_loss_voltage_percent),
                vk_percent=float(x.short_circuit_voltage_percent),
                pfe_kw=float(x.iron_loss_kw),
                i0_percent=float(x.no_load_current_percent),
                shift_degree=float(x.phase_shift_degree),
                name=x.transformer_id,
                in_service=x.in_service,
                max_loading_percent=float(x.max_loading_percent),
            )
        )

    for x in request.network.loads:
        pp.create_load(
            net,
            bus_map[x.bus_id],
            p_mw=float(x.p_mw),
            q_mvar=float(x.q_mvar),
            name=x.load_id,
            controllable=x.controllable,
        )

    for x in request.network.generators:
        common = {
            "name": x.generator_id,
            "min_p_mw": x.min_p_mw,
            "max_p_mw": x.max_p_mw,
            "min_q_mvar": x.min_q_mvar,
            "max_q_mvar": x.max_q_mvar,
            "controllable": x.controllable,
        }
        common = {k: v for k, v in common.items() if v is not None}
        if x.kind == "STATIC_GENERATOR":
            pp.create_sgen(
                net,
                bus_map[x.bus_id],
                p_mw=float(x.p_mw),
                q_mvar=float(x.q_mvar),
                **common,
            )
        else:
            if x.voltage_setpoint_pu is None:
                raise GridSolverError(
                    "GENERATOR_VOLTAGE_SETPOINT_REQUIRED",
                    f"generator {x.generator_id} requires voltage_setpoint_pu for PV-bus execution",
                )
            pp.create_gen(
                net,
                bus_map[x.bus_id],
                p_mw=float(x.p_mw),
                vm_pu=float(x.voltage_setpoint_pu),
                **common,
            )

    for x in request.network.storage:
        kwargs = {
            "name": x.storage_id,
            "q_mvar": float(x.q_mvar),
            "min_p_mw": x.min_p_mw,
            "max_p_mw": x.max_p_mw,
            "min_q_mvar": x.min_q_mvar,
            "max_q_mvar": x.max_q_mvar,
            "controllable": x.controllable,
        }
        if x.soc_fraction is not None:
            kwargs["soc_percent"] = float(x.soc_fraction) * 100.0
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        pp.create_storage(
            net,
            bus_map[x.bus_id],
            p_mw=float(x.p_mw),
            max_e_mwh=float(x.energy_capacity_mwh),
            **kwargs,
        )

    for x in request.network.external_grids:
        pp.create_ext_grid(
            net,
            bus_map[x.bus_id],
            vm_pu=float(x.voltage_pu),
            va_degree=float(x.angle_deg),
            name=x.external_grid_id,
        )
    return pp, net, bus_map, line_map, trafo_map


def _finite_or_none(value):
    try:
        result = float(value)
    except Exception:
        return None
    return result if math.isfinite(result) else None


def _sum_result(net, table: str, column: str) -> float:
    frame = getattr(net, table, None)
    if frame is None or column not in frame.columns or frame.empty:
        return 0.0
    values = [float(x) for x in frame[column].dropna().tolist()]
    return math.fsum(values)


def _failed_result(request, status, warning, solver_version):
    return PowerFlowResult(
        study_id=request.study_id,
        solver="pandapower",
        solver_version=solver_version,
        status=status,
        converged=False,
        buses=[],
        branches=[],
        source=request.network.source,
        warnings=[warning],
        limitations=["No partial solver results are returned when the study is not converged."],
    )


def run_pandapower_power_flow(request: PowerFlowRequest) -> PowerFlowResult:
    if not pandapower_dependency_available():
        raise RuntimeError("PANDAPOWER_DEPENDENCY_UNAVAILABLE")
    pp, net, bus_map, line_map, trafo_map = _build_network(request)
    solver_version = getattr(pp, "__version__", None)

    topology = importlib.import_module("pandapower.topology")
    unsupplied = set(topology.unsupplied_buses(net))
    if unsupplied:
        ids = sorted(
            bus_id for bus_id, idx in bus_map.items() if idx in unsupplied
        )
        return _failed_result(
            request,
            "INVALID_TOPOLOGY",
            "UNSUPPLIED_BUSES:" + ",".join(ids),
            solver_version,
        )

    try:
        if request.method == "DC":
            pp.rundcpp(
                net,
                check_connectivity=request.check_connectivity,
            )
        else:
            pp.runpp(
                net,
                algorithm="nr" if request.method == "AC_NR" else "bfsw",
                calculate_voltage_angles=request.calculate_voltage_angles,
                check_connectivity=request.check_connectivity,
                numba=False,
            )
    except Exception as exc:
        if exc.__class__.__name__ == "LoadflowNotConverged":
            return _failed_result(
                request,
                "NON_CONVERGED",
                "PANDAPOWER_NON_CONVERGED",
                solver_version,
            )
        raise GridSolverError("SOLVER_FAILED", str(exc)) from exc

    if not bool(getattr(net, "converged", False)):
        return _failed_result(
            request,
            "NON_CONVERGED",
            "PANDAPOWER_NON_CONVERGED",
            solver_version,
        )

    warnings: list[str] = []
    buses: list[BusPowerFlowResult] = []
    bus_by_id = {b.bus_id: b for b in request.network.buses}
    for bus_id, idx in bus_map.items():
        row = net.res_bus.loc[idx]
        b = bus_by_id[bus_id]
        vm = float(row.vm_pu)
        within = float(b.min_vm_pu) <= vm <= float(b.max_vm_pu)
        if not within:
            warnings.append(f"BUS_VOLTAGE_LIMIT_VIOLATION:{bus_id}")
        buses.append(
            BusPowerFlowResult(
                bus_id=bus_id,
                voltage_pu=vm,
                angle_deg=None if "va_degree" not in row else _finite_or_none(row.va_degree),
                p_mw=None if "p_mw" not in row else _finite_or_none(row.p_mw),
                q_mvar=None if "q_mvar" not in row else _finite_or_none(row.q_mvar),
                within_voltage_limits=within,
            )
        )

    branches: list[BranchPowerFlowResult] = []
    line_by_id = {x.line_id: x for x in request.network.lines}
    for element_id, idx in line_map.items():
        row = net.res_line.loc[idx]
        spec = line_by_id[element_id]
        loading = _finite_or_none(row.loading_percent)
        within = None if loading is None else loading <= float(spec.max_loading_percent)
        if within is False:
            warnings.append(f"BRANCH_LOADING_LIMIT_VIOLATION:{element_id}")
        branches.append(
            BranchPowerFlowResult(
                element_id=element_id,
                element_type="LINE",
                loading_percent=loading,
                p_from_mw=float(row.p_from_mw),
                p_to_mw=float(row.p_to_mw),
                q_from_mvar=_finite_or_none(row.q_from_mvar),
                q_to_mvar=_finite_or_none(row.q_to_mvar),
                active_loss_mw=_finite_or_none(row.pl_mw),
                reactive_loss_mvar=_finite_or_none(row.ql_mvar),
                within_loading_limit=within,
            )
        )

    trafo_by_id = {x.transformer_id: x for x in request.network.transformers}
    for element_id, idx in trafo_map.items():
        row = net.res_trafo.loc[idx]
        spec = trafo_by_id[element_id]
        loading = _finite_or_none(row.loading_percent)
        within = None if loading is None else loading <= float(spec.max_loading_percent)
        if within is False:
            warnings.append(f"BRANCH_LOADING_LIMIT_VIOLATION:{element_id}")
        branches.append(
            BranchPowerFlowResult(
                element_id=element_id,
                element_type="TRANSFORMER",
                loading_percent=loading,
                p_from_mw=float(row.p_hv_mw),
                p_to_mw=float(row.p_lv_mw),
                q_from_mvar=_finite_or_none(row.q_hv_mvar),
                q_to_mvar=_finite_or_none(row.q_lv_mvar),
                active_loss_mw=_finite_or_none(row.pl_mw),
                reactive_loss_mvar=_finite_or_none(row.ql_mvar),
                within_loading_limit=within,
            )
        )

    active_loss = _sum_result(net, "res_line", "pl_mw") + _sum_result(net, "res_trafo", "pl_mw")
    reactive_loss = _sum_result(net, "res_line", "ql_mvar") + _sum_result(net, "res_trafo", "ql_mvar")

    p_supply = (
        _sum_result(net, "res_ext_grid", "p_mw")
        + _sum_result(net, "res_gen", "p_mw")
        + _sum_result(net, "res_sgen", "p_mw")
    )
    q_supply = (
        _sum_result(net, "res_ext_grid", "q_mvar")
        + _sum_result(net, "res_gen", "q_mvar")
        + _sum_result(net, "res_sgen", "q_mvar")
    )
    p_demand = _sum_result(net, "res_load", "p_mw") + _sum_result(net, "res_storage", "p_mw")
    q_demand = _sum_result(net, "res_load", "q_mvar") + _sum_result(net, "res_storage", "q_mvar")

    p_residual = p_supply - p_demand - active_loss
    q_residual = q_supply - q_demand - reactive_loss
    iterations = None
    ppc = getattr(net, "_ppc", None)
    if isinstance(ppc, dict) and ppc.get("iterations") is not None:
        try:
            iterations = int(ppc["iterations"])
        except Exception:
            iterations = None

    return PowerFlowResult(
        study_id=request.study_id,
        solver="pandapower",
        solver_version=solver_version,
        status="CONVERGED",
        converged=True,
        iterations=iterations,
        buses=buses,
        branches=branches,
        total_active_loss_mw=active_loss,
        total_reactive_loss_mvar=reactive_loss,
        active_power_balance_residual_mw=p_residual,
        reactive_power_balance_residual_mvar=q_residual,
        source=request.network.source,
        warnings=warnings,
        limitations=[
            "Balanced steady-state AC/DC power flow only.",
            "Storage p_mw uses the Vida/pandapower positive-charging convention.",
            "No short-circuit, protection, harmonic, transient or dynamic-stability result is implied.",
        ],
    )
