from __future__ import annotations
from typing import Any

CANONICAL = [
    "timestamp", "serial", "model", "status",
    "ac_power_w", "dc_power_w", "energy_today_kwh", "energy_total_kwh",
    "grid_voltage_v", "grid_frequency_hz", "temperature_c",
    "battery_soc_pct", "battery_power_w", "export_power_w", "alarm_code",
]

ALIASES = {
    "timestamp": ["timestamp", "time", "datetime", "last_update"],
    "serial": ["serial", "serial_number", "sn"],
    "model": ["model", "device_model", "inverter_model"],
    "status": ["status", "state", "device_status"],
    "ac_power_w": ["ac_power_w", "ac_power", "pac", "power"],
    "dc_power_w": ["dc_power_w", "dc_power", "pdc"],
    "energy_today_kwh": ["energy_today_kwh", "energy_today", "today_energy", "e_day"],
    "energy_total_kwh": ["energy_total_kwh", "energy_total", "total_energy", "e_total"],
    "grid_voltage_v": ["grid_voltage_v", "grid_voltage", "vac", "voltage"],
    "grid_frequency_hz": ["grid_frequency_hz", "grid_frequency", "frequency", "fac"],
    "temperature_c": ["temperature_c", "temperature", "temp", "inverter_temperature"],
    "battery_soc_pct": ["battery_soc_pct", "battery_soc", "soc"],
    "battery_power_w": ["battery_power_w", "battery_power", "p_battery"],
    "export_power_w": ["export_power_w", "export_power", "grid_export_power"],
    "alarm_code": ["alarm_code", "alarm", "fault_code", "error_code"],
}


def _flatten(obj: Any, prefix="") -> dict[str, Any]:
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                out.update(_flatten(v, key))
            else:
                out[key] = v
                out[str(k)] = v  # leaf alias for pragmatic matching
    return out


def normalize(vendor: str, payload: dict[str, Any], mapping: dict[str, str] | None = None) -> dict:
    flat = _flatten(payload)
    result = {k: None for k in CANONICAL}
    provenance = {}
    if mapping:
        for canonical, source_key in mapping.items():
            if canonical in result and source_key in flat:
                result[canonical] = flat[source_key]
                provenance[canonical] = source_key
    for canonical, aliases in ALIASES.items():
        if result[canonical] is not None:
            continue
        for alias in aliases:
            if alias in flat:
                result[canonical] = flat[alias]
                provenance[canonical] = alias
                break
    return {
        "vendor": vendor,
        "normalized": result,
        "provenance": provenance,
        "unmapped_leaf_keys": sorted(k for k in flat if "." not in k and k not in provenance.values()),
        "warning": "Alias matching is heuristic unless an explicit mapping is supplied. No control/write operation is performed.",
    }
