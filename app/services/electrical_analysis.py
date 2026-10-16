"""Small deterministic electrical calculations with explicit assumptions."""
from __future__ import annotations

import math

from ..platform.foundations import Topology
from ..platform.electrical_analysis import (
    ElectricalSchedule,
    ElectricalScheduleRow,
    ProtectionBoundaryRequest,
    ProtectionBoundaryResult,
    VoltageDropRequest,
    VoltageDropResult,
)


def calculate_voltage_drop(data: VoltageDropRequest) -> VoltageDropResult:
    """Calculate feeder voltage drop/rise from explicit R/X/current/PF inputs.

    SINGLE_PHASE:
        dV = 2 I L (R cos(phi) + s X sin(phi))

    THREE_PHASE:
        dV = sqrt(3) I L (R cos(phi) + s X sin(phi))

    L is one-way route length in km. s=+1 for lagging and -1 for leading.
    Positive dV means drop; negative dV means voltage rise.
    """
    length_km = data.length_m / 1000.0
    sin_phi = math.sqrt(max(0.0, 1.0 - data.power_factor**2))
    reactive_sign = 1.0 if data.reactive_mode == "LAGGING" else -1.0
    phase_factor = 2.0 if data.phase_system == "SINGLE_PHASE" else math.sqrt(3.0)

    r_component = (
        phase_factor
        * data.current_a
        * length_km
        * data.resistance_ohm_per_km
        * data.power_factor
    )
    x_component = (
        phase_factor
        * data.current_a
        * length_km
        * data.reactance_ohm_per_km
        * sin_phi
        * reactive_sign
    )
    voltage_change = r_component + x_component
    percent = 100.0 * voltage_change / data.nominal_voltage_v
    receiving = data.nominal_voltage_v - voltage_change

    warnings: list[str] = []
    if voltage_change < 0:
        warnings.append(
            "Calculated voltage change is negative (voltage rise) for the supplied R/X/PF mode."
        )

    return VoltageDropResult(
        calculation_id=data.calculation_id,
        phase_system=data.phase_system,
        voltage_change_v=voltage_change,
        voltage_change_percent=percent,
        receiving_voltage_v=receiving,
        resistance_component_v=r_component,
        reactance_component_v=x_component,
        formula=(
            "2*I*L_km*(R*cosphi+s*X*sinphi)"
            if data.phase_system == "SINGLE_PHASE"
            else "sqrt(3)*I*L_km*(R*cosphi+s*X*sinphi)"
        ),
        units={
            "nominal_voltage": "V",
            "current": "A",
            "length": "m input / km in equation",
            "resistance": "ohm/km",
            "reactance": "ohm/km",
            "voltage_change": "V",
            "voltage_change_percent": "%",
        },
        assumptions=[
            "Balanced steady-state phasor approximation for THREE_PHASE.",
            "Length is one-way route length.",
            "R and X are caller-supplied effective conductor parameters at the intended design condition.",
            "No temperature correction, grouping factor, harmonic effect, neutral effect, code limit or protection rule is invented.",
            "Positive voltage_change_v denotes drop; negative denotes rise.",
        ],
        warnings=warnings,
        source_reference_ids=list(data.source_reference_ids),
    )


def assess_protection_boundary(
    data: ProtectionBoundaryRequest,
) -> ProtectionBoundaryResult:
    """Report only supplied protection information; never invent a device or PASS."""
    if not data.protection_device_ids:
        return ProtectionBoundaryResult(
            assessment_id=data.assessment_id,
            status="NOT_CHECKED",
            protected_element_ids=list(data.protected_element_ids),
            protection_device_ids=[],
            fault_duty_ka=data.fault_duty_ka,
            warnings=[
                "PROTECTION_DEVICE_NOT_SUPPLIED",
                "PROTECTION_STATUS_NOT_CHECKED",
            ],
            limitations=[
                "No breaker, fuse, relay, SPD, RCD or other protection device is inferred.",
                "No breaking-capacity, selectivity, coordination or code-compliance result is available.",
            ],
            source_reference_ids=list(data.source_reference_ids),
        )

    return ProtectionBoundaryResult(
        assessment_id=data.assessment_id,
        status="INPUT_PRESENT_NOT_VALIDATED",
        protected_element_ids=list(data.protected_element_ids),
        protection_device_ids=list(data.protection_device_ids),
        fault_duty_ka=data.fault_duty_ka,
        warnings=["PROTECTION_INPUT_PRESENT_VALIDATION_NOT_IMPLEMENTED"],
        limitations=[
            "Presence of protection input is not equivalent to suitability or coordination.",
            "Breaking-capacity and coordination checks require explicit device ratings/curves and fault-duty data.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def build_electrical_schedule(topology: Topology) -> ElectricalSchedule:
    """Create a deterministic schedule from canonical topology without inferring fields."""
    rows: list[ElectricalScheduleRow] = []
    for component in sorted(topology.components, key=lambda item: item.instance_id):
        missing: list[str] = []
        if component.catalog_id is None:
            missing.append("catalog_id")
        if component.kind == "CABLE" and component.length_m is None:
            missing.append("length_m")
        if component.kind in {"INVERTER", "PCS", "TRANSFORMER", "LOAD", "MODULE"} and component.power_kw is None:
            missing.append("power_kw")
        if component.kind in {"STRING", "MPPT", "INVERTER", "PCS", "BATTERY", "LV_BOARD", "MV_BOARD", "GRID"} and component.voltage_v is None:
            missing.append("voltage_v")

        rows.append(
            ElectricalScheduleRow(
                instance_id=component.instance_id,
                kind=component.kind,
                quantity=component.quantity,
                catalog_id=component.catalog_id,
                catalog_revision=component.catalog_revision,
                voltage_v=component.voltage_v,
                power_kw=component.power_kw,
                length_m=component.length_m,
                status="NOT_CHECKED" if missing else "EXPLICIT_INPUT",
                limitations=[
                    f"Missing explicit field: {name}"
                    for name in missing
                ],
            )
        )

    return ElectricalSchedule(
        rows=rows,
        limitations=[
            "Schedule is a deterministic projection of canonical Topology only.",
            "No conductor size, ampacity, protection rating, fault duty, manufacturer data, code rule or design approval is inferred.",
        ],
    )
