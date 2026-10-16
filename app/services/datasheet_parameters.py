"""Deterministic supported-parameter extraction for equipment datasheets.

This is intentionally conservative: values are emitted only when a supported
label and supported unit are explicitly present in the text.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Callable

from ..platform.datasheets import DatasheetDocument, DocumentTextBundle, ExtractedParameter


_NUMBER = r"[-+]?\d+(?:[.,]\d+)?"


@dataclass(frozen=True)
class _Rule:
    parameter: str
    label: str
    units: str
    canonical_unit: str
    convert: Callable[[float, str], float]
    integer: bool = False


def _identity(value: float, unit: str) -> float:
    return value


def _power_kw(value: float, unit: str) -> float:
    return value / 1000.0 if unit.casefold() == "w" else value


def _energy_kwh(value: float, unit: str) -> float:
    return value / 1000.0 if unit.casefold() == "wh" else value


def _percent_fraction(value: float, unit: str) -> float:
    return value / 100.0


def _percent_per_c(value: float, unit: str) -> float:
    return value / 100.0


def _length_m(value: float, unit: str) -> float:
    key = unit.casefold()
    if key == "mm":
        return value / 1000.0
    if key == "cm":
        return value / 100.0
    return value


_PV_RULES = (
    _Rule("pmax_w", r"(?:Pmax|Maximum\s+Power(?:\s+at\s+STC)?)", r"W", "W", _identity),
    _Rule("voc_v", r"(?:Voc|Open[-\s]*Circuit\s+Voltage)", r"V", "V", _identity),
    _Rule("vmp_v", r"(?:Vmp|Vmpp|Maximum\s+Power\s+Voltage)", r"V", "V", _identity),
    _Rule("isc_a", r"(?:Isc|Short[-\s]*Circuit\s+Current)", r"A", "A", _identity),
    _Rule("imp_a", r"(?:Imp|Impp|Maximum\s+Power\s+Current)", r"A", "A", _identity),
    _Rule("efficiency_fraction", r"(?:Module\s+Efficiency|Efficiency)", r"%", "fraction", _percent_fraction),
    _Rule(
        "pmax_temp_coeff_per_c",
        r"(?:Temperature\s+Coefficient\s+(?:of\s+)?Pmax|Pmax\s+Temperature\s+Coefficient)",
        r"%(?:/|\s+per\s+)(?:°?C)",
        "1/C",
        _percent_per_c,
    ),
    _Rule(
        "voc_temp_coeff_per_c",
        r"(?:Temperature\s+Coefficient\s+(?:of\s+)?Voc|Voc\s+Temperature\s+Coefficient)",
        r"%(?:/|\s+per\s+)(?:°?C)",
        "1/C",
        _percent_per_c,
    ),
    _Rule(
        "vmp_temp_coeff_per_c",
        r"(?:Temperature\s+Coefficient\s+(?:of\s+)?Vmp|Vmp\s+Temperature\s+Coefficient)",
        r"%(?:/|\s+per\s+)(?:°?C)",
        "1/C",
        _percent_per_c,
    ),
    _Rule(
        "isc_temp_coeff_per_c",
        r"(?:Temperature\s+Coefficient\s+(?:of\s+)?Isc|Isc\s+Temperature\s+Coefficient)",
        r"%(?:/|\s+per\s+)(?:°?C)",
        "1/C",
        _percent_per_c,
    ),
    _Rule("max_system_voltage_v", r"(?:Maximum|Max)\s+System\s+Voltage", r"V", "V", _identity),
    _Rule("max_fuse_a", r"(?:Maximum|Max)\s+(?:Series\s+)?Fuse(?:\s+Rating)?", r"A", "A", _identity),
    _Rule("weight_kg", r"(?:Module\s+)?Weight", r"kg", "kg", _identity),
)

_INVERTER_RULES = (
    _Rule("rated_ac_power_kw", r"(?:Rated|Nominal)\s+(?:AC\s+)?(?:Output\s+)?Power", r"(?:kW|W)", "kW", _power_kw),
    _Rule("max_dc_voltage_v", r"(?:Maximum|Max)\s+(?:DC\s+)?Input\s+Voltage|Maximum\s+DC\s+Voltage", r"V", "V", _identity),
    _Rule("startup_voltage_v", r"(?:Start[-\s]*up|Startup)\s+Voltage", r"V", "V", _identity),
    _Rule("max_current_per_mppt_a", r"(?:Maximum|Max)\s+Input\s+Current(?:\s+per\s+MPPT)?", r"A", "A", _identity),
    _Rule("max_isc_per_mppt_a", r"(?:Maximum|Max)\s+(?:Short[-\s]*Circuit|Isc)\s+Current(?:\s+per\s+MPPT)?", r"A", "A", _identity),
    _Rule("ac_voltage_v", r"(?:Rated|Nominal)?\s*AC\s+(?:Output\s+)?Voltage", r"V", "V", _identity),
    _Rule("frequency_hz", r"(?:Grid|Rated|Output)?\s*Frequency", r"Hz", "Hz", _identity),
    _Rule("efficiency_fraction", r"(?:Maximum|Max)\s+Efficiency", r"%", "fraction", _percent_fraction),
    _Rule("euro_efficiency_fraction", r"(?:European|Euro)\s+Efficiency", r"%", "fraction", _percent_fraction),
    _Rule("weight_kg", r"(?:Inverter\s+)?Weight", r"kg", "kg", _identity),
)

_BATTERY_RULES = (
    _Rule("vmin_v", r"(?:Minimum|Min)\s+(?:Battery\s+)?Voltage", r"V", "V", _identity),
    _Rule("vnom_v", r"(?:Nominal|Rated)\s+(?:Battery\s+)?Voltage", r"V", "V", _identity),
    _Rule("vmax_v", r"(?:Maximum|Max)\s+(?:Battery\s+)?Voltage", r"V", "V", _identity),
    _Rule("capacity_ah", r"(?:Rated|Nominal)?\s*Capacity", r"Ah", "Ah", _identity),
    _Rule("nominal_energy_kwh", r"(?:Nominal|Rated)\s+Energy", r"(?:kWh|Wh)", "kWh", _energy_kwh),
    _Rule("usable_energy_kwh", r"Usable\s+Energy", r"(?:kWh|Wh)", "kWh", _energy_kwh),
    _Rule("continuous_power_kw", r"(?:Continuous|Rated)\s+(?:Discharge\s+)?Power", r"(?:kW|W)", "kW", _power_kw),
    _Rule("peak_power_kw", r"(?:Peak|Maximum)\s+(?:Discharge\s+)?Power", r"(?:kW|W)", "kW", _power_kw),
    _Rule("charge_current_max_a", r"(?:Maximum|Max)\s+Charge\s+Current", r"A", "A", _identity),
    _Rule("discharge_current_max_a", r"(?:Maximum|Max)\s+Discharge\s+Current", r"A", "A", _identity),
    _Rule("charge_power_max_kw", r"(?:Maximum|Max)\s+Charge\s+Power", r"(?:kW|W)", "kW", _power_kw),
    _Rule("dod_fraction", r"(?:Depth\s+of\s+Discharge|DoD)", r"%", "fraction", _percent_fraction),
    _Rule("round_trip_efficiency", r"(?:Round[-\s]*Trip\s+Efficiency|RTE)", r"%", "fraction", _percent_fraction),
    _Rule("cycle_life", r"(?:Cycle\s+Life|Cycles)", r"(?:cycles?)?", "cycles", _identity, integer=True),
    _Rule("weight_kg", r"(?:Battery\s+)?Weight", r"kg", "kg", _identity),
)


def _compile(rule: _Rule) -> re.Pattern[str]:
    return re.compile(
        rf"(?P<label>{rule.label})\s*[:=]?\s*"
        rf"(?P<number>{_NUMBER})\s*(?P<unit>{rule.units})(?!\w)",
        re.IGNORECASE,
    )


def _normalize_number(raw: str) -> float:
    return float(raw.replace(",", "."))


def _parameter(
    *,
    rule: _Rule,
    match: re.Match[str],
    page: int,
    method: str,
    confidence: str,
) -> ExtractedParameter | None:
    raw_number = match.group("number")
    raw_unit = (match.group("unit") or "").strip()
    try:
        value = rule.convert(_normalize_number(raw_number), raw_unit)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if not math.isfinite(value):
        return None
    if rule.integer:
        if not math.isclose(value, round(value), abs_tol=1e-12):
            return None
        normalized_value: float | int = int(round(value))
    else:
        normalized_value = value
    parameter_name = rule.parameter.strip("()")
    return ExtractedParameter(
        parameter_name=parameter_name,
        value=normalized_value,
        normalized_value=f"{normalized_value:.12g}",
        unit=rule.canonical_unit,
        page=page,
        raw_label=match.group("label").strip(),
        raw_value=f"{raw_number} {raw_unit}".strip(),
        extraction_method=method,
        verification_status="UNVERIFIED",
        confidence=confidence,
    )


_PV_DIMENSIONS = re.compile(
    rf"(?P<label>(?:Module\s+)?Dimensions?\s*(?:\(\s*L\s*[x×]\s*W\s*[x×]\s*(?:H|T)\s*\))?)"
    rf"\s*[:=]?\s*(?P<a>{_NUMBER})\s*[x×]\s*(?P<b>{_NUMBER})"
    rf"(?:\s*[x×]\s*(?P<c>{_NUMBER}))?\s*(?P<unit>mm|cm|m)\b",
    re.IGNORECASE,
)
_WHD_DIMENSIONS = re.compile(
    rf"(?P<label>Dimensions?\s*\(\s*W\s*[x×]\s*H\s*[x×]\s*D\s*\))"
    rf"\s*[:=]?\s*(?P<a>{_NUMBER})\s*[x×]\s*(?P<b>{_NUMBER})"
    rf"\s*[x×]\s*(?P<c>{_NUMBER})\s*(?P<unit>mm|cm|m)\b",
    re.IGNORECASE,
)
_MPPT_RANGE = re.compile(
    rf"(?P<label>MPPT(?:\s+Voltage)?\s+Range)\s*[:=]?\s*"
    rf"(?P<min>{_NUMBER})\s*(?:-|–|to)\s*(?P<max>{_NUMBER})\s*(?P<unit>V)\b",
    re.IGNORECASE,
)
_MPPT_COUNT = re.compile(
    rf"(?P<label>(?:Number\s+of\s+MPPT(?:s|\s+Trackers)?|MPPT\s+Count))"
    rf"\s*[:=]?\s*(?P<number>\d+)\b",
    re.IGNORECASE,
)
_SOC_RANGE = re.compile(
    rf"(?P<label>SOC\s+Range)\s*[:=]?\s*(?P<min>{_NUMBER})\s*%?"
    rf"\s*(?:-|–|to)\s*(?P<max>{_NUMBER})\s*%(?!\w)",
    re.IGNORECASE,
)
_SERIES_LIMIT = re.compile(
    r"(?P<label>(?:Maximum|Max)\s+Modules?\s+in\s+Series)\s*[:=]?\s*(?P<number>\d+)\b",
    re.IGNORECASE,
)
_PARALLEL_LIMIT = re.compile(
    r"(?P<label>(?:Maximum|Max)\s+(?:Parallel\s+)?Strings?)\s*[:=]?\s*(?P<number>\d+)\b",
    re.IGNORECASE,
)


def _special_parameters(
    equipment_type: str,
    text: str,
    page: int,
    method: str,
    confidence: str,
) -> list[ExtractedParameter]:
    output: list[ExtractedParameter] = []

    def add(name: str, value: float | int, unit: str, label: str, raw: str):
        output.append(
            ExtractedParameter(
                parameter_name=name,
                value=value,
                normalized_value=f"{value:.12g}" if isinstance(value, float) else str(value),
                unit=unit,
                page=page,
                raw_label=label.strip(),
                raw_value=raw.strip(),
                extraction_method=method,
                verification_status="UNVERIFIED",
                confidence=confidence,
            )
        )

    if equipment_type == "PV_MODULE":
        for match in _PV_DIMENSIONS.finditer(text):
            unit = match.group("unit")
            length = _length_m(_normalize_number(match.group("a")), unit)
            width = _length_m(_normalize_number(match.group("b")), unit)
            add("height_m", length, "m", match.group("label"), f"{match.group('a')} {unit}")
            add("width_m", width, "m", match.group("label"), f"{match.group('b')} {unit}")
            if match.group("c"):
                thickness = _length_m(_normalize_number(match.group("c")), unit)
                add("thickness_m", thickness, "m", match.group("label"), f"{match.group('c')} {unit}")

    if equipment_type in {"INVERTER", "BATTERY"}:
        for match in _WHD_DIMENSIONS.finditer(text):
            unit = match.group("unit")
            names = ("width_m", "height_m", "depth_m")
            for name, group in zip(names, ("a", "b", "c")):
                value = _length_m(_normalize_number(match.group(group)), unit)
                add(name, value, "m", match.group("label"), f"{match.group(group)} {unit}")

    if equipment_type == "INVERTER":
        for match in _MPPT_RANGE.finditer(text):
            add("mppt_min_voltage_v", _normalize_number(match.group("min")), "V", match.group("label"), f"{match.group('min')} V")
            add("mppt_max_voltage_v", _normalize_number(match.group("max")), "V", match.group("label"), f"{match.group('max')} V")
        for match in _MPPT_COUNT.finditer(text):
            add("mppt_count", int(match.group("number")), "count", match.group("label"), match.group("number"))

    if equipment_type == "BATTERY":
        for match in _SOC_RANGE.finditer(text):
            add("soc_min_fraction", _normalize_number(match.group("min")) / 100.0, "fraction", match.group("label"), f"{match.group('min')} %")
            add("soc_max_fraction", _normalize_number(match.group("max")) / 100.0, "fraction", match.group("label"), f"{match.group('max')} %")
        for regex, name in ((_SERIES_LIMIT, "series_limit"), (_PARALLEL_LIMIT, "parallel_limit")):
            for match in regex.finditer(text):
                add(name, int(match.group("number")), "count", match.group("label"), match.group("number"))

    return output


class RegexDatasheetParameterExtractor:
    """Concrete conservative extractor for the supported equipment schemas."""

    def extract(
        self,
        *,
        document: DatasheetDocument,
        text: DocumentTextBundle,
    ) -> list[ExtractedParameter]:
        rules = {
            "PV_MODULE": _PV_RULES,
            "INVERTER": _INVERTER_RULES,
            "BATTERY": _BATTERY_RULES,
        }[document.equipment_type]
        method = "OCR_V1" if text.ocr_used else "NATIVE_TEXT_REGEX_V1"
        confidence = "LOW" if text.ocr_used else "MEDIUM"
        parameters: list[ExtractedParameter] = []

        for page_index, page_text in enumerate(text.pages, start=1):
            for rule in rules:
                regex = _compile(rule)
                for match in regex.finditer(page_text):
                    parameter = _parameter(
                        rule=rule,
                        match=match,
                        page=page_index,
                        method=method,
                        confidence=confidence,
                    )
                    if parameter is not None:
                        parameters.append(parameter)
            parameters.extend(
                _special_parameters(
                    document.equipment_type,
                    page_text,
                    page_index,
                    method,
                    confidence,
                )
            )

        # Remove exact duplicate observations while preserving conflicting values.
        unique: list[ExtractedParameter] = []
        seen: set[tuple] = set()
        for parameter in parameters:
            key = (
                parameter.parameter_name,
                parameter.normalized_value,
                parameter.unit,
                parameter.page,
                parameter.raw_label.casefold(),
                parameter.raw_value.casefold(),
            )
            if key in seen:
                continue
            seen.add(key)
            unique.append(parameter)
        return unique
