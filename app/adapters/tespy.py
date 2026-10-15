"""TESPy 0.11.2 execution adapter for Vida thermal-network models.

Vida keeps the solver-neutral thermal model. Only the explicitly validated
single-stream runtime subset is mapped to TESPy in this revision.
"""
from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import math
from typing import Any, Literal

from pydantic import Field

from ..platform.models import Model
from ..platform.thermal import (
    ThermalConnectionResult,
    ThermalNetworkStudyRequest,
    ThermalNetworkStudyResult,
)


class ThermalSolverError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


class TESPyPayload(Model):
    adapter: Literal["tespy"] = "tespy"
    adapter_version: Literal["runtime_v1"] = "runtime_v1"
    source_license: Literal["MIT"] = "MIT"
    executable: bool = True
    component_records: list[dict[str, Any]]
    connection_records: list[dict[str, Any]]
    run_options: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def tespy_dependency_available() -> bool:
    return importlib.util.find_spec("tespy") is not None


def build_tespy_payload(request: ThermalNetworkStudyRequest) -> TESPyPayload:
    warnings: list[str] = []
    if not tespy_dependency_available():
        warnings.append("TESPY_DEPENDENCY_UNAVAILABLE")
    return TESPyPayload(
        component_records=[
            {
                "component_id": component.component_id,
                "kind": component.kind,
                "parameters": dict(component.parameters),
            }
            for component in request.network.components
        ],
        connection_records=[
            {
                "connection_id": conn.connection_id,
                "from_component": conn.from_component,
                "from_port": conn.from_port,
                "to_component": conn.to_component,
                "to_port": conn.to_port,
                "fluid": conn.fluid,
                "mass_flow_kg_s": conn.mass_flow_kg_s,
                "temperature_k": conn.temperature_k,
                "pressure_bar": conn.pressure_bar,
                "enthalpy_kj_per_kg": conn.enthalpy_kj_per_kg,
            }
            for conn in request.network.connections
        ],
        run_options={"mode": request.mode.lower()},
        warnings=warnings,
        limitations=[
            "Validated runtime subset: Source, Sink, Pump, Compressor, Turbine, explicit "
            "single-stream SimpleHeatExchanger and explicit SIMPLE_HEATER/BOILER.",
            "OFFDESIGN execution is not validated in this revision.",
            "Vida component kinds not in the validated subset remain non-executable.",
            "No equipment performance correlation, efficiency, pressure ratio or heat "
            "duty is invented from missing component data.",
            "TESPy owns thermophysical property evaluation during network solution; "
            "CoolProp direct calls are used only for independent validation.",
            "Advanced exergy is not inferred from a thermal solve.",
        ],
    )


def _finite_or_none(value):
    try:
        x = float(value)
    except Exception:
        return None
    return x if math.isfinite(x) else None


def _required_fraction(parameters: dict[str, Any], name: str, component_id: str) -> float:
    value = parameters.get(name)
    if value is None:
        raise ThermalSolverError(
            "MISSING_COMPONENT_PARAMETER",
            f"{component_id} requires {name}",
        )
    value = float(value)
    if not 0 < value <= 1:
        raise ThermalSolverError(
            "INVALID_COMPONENT_PARAMETER",
            f"{component_id}.{name} must be in (0, 1]",
        )
    return value


def _optional_positive(parameters: dict[str, Any], name: str, component_id: str):
    value = parameters.get(name)
    if value is None:
        return None
    value = float(value)
    if value <= 0:
        raise ThermalSolverError(
            "INVALID_COMPONENT_PARAMETER",
            f"{component_id}.{name} must be > 0",
        )
    return value


def _failure_result(
    request: ThermalNetworkStudyRequest,
    status: str,
    warning: str,
    solver_version: str | None = None,
) -> ThermalNetworkStudyResult:
    return ThermalNetworkStudyResult(
        study_id=request.study_id,
        solver="TESPy",
        solver_version=solver_version,
        status=status,
        converged=False,
        connections=[],
        component_results={},
        source=request.network.source,
        warnings=[warning],
        limitations=[
            "No partial TESPy result is returned for an unsupported, non-converged "
            "or failed network.",
        ],
    )


