"""Explicit dimensional conversion. Currency is deliberately not an SI dimension."""
import math

UNITS = {
    'W': ('power', 1.0, 0.0), 'kW': ('power', 1000.0, 0.0), 'MW': ('power', 1e6, 0.0),
    'Wh': ('energy', 3600.0, 0.0), 'kWh': ('energy', 3.6e6, 0.0), 'MWh': ('energy', 3.6e9, 0.0),
    'J': ('energy', 1.0, 0.0), 'V': ('voltage', 1.0, 0.0), 'kV': ('voltage', 1000.0, 0.0),
    'A': ('current', 1.0, 0.0), 'mA': ('current', .001, 0.0),
    'VA': ('apparent_power', 1.0, 0.0), 'kVA': ('apparent_power', 1000.0, 0.0),
    'var': ('reactive_power', 1.0, 0.0), 'kvar': ('reactive_power', 1000.0, 0.0),
    'varh': ('reactive_energy', 1.0, 0.0), 'kvarh': ('reactive_energy', 1000.0, 0.0),
    's': ('time', 1.0, 0.0), 'min': ('time', 60.0, 0.0), 'h': ('time', 3600.0, 0.0),
    'm': ('length', 1.0, 0.0), 'mm': ('length', .001, 0.0),
    'm2': ('area', 1.0, 0.0), 'ha': ('area', 10000.0, 0.0),
    'mm2': ('area', 1e-6, 0.0), 'Pa': ('pressure', 1.0, 0.0), 'kPa': ('pressure', 1000.0, 0.0),
    'degC': ('temperature', 1.0, 273.15), 'K': ('temperature', 1.0, 0.0),
    '%': ('fraction', .01, 0.0), 'fraction': ('fraction', 1.0, 0.0),
    '%/degC': ('temperature_coefficient', .01, 0.0),
    'fraction/degC': ('temperature_coefficient', 1.0, 0.0),
    'V/degC': ('absolute_voltage_coefficient', 1.0, 0.0),
}


def convert(value: float, from_unit: str, to_unit: str) -> float:
    if isinstance(value, bool) or not math.isfinite(value):
        raise ValueError('Quantity must be finite and numeric')
    if from_unit not in UNITS or to_unit not in UNITS:
        raise ValueError('Unsupported explicit unit; currency needs a separate FX assumption')
    dimension, scale, offset = UNITS[from_unit]
    target_dimension, target_scale, target_offset = UNITS[to_unit]
    if dimension != target_dimension:
        raise ValueError('Incompatible dimensions')
    absolute = value * scale + offset
    if dimension == 'temperature' and absolute < 0:
        raise ValueError('Absolute temperature cannot be below zero kelvin')
    result = (absolute - target_offset) / target_scale
    if not math.isfinite(result): raise ValueError('Unit conversion overflow')
    return result
