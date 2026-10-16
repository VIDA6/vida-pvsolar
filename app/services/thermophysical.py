"""Controlled thermophysical-property service boundary."""
from __future__ import annotations

import importlib
import importlib.util
import math

from ..platform.thermal import (
    FluidPropertyRequest,
    FluidPropertyResult,
    PsychrometricStateRequest,
    PsychrometricStateResult,
)


_KEY_MAP = {
    "TEMPERATURE_K": "T",
    "PRESSURE_PA": "P",
    "ENTHALPY_J_PER_KG": "Hmass",
    "ENTROPY_J_PER_KG_K": "Smass",
    "DENSITY_KG_PER_M3": "Dmass",
    "SPECIFIC_HEAT_J_PER_KG_K": "Cpmass",
    "QUALITY": "Q",
}

_UNIT_MAP = {
    "TEMPERATURE_K": "K",
    "PRESSURE_PA": "Pa",
    "ENTHALPY_J_PER_KG": "J/kg",
    "ENTROPY_J_PER_KG_K": "J/(kg*K)",
    "DENSITY_KG_PER_M3": "kg/m^3",
    "SPECIFIC_HEAT_J_PER_KG_K": "J/(kg*K)",
    "QUALITY": "fraction",
}


class ThermophysicalPropertyError(ValueError):
    """Normalized scientific-runtime error."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


def coolprop_dependency_available() -> bool:
    return importlib.util.find_spec("CoolProp") is not None


def evaluate_fluid_properties(
    request: FluidPropertyRequest,
) -> FluidPropertyResult:
    if not coolprop_dependency_available():
        raise RuntimeError("COOLPROP_DEPENDENCY_UNAVAILABLE")

    coolprop = importlib.import_module("CoolProp")
    props_module = importlib.import_module("CoolProp.CoolProp")
    props_si = getattr(props_module, "PropsSI")
    phase_si = getattr(props_module, "PhaseSI")

    input_a = _KEY_MAP[request.input_a.key]
    input_b = _KEY_MAP[request.input_b.key]
    values: dict[str, float] = {}
    warnings: list[str] = []

    try:
        for output in request.outputs:
            value = float(
                props_si(
                    _KEY_MAP[output],
                    input_a,
                    float(request.input_a.value),
                    input_b,
                    float(request.input_b.value),
                    request.fluid,
                )
            )
            if not math.isfinite(value):
                raise ThermophysicalPropertyError(
                    "NON_FINITE_RESULT",
                    f"{output} returned {value!r}",
                )
            values[output] = value

        try:
            phase = str(
                phase_si(
                    input_a,
                    float(request.input_a.value),
                    input_b,
                    float(request.input_b.value),
                    request.fluid,
                )
            )
        except Exception:
            phase = None
            warnings.append("PHASE_METADATA_UNAVAILABLE")
    except ThermophysicalPropertyError:
        raise
    except Exception as exc:
        raise ThermophysicalPropertyError(
            "OUT_OF_DOMAIN_OR_UNSUPPORTED_STATE",
            str(exc),
        ) from exc

    return FluidPropertyResult(
        fluid=request.fluid,
        input_a=request.input_a,
        input_b=request.input_b,
        values=values,
        output_units={key: _UNIT_MAP[key] for key in request.outputs},
        phase=phase,
        reference_state_note=(
            "CoolProp default reference state is preserved; Vida does not "
            "modify fluid reference states. Absolute enthalpy/entropy depend "
            "on the fluid reference convention."
        ),
        solver="CoolProp",
        solver_version=getattr(coolprop, "__version__", None),
        warnings=warnings,
    )


def evaluate_psychrometric_state(
    request: PsychrometricStateRequest,
) -> PsychrometricStateResult:
    """Evaluate one humid-air state through CoolProp's HAPropsSI boundary."""

    if not coolprop_dependency_available():
        raise RuntimeError("COOLPROP_DEPENDENCY_UNAVAILABLE")

    coolprop = importlib.import_module("CoolProp")
    humid_air_module = importlib.import_module("CoolProp.HumidAirProp")
    ha_props_si = getattr(humid_air_module, "HAPropsSI")

    tdb = float(request.dry_bulb_temperature_k)
    rh = float(request.relative_humidity_fraction)
    pressure = float(request.pressure_pa)

    try:
        values = {
            "humidity_ratio": float(ha_props_si("W", "T", tdb, "P", pressure, "R", rh)),
            "dew_point_temperature_k": float(ha_props_si("D", "T", tdb, "P", pressure, "R", rh)),
            "wet_bulb_temperature_k": float(ha_props_si("B", "T", tdb, "P", pressure, "R", rh)),
            "enthalpy_j_per_kg_dry_air": float(ha_props_si("H", "T", tdb, "P", pressure, "R", rh)),
            "specific_volume_m3_per_kg_dry_air": float(ha_props_si("V", "T", tdb, "P", pressure, "R", rh)),
        }
    except Exception as exc:
        raise ThermophysicalPropertyError(
            "OUT_OF_DOMAIN_OR_UNSUPPORTED_HUMID_AIR_STATE",
            str(exc),
        ) from exc

    if not all(math.isfinite(value) for value in values.values()):
        raise ThermophysicalPropertyError(
            "NON_FINITE_RESULT",
            f"humid-air state returned {values!r}",
        )

    return PsychrometricStateResult(
        dry_bulb_temperature_k=tdb,
        wet_bulb_temperature_k=values["wet_bulb_temperature_k"],
        dew_point_temperature_k=values["dew_point_temperature_k"],
        relative_humidity_fraction=rh,
        humidity_ratio_kg_water_per_kg_dry_air=values["humidity_ratio"],
        enthalpy_j_per_kg_dry_air=values["enthalpy_j_per_kg_dry_air"],
        specific_volume_m3_per_kg_dry_air=values["specific_volume_m3_per_kg_dry_air"],
        pressure_pa=pressure,
        source=request.source,
        solver="CoolProp",
        solver_version=getattr(coolprop, "__version__", None),
        validation_reference=(
            "Cross-checked against PsychroLib 2.5.0 / ASHRAE psychrometric "
            "reference cases from the curated 5.10 source pack."
        ),
        limitations=[
            "Validated input basis is dry-bulb temperature + relative humidity + total pressure.",
            "Outputs are equilibrium humid-air state properties; no air-mixing, humidification, dehumidification, coil, dryer or dynamic HVAC process model is implied.",
            "CoolProp HAPropsSI conventions are preserved; humidity ratio, enthalpy and specific volume are reported per kg of dry air.",
        ],
    )