def _build_runtime(request: ThermalNetworkStudyRequest):
    components_module = importlib.import_module("tespy.components")
    connections_module = importlib.import_module("tespy.connections")
    networks_module = importlib.import_module("tespy.networks")

    Source = getattr(components_module, "Source")
    Sink = getattr(components_module, "Sink")
    Pump = getattr(components_module, "Pump")
    Compressor = getattr(components_module, "Compressor")
    Turbine = getattr(components_module, "Turbine")
    SimpleHeatExchanger = getattr(components_module, "SimpleHeatExchanger")
    Connection = getattr(connections_module, "Connection")
    Network = getattr(networks_module, "Network")

    kinds = {c.component_id: c.kind for c in request.network.components}
    supported = {"SOURCE", "SINK", "PUMP", "COMPRESSOR", "TURBINE", "HEAT_EXCHANGER", "BOILER"}
    unsupported = sorted(
        f"{c.component_id}:{c.kind}"
        for c in request.network.components
        if c.kind not in supported
    )
    if unsupported:
        raise ThermalSolverError(
            "UNSUPPORTED_COMPONENT_KIND",
            ",".join(unsupported),
        )

    fluids = {c.fluid for c in request.network.connections}
    if len(fluids) != 1:
        raise ThermalSolverError(
            "MULTI_FLUID_RUNTIME_NOT_VALIDATED",
            ",".join(sorted(fluids)),
        )

    nw = Network(iterinfo=False)
    nw.units.set_defaults(
        pressure="bar",
        pressure_difference="bar",
        temperature="K",
        enthalpy="kJ/kg",
        entropy="kJ/kg/K",
        mass_flow="kg/s",
        power="W",
        heat="W",
    )

    runtime_components: dict[str, Any] = {}
    for component in request.network.components:
        params = dict(component.parameters)
        if component.kind == "SOURCE":
            obj = Source(component.component_id)
        elif component.kind == "SINK":
            obj = Sink(component.component_id)
        elif component.kind == "PUMP":
            obj = Pump(component.component_id)
            attrs: dict[str, Any] = {
                "eta_s": _required_fraction(
                    params, "efficiency", component.component_id
                )
            }
            pr = _optional_positive(
                params, "pressure_ratio", component.component_id
            )
            if pr is not None:
                if pr < 1:
                    raise ThermalSolverError(
                        "INVALID_COMPONENT_PARAMETER",
                        f"{component.component_id}.pressure_ratio must be >= 1",
                    )
                attrs["pr"] = pr
            obj.set_attr(**attrs)
        elif component.kind == "COMPRESSOR":
            obj = Compressor(component.component_id)
            attrs = {
                "eta_s": _required_fraction(
                    params, "efficiency", component.component_id
                )
            }
            pr = _optional_positive(
                params, "pressure_ratio", component.component_id
            )
            if pr is not None:
                if pr < 1:
                    raise ThermalSolverError(
                        "INVALID_COMPONENT_PARAMETER",
                        f"{component.component_id}.pressure_ratio must be >= 1",
                    )
                attrs["pr"] = pr
            obj.set_attr(**attrs)
        elif component.kind == "TURBINE":
            obj = Turbine(component.component_id)
            attrs = {
                "eta_s": _required_fraction(
                    params, "efficiency", component.component_id
                )
            }
            pr = _optional_positive(
                params, "pressure_ratio", component.component_id
            )
            if pr is not None:
                if pr > 1:
                    raise ThermalSolverError(
                        "INVALID_COMPONENT_PARAMETER",
                        f"{component.component_id}.pressure_ratio must be <= 1",
                    )
                attrs["pr"] = pr
            obj.set_attr(**attrs)
        elif component.kind == "BOILER":
            model = str(
                params.get("tespy_model", params.get("model", ""))
            ).strip().upper()
            if model not in {"SIMPLE_HEATER", "SIMPLE_BOILER"}:
                raise ThermalSolverError(
                    "BOILER_MODEL_REQUIRED",
                    f"{component.component_id} must explicitly declare "
                    "tespy_model=SIMPLE_HEATER or SIMPLE_BOILER",
                )
            obj = SimpleHeatExchanger(component.component_id)
            attrs = {}
            pr = _optional_positive(
                params, "pressure_ratio", component.component_id
            )
            if pr is not None:
                if pr > 1:
                    raise ThermalSolverError(
                        "INVALID_COMPONENT_PARAMETER",
                        f"{component.component_id}.pressure_ratio must be <= 1",
                    )
                attrs["pr"] = pr
            if params.get("heat_duty_w") is not None:
                heat = float(params["heat_duty_w"])
                if heat <= 0:
                    raise ThermalSolverError(
                        "INVALID_COMPONENT_PARAMETER",
                        f"{component.component_id}.heat_duty_w must be > 0 for BOILER",
                    )
                attrs["Q"] = heat
            if attrs:
                obj.set_attr(**attrs)
        else:
            model = str(
                params.get("tespy_model", params.get("model", ""))
            ).strip().upper()
            if model not in {"SIMPLE", "SIMPLE_SINGLE_STREAM", "SIMPLEHEATEXCHANGER"}:
                raise ThermalSolverError(
                    "HEAT_EXCHANGER_MODEL_REQUIRED",
                    f"{component.component_id} must explicitly declare "
                    "tespy_model=SIMPLE_SINGLE_STREAM",
                )
            obj = SimpleHeatExchanger(component.component_id)
            attrs = {}
            pr = _optional_positive(
                params, "pressure_ratio", component.component_id
            )
            if pr is not None:
                attrs["pr"] = pr
            if params.get("heat_duty_w") is not None:
                attrs["Q"] = float(params["heat_duty_w"])
            if not attrs:
                # Outlet connection state may still close the model. This is allowed,
                # but no implicit pressure ratio or duty is inserted.
                pass
            else:
                obj.set_attr(**attrs)

        runtime_components[component.component_id] = obj

    runtime_connections: dict[str, Any] = {}
    source_fluid_set = False
    for conn in request.network.connections:
        specified_state = sum(
            value is not None
            for value in (
                conn.temperature_k,
                conn.pressure_bar,
                conn.enthalpy_kj_per_kg,
            )
        )
        if specified_state > 2:
            raise ThermalSolverError(
                "OVERDETERMINED_CONNECTION_STATE",
                f"{conn.connection_id} supplies T, p and h simultaneously",
            )
        c = Connection(
            runtime_components[conn.from_component],
            conn.from_port,
            runtime_components[conn.to_component],
            conn.to_port,
            label=conn.connection_id,
        )
        attrs: dict[str, Any] = {}
        if kinds[conn.from_component] == "SOURCE":
            attrs["fluid"] = {conn.fluid: 1}
            source_fluid_set = True
        if conn.mass_flow_kg_s is not None:
            attrs["m"] = float(conn.mass_flow_kg_s)
        if conn.temperature_k is not None:
            attrs["T"] = float(conn.temperature_k)
        if conn.pressure_bar is not None:
            attrs["p"] = float(conn.pressure_bar)
        if conn.enthalpy_kj_per_kg is not None:
            attrs["h"] = float(conn.enthalpy_kj_per_kg)
        if attrs:
            c.set_attr(**attrs)
        runtime_connections[conn.connection_id] = c

    if not source_fluid_set:
        raise ThermalSolverError(
            "SOURCE_FLUID_BOUNDARY_REQUIRED",
            "validated TESPy runtime requires a fluid boundary from a SOURCE",
        )

    nw.add_conns(*runtime_connections.values())
    return nw, runtime_components, runtime_connections, kinds


