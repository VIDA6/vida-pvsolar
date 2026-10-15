"""Dedicated TESPy vapor-compression cycle runtime."""
from __future__ import annotations

import importlib
import importlib.metadata

from .tespy import ThermalSolverError, _finite_or_none, tespy_dependency_available
from ..platform.thermal import (
    VaporCompressionCycleRequest,
    VaporCompressionCycleResult,
    VaporCompressionStateResult,
)


def run_tespy_vapor_compression_cycle(
    request: VaporCompressionCycleRequest,
) -> VaporCompressionCycleResult:
    if not tespy_dependency_available():
        raise RuntimeError("TESPY_DEPENDENCY_UNAVAILABLE")

    network_module = importlib.import_module("tespy.networks")
    components_module = importlib.import_module("tespy.components")
    connections_module = importlib.import_module("tespy.connections")

    Network = getattr(network_module, "Network")
    CycleCloser = getattr(components_module, "CycleCloser")
    Compressor = getattr(components_module, "Compressor")
    Valve = getattr(components_module, "Valve")
    SimpleHeatExchanger = getattr(components_module, "SimpleHeatExchanger")
    Connection = getattr(connections_module, "Connection")

    network = Network(iterinfo=False)
    network.units.set_defaults(
        pressure="bar",
        pressure_difference="bar",
        temperature="K",
        enthalpy="kJ/kg",
        entropy="kJ/kg/K",
        mass_flow="kg/s",
        power="W",
        heat="W",
    )

    cycle_closer = CycleCloser("cycle_closer")
    compressor = Compressor("compressor")
    condenser = SimpleHeatExchanger("condenser")
    valve = Valve("expansion_valve")
    evaporator = SimpleHeatExchanger("evaporator")

    state_1 = Connection(cycle_closer, "out1", compressor, "in1", label="1_evaporator_outlet")
    state_2 = Connection(compressor, "out1", condenser, "in1", label="2_compressor_outlet")
    state_3 = Connection(condenser, "out1", valve, "in1", label="3_condenser_outlet")
    state_4 = Connection(valve, "out1", evaporator, "in1", label="4_valve_outlet")
    state_5 = Connection(evaporator, "out1", cycle_closer, "in1", label="5_cycle_closure")
    network.add_conns(state_1, state_2, state_3, state_4, state_5)

    compressor.set_attr(eta_s=float(request.compressor_isentropic_efficiency))
    condenser.set_attr(pr=float(request.condenser_pressure_ratio))
    evaporator.set_attr(pr=float(request.evaporator_pressure_ratio))

    state_1.set_attr(
        fluid={request.working_fluid: 1},
        m=float(request.mass_flow_kg_s),
        p=float(request.evaporating_pressure_bar),
        x=1,
    )
    state_3.set_attr(
        p=float(request.condensing_pressure_bar),
        x=0,
    )

    try:
        network.solve("design")
    except Exception as exc:
        raise ThermalSolverError(
            "TESPY_VAPOR_COMPRESSION_SOLVER_FAILED",
            f"{exc.__class__.__name__}: {exc}",
        ) from exc

    if not bool(network.converged):
        raise ThermalSolverError(
            "TESPY_VAPOR_COMPRESSION_NON_CONVERGED",
            "TESPy did not converge for the supplied vapor-compression cycle",
        )

    compressor_power_w = float(compressor.P.val)
    condenser_heat_w = float(condenser.Q.val)
    evaporator_heat_w = float(evaporator.Q.val)

    if compressor_power_w <= 0:
        raise ThermalSolverError(
            "INVALID_COMPRESSOR_POWER_SIGN",
            f"compressor power must be positive; solved {compressor_power_w} W",
        )
    if condenser_heat_w >= 0:
        raise ThermalSolverError(
            "INVALID_CONDENSER_HEAT_SIGN",
            f"condenser heat must leave working fluid; solved {condenser_heat_w} W",
        )
    if evaporator_heat_w <= 0:
        raise ThermalSolverError(
            "INVALID_EVAPORATOR_HEAT_SIGN",
            f"evaporator heat must enter working fluid; solved {evaporator_heat_w} W",
        )

    condenser_output_w = -condenser_heat_w
    evaporator_input_w = evaporator_heat_w
    heating_cop = condenser_output_w / compressor_power_w
    cooling_cop = evaporator_input_w / compressor_power_w
    balance_residual = compressor_power_w + condenser_heat_w + evaporator_heat_w

    states = []
    for state_id, connection in (
        ("1_evaporator_outlet", state_1),
        ("2_compressor_outlet", state_2),
        ("3_condenser_outlet", state_3),
        ("4_valve_outlet", state_4),
        ("5_cycle_closure", state_5),
    ):
        states.append(
            VaporCompressionStateResult(
                state_id=state_id,
                pressure_bar=float(connection.p.val),
                temperature_k=float(connection.T.val),
                enthalpy_kj_per_kg=float(connection.h.val),
                entropy_kj_per_kg_k=_finite_or_none(connection.s.val),
                quality=_finite_or_none(connection.x.val),
            )
        )

    tolerance_w = 1e-6 * max(
        1.0,
        abs(compressor_power_w),
        abs(condenser_heat_w),
        abs(evaporator_heat_w),
    )
    warnings: list[str] = []
    if abs(balance_residual) > tolerance_w:
        warnings.append("VAPOR_COMPRESSION_ENERGY_BALANCE_RESIDUAL_EXCEEDS_TOLERANCE")

    return VaporCompressionCycleResult(
        study_id=request.study_id,
        solver="TESPy",
        solver_version=importlib.metadata.version("tespy"),
        working_fluid=request.working_fluid,
        mass_flow_kg_s=request.mass_flow_kg_s,
        compressor_power_w=compressor_power_w,
        condenser_heat_rejection_w=condenser_output_w,
        evaporator_heat_absorption_w=evaporator_input_w,
        heating_cop=heating_cop,
        cooling_cop=cooling_cop,
        energy_balance_residual_w=balance_residual,
        states=states,
        source=request.source,
        warnings=warnings,
        limitations=[
            "Validated screening cycle uses one pure working fluid, one compressor, two single-stream heat exchangers, one expansion valve and one cycle closer.",
            "Evaporator outlet is saturated vapor and condenser outlet is saturated liquid.",
            "Heating COP is condenser heat rejection divided by compressor input; cooling COP is evaporator heat absorption divided by compressor input.",
            "No secondary heat-source/sink loops, compressor performance map, part-load/offdesign, or equipment sizing is inferred.",
            "Generic ThermalComponent HEAT_PUMP and CHILLER remain non-executable; this dedicated cycle contract is the validated runtime boundary.",
        ],
    )