def run_tespy_network(
    request: ThermalNetworkStudyRequest,
) -> ThermalNetworkStudyResult:
    if not tespy_dependency_available():
        raise RuntimeError("TESPY_DEPENDENCY_UNAVAILABLE")

    solver_version = importlib.metadata.version("TESPy")
    if request.mode != "DESIGN":
        return _failure_result(
            request,
            "MODE_NOT_VALIDATED",
            f"TESPY_MODE_NOT_VALIDATED:{request.mode}",
            solver_version,
        )

    try:
        nw, components, connections, kinds = _build_runtime(request)
    except ThermalSolverError as exc:
        if exc.code == "UNSUPPORTED_COMPONENT_KIND":
            return _failure_result(
                request,
                "UNSUPPORTED_COMPONENT",
                str(exc),
                solver_version,
            )
        raise

    try:
        nw.solve("design")
    except Exception as exc:
        return _failure_result(
            request,
            "SOLVER_FAILED",
            f"TESPY_SOLVER_FAILED:{exc.__class__.__name__}:{exc}",
            solver_version,
        )

    if not bool(getattr(nw, "converged", False)):
        return _failure_result(
            request,
            "NON_CONVERGED",
            "TESPY_NON_CONVERGED",
            solver_version,
        )

    conn_results: list[ThermalConnectionResult] = []
    for conn_id, conn in connections.items():
        conn_results.append(
            ThermalConnectionResult(
                connection_id=conn_id,
                mass_flow_kg_s=_finite_or_none(conn.m.val),
                temperature_k=_finite_or_none(conn.T.val),
                pressure_bar=_finite_or_none(conn.p.val),
                enthalpy_kj_per_kg=_finite_or_none(conn.h.val),
                entropy_kj_per_kg_k=_finite_or_none(conn.s.val),
            )
        )

    incoming: dict[str, list[Any]] = {x: [] for x in components}
    outgoing: dict[str, list[Any]] = {x: [] for x in components}
    for spec in request.network.connections:
        outgoing[spec.from_component].append(connections[spec.connection_id])
        incoming[spec.to_component].append(connections[spec.connection_id])

    component_results: dict[str, dict[str, float | str | bool | None]] = {}
    mass_residuals: list[float] = []
    energy_residuals: list[float] = []

    for component_id, component in components.items():
        kind = kinds[component_id]
        row: dict[str, float | str | bool | None] = {"kind": kind}
        if kind in {"PUMP", "COMPRESSOR", "TURBINE", "HEAT_EXCHANGER", "BOILER"}:
            ins = incoming[component_id]
            outs = outgoing[component_id]
            if len(ins) != 1 or len(outs) != 1:
                raise ThermalSolverError(
                    "VALIDATED_COMPONENT_PORT_COUNT",
                    f"{component_id} requires exactly one inlet and one outlet",
                )
            cin, cout = ins[0], outs[0]
            m_in = float(cin.m.val)
            m_out = float(cout.m.val)
            h_in = float(cin.h.val)
            h_out = float(cout.h.val)
            mass_residual = m_in - m_out
            row["mass_balance_residual_kg_s"] = mass_residual
            mass_residuals.append(abs(mass_residual))

            if kind in {"PUMP", "COMPRESSOR", "TURBINE"}:
                power = float(component.P.val)
                energy_residual = power - m_in * (h_out - h_in) * 1000.0
                row["power_w"] = power
                if kind == "TURBINE":
                    row["power_output_w"] = max(0.0, -power)
                row["efficiency"] = _finite_or_none(component.eta_s.val)
                row["pressure_ratio"] = _finite_or_none(component.pr.val)
            else:
                heat = float(component.Q.val)
                if kind == "BOILER" and heat <= 0:
                    raise ThermalSolverError(
                        "BOILER_HEAT_DUTY_NOT_POSITIVE",
                        f"{component_id} solved heat duty {heat} W",
                    )
                energy_residual = heat - m_in * (h_out - h_in) * 1000.0
                row["heat_duty_w"] = heat
                row["pressure_ratio"] = _finite_or_none(component.pr.val)

            row["energy_balance_residual_w"] = energy_residual
            energy_residuals.append(abs(energy_residual))

        component_results[component_id] = row

    return ThermalNetworkStudyResult(
        study_id=request.study_id,
        solver="TESPy",
        solver_version=solver_version,
        status="CONVERGED",
        converged=True,
        connections=conn_results,
        component_results=component_results,
        max_component_mass_balance_residual_kg_s=(
            max(mass_residuals) if mass_residuals else 0.0
        ),
        max_component_energy_balance_residual_w=(
            max(energy_residuals) if energy_residuals else 0.0
        ),
        source=request.network.source,
        warnings=[],
        limitations=build_tespy_payload(request).limitations,
    )
