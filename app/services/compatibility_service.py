"""Deterministic, read-only equipment compatibility engine."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path

from ..platform.compatibility import (
    BatteryCompatibilitySpec, BatteryInverterCompatibilityRequest,
    CompatibilityAssumption, CompatibilityCheck, CompatibilityEvidence,
    CompatibilityResult, DesignConditions, EquipmentIdentity,
    InverterCompatibilitySpec, ModuleCompatibilitySpec,
    ModuleInverterCompatibilityRequest, MotorStartCompatibilityRequest,
    MotorStartCompatibilityResult, SystemCompatibilityRequest,
    TemperatureCoefficient,
)
from ..services.pv_electrical import corrected
from .equipment_catalog import (
    get_equipment, get_latest_verified_equipment, normalize_identity,
)

ENGINE_VERSION = 'vida_compatibility_v1.0'
NUMERIC_TOLERANCE = 1e-9
_CONF_RANK = {'UNKNOWN': 0, 'LOW': 1, 'MEDIUM': 2, 'HIGH': 3}
_SOURCE_MAP = {'USER_SUPPLIED': 'USER_INPUT'}


def _min_confidence(values: list[str]) -> str:
    if not values:
        return 'UNKNOWN'
    return min(values, key=lambda x: _CONF_RANK[x])


def _evidence_for(spec, parameter: str) -> list[CompatibilityEvidence]:
    exact = [e for e in spec.evidence if e.parameter_name == parameter]
    if exact:
        return exact
    generic = [e for e in spec.evidence if e.parameter_name is None]
    return generic


def _combine_evidence(*groups) -> list[CompatibilityEvidence]:
    out, seen = [], set()
    for group in groups:
        for e in group:
            key = (e.parameter_name, e.source_type, e.source_reference, e.revision, e.page)
            if key not in seen:
                out.append(e)
                seen.add(key)
    return out
def _check(
    check_id: str, name: str, status: str, actual=None, *,
    required_min=None, required_max=None, unit=None, margin=None,
    margin_percent=None, method: str, evidence=None, assumptions=None,
    confidence='UNKNOWN', blocker=None, warning=None, required=True,
) -> CompatibilityCheck:
    return CompatibilityCheck(
        check_id=check_id, check_name=name, status=status,
        actual_value=actual, required_min=required_min, required_max=required_max,
        unit=unit, margin=margin, margin_percent=margin_percent,
        formula_or_method=method, input_sources=list(evidence or []),
        assumptions=list(assumptions or []), confidence=confidence,
        blocker=blocker, warning=warning, evidence=list(evidence or []),
        required=required,
    )


def _missing(check_id: str, name: str, parameter: str, *, required=True):
    return _check(
        check_id, name, 'UNVERIFIED',
        method=f'Specification {parameter} is missing; no value is inferred.',
        warning='MISSING_CRITICAL_SPEC' if required else None,
        required=required,
    )


def _le(actual: float, limit: float) -> bool:
    return actual <= limit + max(abs(limit), 1.0) * NUMERIC_TOLERANCE


def _ge(actual: float, limit: float) -> bool:
    return actual + max(abs(limit), 1.0) * NUMERIC_TOLERANCE >= limit


def _margin_percent(margin: float, reference: float | None) -> float | None:
    if reference is None or reference == 0:
        return None
    return 100.0 * margin / abs(reference)


def _correct_voltage(
    base_voltage: float | None, coeff: TemperatureCoefficient | None,
    temperature_c: float | None,
) -> float | None:
    if base_voltage is None or coeff is None or temperature_c is None:
        return None
    if coeff.unit == 'fraction_per_c':
        value, unit = coeff.value * 100.0, 'percent_per_c'
    elif coeff.unit == 'percent_per_c':
        value, unit = coeff.value, 'percent_per_c'
    else:
        value, unit = coeff.value, 'volt_per_c'
    return corrected(
        base_voltage, value, unit, coeff.reference_temperature_c, temperature_c
    )
def _record_evidence(record: dict, parameter: str | None = None) -> list[CompatibilityEvidence]:
    sources = {s['source_id']: s for s in record.get('sources', [])}
    out = []
    if parameter is not None:
        for p in record.get('parameter_provenance', []):
            if p.get('parameter_name') != parameter:
                continue
            src = sources.get(p.get('source_id'), {})
            source_type = _SOURCE_MAP.get(src.get('source_type'), src.get('source_type', 'CATALOG'))
            out.append(CompatibilityEvidence(
                parameter_name=parameter,
                source_type=source_type,
                source_reference=src.get('source_reference') or 'equipment catalog parameter provenance',
                revision=src.get('document_revision'),
                page=p.get('page'),
                verification_status=p.get('verification_status', 'UNVERIFIED'),
                confidence=p.get('confidence', 'UNKNOWN'),
            ))
    if out:
        return out
    for src in record.get('sources', []):
        source_type = _SOURCE_MAP.get(src.get('source_type'), src.get('source_type', 'CATALOG'))
        out.append(CompatibilityEvidence(
            parameter_name=parameter,
            source_type=source_type,
            source_reference=src.get('source_reference') or 'equipment catalog',
            revision=src.get('document_revision'),
            verification_status=src.get('verification_status', 'UNVERIFIED'),
            confidence=src.get('confidence', 'UNKNOWN'),
        ))
    if not out:
        out.append(CompatibilityEvidence(
            parameter_name=parameter, source_type='CATALOG',
            source_reference='equipment catalog record without source metadata',
        ))
    return out


def _identity(record: dict) -> EquipmentIdentity:
    return EquipmentIdentity(
        equipment_type=record['equipment_type'],
        manufacturer=record['manufacturer'], model=record['model'],
        revision=record['revision'], catalog_id=record['catalog_id'],
    )
def _module_from_record(record: dict) -> ModuleCompatibilitySpec:
    voc_coeff = None
    if record.get('voc_temp_coeff_per_c') is not None:
        voc_coeff = TemperatureCoefficient(
            value=record['voc_temp_coeff_per_c'], unit='fraction_per_c',
            evidence=_record_evidence(record, 'voc_temp_coeff_per_c'),
        )
    vmp_coeff = None
    if record.get('vmp_temp_coeff_per_c') is not None:
        vmp_coeff = TemperatureCoefficient(
            value=record['vmp_temp_coeff_per_c'], unit='fraction_per_c',
            evidence=_record_evidence(record, 'vmp_temp_coeff_per_c'),
        )
    evidence = _record_evidence(record)
    for name in ('pmax_w', 'voc_v', 'vmp_v', 'isc_a', 'imp_a'):
        evidence += _record_evidence(record, name)
    return ModuleCompatibilitySpec(
        identity=_identity(record), pmax_w=record.get('pmax_w'),
        voc_v=record.get('voc_v'), vmp_v=record.get('vmp_v'),
        isc_a=record.get('isc_a'), imp_a=record.get('imp_a'),
        technology=record.get('technology'),
        voc_temperature_coefficient=voc_coeff,
        vmp_temperature_coefficient=vmp_coeff,
        verification_status=record.get('verification_status', 'UNVERIFIED'),
        confidence=record.get('confidence', 'UNKNOWN'),
        evidence=_combine_evidence(evidence),
    )


def _inverter_from_record(record: dict) -> InverterCompatibilitySpec:
    names = (
        'max_dc_voltage_v', 'startup_voltage_v', 'mppt_min_voltage_v',
        'mppt_max_voltage_v', 'full_power_mppt_min_voltage_v',
        'full_power_mppt_max_voltage_v', 'mppt_count', 'inputs_per_mppt',
        'input_count', 'max_current_per_mppt_a', 'max_isc_per_mppt_a',
        'rated_ac_power_kw', 'max_dc_power_kw', 'efficiency_fraction',
        'ac_voltage_v', 'ac_phase', 'frequency_hz', 'rated_ac_current_a',
        'grid_connection', 'battery_voltage_min_v', 'battery_voltage_max_v',
        'charge_current_max_a', 'discharge_current_max_a',
        'battery_charge_power_max_kw', 'battery_discharge_power_max_kw',
        'surge_power_kw', 'surge_apparent_power_kva', 'surge_duration_s', 'can_supported', 'rs485_supported',
        'modbus_supported', 'supported_battery_chemistries', 'approved_batteries',
        'incompatible_batteries', 'minimum_bms_firmware', 'protocol_version',
    )
    payload = {name: record.get(name) for name in names}
    evidence = _record_evidence(record)
    for name in names:
        if record.get(name) is not None:
            evidence += _record_evidence(record, name)
    return InverterCompatibilitySpec(
        identity=_identity(record), **payload,
        verification_status=record.get('verification_status', 'UNVERIFIED'),
        confidence=record.get('confidence', 'UNKNOWN'),
        evidence=_combine_evidence(evidence),
    )
def _battery_from_record(record: dict) -> BatteryCompatibilitySpec:
    names = (
        'chemistry', 'vmin_v', 'vnom_v', 'vmax_v', 'capacity_ah',
        'charge_current_max_a', 'discharge_current_max_a',
        'continuous_current_a', 'peak_current_a', 'continuous_power_kw',
        'peak_power_kw', 'charge_power_max_kw', 'peak_duration_s',
        'charge_c_rate', 'discharge_c_rate', 'series_limit', 'parallel_limit',
        'can_supported', 'rs485_supported', 'modbus_supported',
        'compatible_inverters', 'incompatible_inverters',
        'minimum_inverter_firmware', 'protocol_version',
    )
    payload = {name: record.get(name) for name in names}
    evidence = _record_evidence(record)
    for name in names:
        if record.get(name) is not None:
            evidence += _record_evidence(record, name)
    return BatteryCompatibilitySpec(
        identity=_identity(record), **payload,
        verification_status=record.get('verification_status', 'UNVERIFIED'),
        confidence=record.get('confidence', 'UNKNOWN'),
        evidence=_combine_evidence(evidence),
    )


def _resolve_record(db_path: str | Path, selector, expected_type: str) -> dict:
    ref = selector.catalog
    if ref.revision is not None:
        record = get_equipment(db_path, ref.catalog_id, ref.revision)
    else:
        record = get_latest_verified_equipment(db_path, ref.catalog_id)
    if record is None:
        raise ValueError(f'Catalog record not found: {ref.catalog_id}')
    if record['equipment_type'] != expected_type:
        raise ValueError(
            f'Catalog record {ref.catalog_id} is {record["equipment_type"]}, expected {expected_type}'
        )
    return record


def resolve_module(db_path, selector):
    return selector.explicit or _module_from_record(_resolve_record(db_path, selector, 'PV_MODULE'))


def resolve_inverter(db_path, selector):
    return selector.explicit or _inverter_from_record(_resolve_record(db_path, selector, 'INVERTER'))


def resolve_battery(db_path, selector):
    return selector.explicit or _battery_from_record(_resolve_record(db_path, selector, 'BATTERY'))
def _source_quality_checks(spec, prefix: str) -> list[CompatibilityCheck]:
    checks = []
    generic = spec.evidence
    if spec.verification_status != 'VERIFIED':
        checks.append(_check(
            f'{prefix}_spec_verification', f'{prefix.replace("_", " ").title()} specification verification',
            'WARNING', actual=spec.verification_status,
            method='Compatibility PASS requires critical specifications with explicit provenance.',
            evidence=generic, confidence=spec.confidence,
            warning='UNVERIFIED_DATASHEET', required=False,
        ))
    if any(e.source_type == 'THIRD_PARTY' for e in generic):
        checks.append(_check(
            f'{prefix}_third_party_source', 'Third-party specification source',
            'WARNING', actual='THIRD_PARTY',
            method='Third-party values require confirmation against an official source.',
            evidence=[e for e in generic if e.source_type == 'THIRD_PARTY'],
            confidence='LOW', warning='THIRD_PARTY_SPEC_SOURCE', required=False,
        ))
    return checks


def _design_temperatures(conditions: DesignConditions):
    assumptions = []
    warning = False
    cold = conditions.design_cell_temperature_min_c
    hot = conditions.design_cell_temperature_max_c
    if cold is None and conditions.minimum_ambient_temperature_c is not None:
        cold = conditions.minimum_ambient_temperature_c
        assumptions.append(CompatibilityAssumption(
            code='COLD_CELL_EQUALS_AMBIENT_MIN',
            description='Cold open-circuit cell temperature is approximated by the supplied minimum ambient temperature.',
            source='ENGINEERING_DEFAULT', confidence='LOW',
        ))
        warning = True
    if conditions.source_type == 'ENGINEERING_DEFAULT':
        assumptions.append(CompatibilityAssumption(
            code='ENGINEERING_DEFAULT_DESIGN_CONDITIONS',
            description='One or more design conditions are engineering defaults rather than measured/site-authoritative values.',
            source='ENGINEERING_DEFAULT', confidence=conditions.confidence,
        ))
        warning = True
    return cold, hot, assumptions, warning


def _configuration_rows(req: ModuleInverterCompatibilityRequest):
    if req.mppt_assignments:
        return list(req.mppt_assignments)
    rows = []
    if req.strings_per_mppt is not None:
        for index, count in enumerate(req.strings_per_mppt, start=1):
            if count:
                from ..platform.compatibility import MPPTAssignment
                rows.append(MPPTAssignment(
                    mppt_index=index, string_count=count,
                    modules_per_string=req.modules_per_string,
                ))
    return rows


def _aggregate(a, b, checks, assumptions) -> CompatibilityResult:
    blockers = list(dict.fromkeys(c.blocker for c in checks if c.blocker))
    warnings = list(dict.fromkeys(c.warning for c in checks if c.warning))
    required_unverified = any(c.required and c.status == 'UNVERIFIED' for c in checks)
    if blockers:
        overall = 'BLOCKED'
    elif required_unverified:
        overall = 'UNVERIFIED'
    elif any(c.status == 'WARNING' for c in checks):
        overall = 'WARNING'
    else:
        overall = 'PASS'
    if required_unverified:
        level = 'UNVERIFIED'
    elif a.verification_status == 'VERIFIED' and b.verification_status == 'VERIFIED':
        level = 'VERIFIED'
    else:
        level = 'PARTIAL'
    confidences = [a.confidence, b.confidence] + [c.confidence for c in checks if c.required]
    return CompatibilityResult(
        equipment_a=a.identity, equipment_b=b.identity,
        overall_status=overall, checks=checks, blockers=blockers, warnings=warnings,
        assumptions=list({x.code: x for x in assumptions}.values()),
        verification_level=level, confidence=_min_confidence(confidences),
        calculated_at=datetime.now(timezone.utc), engine_version=ENGINE_VERSION,
    )
def module_inverter_compatibility(
    db_path: str | Path, req: ModuleInverterCompatibilityRequest
) -> CompatibilityResult:
    module = resolve_module(db_path, req.module)
    inverter = resolve_inverter(db_path, req.inverter)
    checks = _source_quality_checks(module, 'module') + _source_quality_checks(inverter, 'inverter')
    cold_t, hot_t, assumptions, estimated_temp = _design_temperatures(req.design_conditions)
    if estimated_temp:
        checks.append(_check(
            'design_temperature_quality', 'Design temperature quality', 'WARNING',
            actual={'cold_cell_c': cold_t, 'hot_cell_c': hot_t},
            method='Use explicit site design cell temperatures when available.',
            assumptions=assumptions, confidence='LOW',
            warning='ESTIMATED_TEMPERATURE_CONDITION', required=False,
        ))

    voc_cold = _correct_voltage(module.voc_v, module.voc_temperature_coefficient, cold_t)
    vmp_hot = _correct_voltage(module.vmp_v, module.vmp_temperature_coefficient, hot_t)
    vmp_cold = _correct_voltage(module.vmp_v, module.vmp_temperature_coefficient, cold_t)
    rows = _configuration_rows(req)
    lengths = [r.modules_per_string for r in rows]
    if not lengths and req.modules_per_string is not None:
        lengths = [req.modules_per_string]

    rec_min = rec_max_dc = rec_max_mppt = rec_max = None
    if vmp_hot is not None and inverter.mppt_min_voltage_v is not None:
        rec_min = math.ceil(inverter.mppt_min_voltage_v / vmp_hot)
    if voc_cold is not None and inverter.max_dc_voltage_v is not None:
        rec_max_dc = math.floor(inverter.max_dc_voltage_v / voc_cold)
    if vmp_cold is not None and inverter.mppt_max_voltage_v is not None:
        rec_max_mppt = math.floor(inverter.mppt_max_voltage_v / vmp_cold)
    known_max = [x for x in (rec_max_dc, rec_max_mppt) if x is not None]
    rec_max = min(known_max) if len(known_max) == 2 else None
    range_status = 'PASS' if rec_min is not None and rec_max is not None and rec_min <= rec_max else 'UNVERIFIED'
    if rec_min is not None and rec_max is not None and rec_min > rec_max:
        range_status = 'BLOCKED'
    checks.append(_check(
        'recommended_string_length_range', 'Recommended modules per string range',
        range_status, actual={'min': rec_min, 'max': rec_max},
        method='Nmin=ceil(MPPT_min/Vmp_hot); Nmax=min(floor(Vdc_max/Voc_cold), floor(MPPT_max/Vmp_cold))',
        evidence=_combine_evidence(
            module.vmp_temperature_coefficient.evidence if module.vmp_temperature_coefficient else [],
            module.voc_temperature_coefficient.evidence if module.voc_temperature_coefficient else [],
            _evidence_for(inverter, 'mppt_min_voltage_v'),
            _evidence_for(inverter, 'mppt_max_voltage_v'),
            _evidence_for(inverter, 'max_dc_voltage_v'),
        ),
        confidence=_min_confidence([module.confidence, inverter.confidence]),
        blocker='NO_VALID_STRING_LENGTH' if range_status == 'BLOCKED' else None,
        warning='MISSING_CRITICAL_SPEC' if range_status == 'UNVERIFIED' else None,
    ))
    if not lengths:
        checks.extend([
            _missing('maximum_dc_voltage', 'Maximum DC voltage at cold condition', 'modules_per_string'),
            _missing('mppt_minimum_voltage', 'Minimum MPPT voltage at hot condition', 'modules_per_string'),
            _missing('mppt_maximum_voltage', 'Maximum MPPT voltage at cold condition', 'modules_per_string'),
            _missing('startup_voltage', 'Inverter startup voltage', 'modules_per_string'),
        ])
    else:
        max_len, min_len = max(lengths), min(lengths)
        string_voc_cold = max_len * voc_cold if voc_cold is not None else None
        if string_voc_cold is None or inverter.max_dc_voltage_v is None:
            checks.append(_missing('maximum_dc_voltage', 'Maximum DC voltage at cold condition', 'Voc/temperature coefficient/inverter max DC'))
        else:
            margin = inverter.max_dc_voltage_v - string_voc_cold
            pct = _margin_percent(margin, inverter.max_dc_voltage_v)
            status = 'PASS' if _le(string_voc_cold, inverter.max_dc_voltage_v) else 'BLOCKED'
            warning = None
            if status == 'PASS' and req.low_voltage_margin_fraction is not None:
                if margin / inverter.max_dc_voltage_v < req.low_voltage_margin_fraction:
                    status, warning = 'WARNING', 'LOW_VOLTAGE_MARGIN'
            checks.append(_check(
                'maximum_dc_voltage', 'Maximum DC voltage at cold condition', status,
                actual=string_voc_cold, required_max=inverter.max_dc_voltage_v,
                unit='V', margin=margin, margin_percent=pct,
                method='Voc_string_cold = Ns_max * Voc(Tcold); datasheet linear coefficient uses existing pv_electrical.corrected.',
                evidence=_combine_evidence(
                    _evidence_for(module, 'voc_v'),
                    module.voc_temperature_coefficient.evidence if module.voc_temperature_coefficient else [],
                    _evidence_for(inverter, 'max_dc_voltage_v'),
                ), assumptions=assumptions,
                confidence=_min_confidence([module.confidence, inverter.confidence]),
                blocker='MODULE_STRING_VOC_EXCEEDS_INVERTER_MAX_DC' if status == 'BLOCKED' else None,
                warning=warning,
            ))

        string_vmp_hot = min_len * vmp_hot if vmp_hot is not None else None
        if string_vmp_hot is None or inverter.mppt_min_voltage_v is None:
            checks.append(_missing('mppt_minimum_voltage', 'Minimum MPPT voltage at hot condition', 'Vmp/temperature coefficient/MPPT minimum'))
        else:
            margin = string_vmp_hot - inverter.mppt_min_voltage_v
            status = 'PASS' if _ge(string_vmp_hot, inverter.mppt_min_voltage_v) else 'BLOCKED'
            checks.append(_check(
                'mppt_minimum_voltage', 'Minimum MPPT voltage at hot condition',
                status, actual=string_vmp_hot, required_min=inverter.mppt_min_voltage_v,
                unit='V', margin=margin, margin_percent=_margin_percent(margin, inverter.mppt_min_voltage_v),
                method='Vmp_string_hot = Ns_min * Vmp(Thot)',
                evidence=_combine_evidence(
                    _evidence_for(module, 'vmp_v'),
                    module.vmp_temperature_coefficient.evidence if module.vmp_temperature_coefficient else [],
                    _evidence_for(inverter, 'mppt_min_voltage_v'),
                ), assumptions=assumptions,
                confidence=_min_confidence([module.confidence, inverter.confidence]),
                blocker='STRING_VMP_BELOW_MPPT_MIN' if status == 'BLOCKED' else None,
            ))

        string_vmp_cold = max_len * vmp_cold if vmp_cold is not None else None
        if string_vmp_cold is None or inverter.mppt_max_voltage_v is None:
            checks.append(_missing('mppt_maximum_voltage', 'Maximum MPPT voltage at cold condition', 'Vmp/temperature coefficient/MPPT maximum'))
        else:
            margin = inverter.mppt_max_voltage_v - string_vmp_cold
            status = 'PASS' if _le(string_vmp_cold, inverter.mppt_max_voltage_v) else 'BLOCKED'
            checks.append(_check(
                'mppt_maximum_voltage', 'Maximum MPPT voltage at cold condition',
                status, actual=string_vmp_cold, required_max=inverter.mppt_max_voltage_v,
                unit='V', margin=margin, margin_percent=_margin_percent(margin, inverter.mppt_max_voltage_v),
                method='Vmp_string_cold = Ns_max * Vmp(Tcold)',
                evidence=_combine_evidence(
                    _evidence_for(module, 'vmp_v'),
                    module.vmp_temperature_coefficient.evidence if module.vmp_temperature_coefficient else [],
                    _evidence_for(inverter, 'mppt_max_voltage_v'),
                ), assumptions=assumptions,
                confidence=_min_confidence([module.confidence, inverter.confidence]),
                blocker='STRING_VMP_ABOVE_MPPT_MAX' if status == 'BLOCKED' else None,
            ))
        if inverter.startup_voltage_v is None or string_vmp_hot is None:
            checks.append(_missing('startup_voltage', 'Inverter startup voltage', 'startup voltage / hot string Vmp'))
        else:
            margin = string_vmp_hot - inverter.startup_voltage_v
            status = 'PASS' if _ge(string_vmp_hot, inverter.startup_voltage_v) else 'BLOCKED'
            checks.append(_check(
                'startup_voltage', 'Inverter startup voltage', status,
                actual=string_vmp_hot, required_min=inverter.startup_voltage_v,
                unit='V', margin=margin,
                margin_percent=_margin_percent(margin, inverter.startup_voltage_v),
                method='Expected hot string operating voltage must meet inverter startup voltage.',
                evidence=_combine_evidence(
                    _evidence_for(module, 'vmp_v'), _evidence_for(inverter, 'startup_voltage_v')
                ), assumptions=assumptions,
                confidence=_min_confidence([module.confidence, inverter.confidence]),
                blocker='STRING_VOLTAGE_BELOW_STARTUP' if status == 'BLOCKED' else None,
            ))

        if inverter.full_power_mppt_min_voltage_v is not None or inverter.full_power_mppt_max_voltage_v is not None:
            if string_vmp_hot is None or string_vmp_cold is None:
                checks.append(_missing(
                    'full_power_mppt_range', 'Full-power MPPT range',
                    'temperature-corrected string Vmp', required=False,
                ))
            else:
                low_ok = inverter.full_power_mppt_min_voltage_v is None or _ge(
                    string_vmp_hot, inverter.full_power_mppt_min_voltage_v
                )
                high_ok = inverter.full_power_mppt_max_voltage_v is None or _le(
                    string_vmp_cold, inverter.full_power_mppt_max_voltage_v
                )
                status = 'PASS' if low_ok and high_ok else 'WARNING'
                checks.append(_check(
                    'full_power_mppt_range', 'Full-power MPPT compatibility',
                    status,
                    actual={'hot_vmp_v': string_vmp_hot, 'cold_vmp_v': string_vmp_cold},
                    required_min=inverter.full_power_mppt_min_voltage_v,
                    required_max=inverter.full_power_mppt_max_voltage_v,
                    unit='V',
                    method='Full-power MPPT range is evaluated separately from the absolute MPPT window.',
                    evidence=_combine_evidence(
                        _evidence_for(inverter, 'full_power_mppt_min_voltage_v'),
                        _evidence_for(inverter, 'full_power_mppt_max_voltage_v'),
                    ),
                    confidence=inverter.confidence,
                    warning='OUTSIDE_FULL_POWER_MPPT_RANGE' if status == 'WARNING' else None,
                    required=False,
                ))
    per_mppt = {}
    for row in rows:
        per_mppt[row.mppt_index] = per_mppt.get(row.mppt_index, 0) + row.string_count
    total_strings = sum(per_mppt.values()) if per_mppt else None

    if per_mppt:
        max_index = max(per_mppt)
        if inverter.mppt_count is None:
            checks.append(_missing('mppt_count', 'Independent MPPT channel count', 'mppt_count'))
        else:
            status = 'PASS' if max_index <= inverter.mppt_count else 'BLOCKED'
            checks.append(_check(
                'mppt_count', 'Independent MPPT channel count', status,
                actual=max_index, required_max=float(inverter.mppt_count), unit='count',
                margin=inverter.mppt_count - max_index,
                method='Highest assigned MPPT index must not exceed available independent MPPT channels.',
                evidence=_evidence_for(inverter, 'mppt_count'), confidence=inverter.confidence,
                blocker='INSUFFICIENT_MPPT_INPUTS' if status == 'BLOCKED' else None,
            ))

        if inverter.inputs_per_mppt is None:
            checks.append(_missing('strings_per_mppt', 'Physical inputs per MPPT', 'inputs_per_mppt'))
        else:
            worst = max(per_mppt.values())
            status = 'PASS' if worst <= inverter.inputs_per_mppt else 'BLOCKED'
            checks.append(_check(
                'strings_per_mppt', 'Physical string inputs per MPPT', status,
                actual=worst, required_max=float(inverter.inputs_per_mppt), unit='count',
                margin=inverter.inputs_per_mppt - worst,
                method='Strings assigned to each MPPT <= physical inputs available on that MPPT.',
                evidence=_evidence_for(inverter, 'inputs_per_mppt'), confidence=inverter.confidence,
                blocker='INSUFFICIENT_MPPT_INPUTS' if status == 'BLOCKED' else None,
            ))

        physical_total = inverter.input_count
        if physical_total is None and inverter.inputs_per_mppt and inverter.mppt_count:
            physical_total = inverter.inputs_per_mppt * inverter.mppt_count
        if physical_total is None:
            checks.append(_missing('input_count', 'Total physical inverter inputs', 'input_count'))
        else:
            status = 'PASS' if total_strings <= physical_total else 'BLOCKED'
            checks.append(_check(
                'input_count', 'Total physical inverter inputs', status,
                actual=total_strings, required_max=float(physical_total), unit='count',
                margin=physical_total - total_strings,
                method='Total connected strings <= total physical inverter inputs.',
                evidence=_combine_evidence(
                    _evidence_for(inverter, 'input_count'),
                    _evidence_for(inverter, 'inputs_per_mppt'),
                    _evidence_for(inverter, 'mppt_count'),
                ), confidence=inverter.confidence,
                blocker='INSUFFICIENT_MPPT_INPUTS' if status == 'BLOCKED' else None,
            ))

        worst_strings = max(per_mppt.values())
        imp = worst_strings * module.imp_a if module.imp_a is not None else None
        if imp is None or inverter.max_current_per_mppt_a is None:
            checks.append(_missing('mppt_operating_current', 'Operating current per MPPT', 'Imp/current limit'))
        else:
            status = 'PASS' if _le(imp, inverter.max_current_per_mppt_a) else 'BLOCKED'
            margin = inverter.max_current_per_mppt_a - imp
            checks.append(_check(
                'mppt_operating_current', 'Operating current per MPPT', status,
                actual=imp, required_max=inverter.max_current_per_mppt_a, unit='A',
                margin=margin, margin_percent=_margin_percent(margin, inverter.max_current_per_mppt_a),
                method='I_mppt = parallel_strings_on_mppt * Imp',
                evidence=_combine_evidence(
                    _evidence_for(module, 'imp_a'),
                    _evidence_for(inverter, 'max_current_per_mppt_a'),
                ), confidence=_min_confidence([module.confidence, inverter.confidence]),
                blocker='MPPT_CURRENT_EXCEEDED' if status == 'BLOCKED' else None,
            ))

        isc = worst_strings * module.isc_a if module.isc_a is not None else None
        if isc is None or inverter.max_isc_per_mppt_a is None:
            checks.append(_missing('mppt_short_circuit_current', 'Short-circuit current per MPPT', 'Isc/Isc limit'))
        else:
            status = 'PASS' if _le(isc, inverter.max_isc_per_mppt_a) else 'BLOCKED'
            margin = inverter.max_isc_per_mppt_a - isc
            checks.append(_check(
                'mppt_short_circuit_current', 'Short-circuit current per MPPT', status,
                actual=isc, required_max=inverter.max_isc_per_mppt_a, unit='A',
                margin=margin, margin_percent=_margin_percent(margin, inverter.max_isc_per_mppt_a),
                method='Isc_mppt = parallel_strings_on_mppt * Isc; no unprovided design factor is invented.',
                evidence=_combine_evidence(
                    _evidence_for(module, 'isc_a'),
                    _evidence_for(inverter, 'max_isc_per_mppt_a'),
                ), confidence=_min_confidence([module.confidence, inverter.confidence]),
                blocker='MPPT_ISC_EXCEEDED' if status == 'BLOCKED' else None,
            ))
    else:
        checks.extend([
            _missing('mppt_operating_current', 'Operating current per MPPT', 'MPPT string assignment'),
            _missing('mppt_short_circuit_current', 'Short-circuit current per MPPT', 'MPPT string assignment'),
        ])
    if req.mppt_assignments:
        mixed_orientation = False
        unequal_lengths = False
        mixed_models = False
        for mppt in {r.mppt_index for r in req.mppt_assignments}:
            group = [r for r in req.mppt_assignments if r.mppt_index == mppt]
            orientations = {
                (r.surface_azimuth_deg, r.surface_tilt_deg)
                for r in group
                if r.surface_azimuth_deg is not None and r.surface_tilt_deg is not None
            }
            if len(orientations) > 1:
                mixed_orientation = True
            if len({r.modules_per_string for r in group}) > 1:
                unequal_lengths = True
            expected_model = normalize_identity(module.identity.model)
            if any(r.module_model and normalize_identity(r.module_model) != expected_model for r in group):
                mixed_models = True
        checks.append(_check(
            'orientation_consistency', 'Orientation consistency on each MPPT',
            'WARNING' if mixed_orientation else 'PASS',
            actual='mixed' if mixed_orientation else 'consistent',
            method='Distinct azimuth/tilt groups sharing one MPPT are flagged.',
            confidence='MEDIUM' if mixed_orientation else module.confidence,
            warning='MIXED_ORIENTATION_SAME_MPPT' if mixed_orientation else None,
            required=False,
        ))
        checks.append(_check(
            'string_length_consistency', 'Parallel string length consistency',
            'WARNING' if unequal_lengths else 'PASS',
            actual='mixed' if unequal_lengths else 'consistent',
            method='Parallel strings sharing one MPPT should use the same module count.',
            confidence='MEDIUM' if unequal_lengths else module.confidence,
            warning='STRING_LENGTH_MISMATCH_SAME_MPPT' if unequal_lengths else None,
            required=False,
        ))
        checks.append(_check(
            'module_model_consistency', 'Module model consistency on each MPPT',
            'UNVERIFIED' if mixed_models else 'PASS',
            actual='mixed_or_unresolved' if mixed_models else module.identity.model,
            method='A different named module requires its own electrical specification before compatibility can be proven.',
            confidence='LOW' if mixed_models else module.confidence,
            warning='MIXED_MODULE_MODELS_UNVERIFIED' if mixed_models else None,
            required=mixed_models,
        ))

    installed_dc_kw = None
    if rows and module.pmax_w is not None:
        installed_dc_kw = sum(
            r.string_count * r.modules_per_string * module.pmax_w / 1000.0 for r in rows
        )
    if installed_dc_kw is not None:
        if inverter.max_dc_power_kw is None:
            checks.append(_missing('dc_power_limit', 'Absolute inverter DC input power limit', 'max_dc_power_kw'))
        else:
            status = 'PASS' if _le(installed_dc_kw, inverter.max_dc_power_kw) else 'BLOCKED'
            margin = inverter.max_dc_power_kw - installed_dc_kw
            checks.append(_check(
                'dc_power_limit', 'Absolute inverter DC input power limit', status,
                actual=installed_dc_kw, required_max=inverter.max_dc_power_kw,
                unit='kW', margin=margin,
                margin_percent=_margin_percent(margin, inverter.max_dc_power_kw),
                method='Installed DC nameplate power <= manufacturer maximum DC input power.',
                evidence=_combine_evidence(
                    _evidence_for(module, 'pmax_w'), _evidence_for(inverter, 'max_dc_power_kw')
                ), confidence=_min_confidence([module.confidence, inverter.confidence]),
                blocker='PV_DC_POWER_EXCEEDS_INVERTER_MAX' if status == 'BLOCKED' else None,
            ))
        if inverter.rated_ac_power_kw is not None:
            ratio = installed_dc_kw / inverter.rated_ac_power_kw
            status, warning = 'PASS', None
            if req.dc_ac_preferred_min is not None and req.dc_ac_preferred_max is not None:
                if not _ge(ratio, req.dc_ac_preferred_min) or not _le(ratio, req.dc_ac_preferred_max):
                    status, warning = 'WARNING', 'HIGH_DC_AC_RATIO' if ratio > req.dc_ac_preferred_max else 'LOW_DC_AC_RATIO'
            checks.append(_check(
                'dc_ac_ratio', 'DC/AC ratio', status, actual=ratio,
                required_min=req.dc_ac_preferred_min, required_max=req.dc_ac_preferred_max,
                unit='ratio',
                method='DC_AC_ratio = installed_DC_kWp / rated_AC_kW; preferred range is caller-configured and not a universal hard limit.',
                evidence=_combine_evidence(
                    _evidence_for(module, 'pmax_w'), _evidence_for(inverter, 'rated_ac_power_kw')
                ), confidence=_min_confidence([module.confidence, inverter.confidence]),
                warning=warning, required=False,
            ))

    return _aggregate(module, inverter, checks, assumptions)
def _equipment_keys(identity: EquipmentIdentity) -> set[str]:
    keys = {
        normalize_identity(identity.model),
        normalize_identity(f'{identity.manufacturer} {identity.model}'),
    }
    if identity.catalog_id:
        keys.add(normalize_identity(identity.catalog_id))
    return keys


def _list_matches(values: list[str], identity: EquipmentIdentity) -> bool:
    targets = _equipment_keys(identity)
    return any(normalize_identity(value) in targets for value in values)


def battery_inverter_compatibility(
    db_path: str | Path, req: BatteryInverterCompatibilityRequest
) -> CompatibilityResult:
    battery = resolve_battery(db_path, req.battery)
    inverter = resolve_inverter(db_path, req.inverter)
    checks = _source_quality_checks(battery, 'battery') + _source_quality_checks(inverter, 'inverter')
    assumptions = []
    series, parallel = req.battery_series, req.battery_parallel

    for key, name, battery_value, inverter_limit, relation, blocker in (
        ('battery_min_voltage', 'Battery minimum stack voltage', battery.vmin_v, inverter.battery_voltage_min_v, 'ge', 'BATTERY_VOLTAGE_OUT_OF_RANGE'),
        ('battery_max_voltage', 'Battery maximum stack voltage', battery.vmax_v, inverter.battery_voltage_max_v, 'le', 'BATTERY_VOLTAGE_OUT_OF_RANGE'),
    ):
        if battery_value is None or inverter_limit is None:
            checks.append(_missing(key, name, 'battery voltage / inverter battery voltage window'))
            continue
        actual = battery_value * series
        ok = _ge(actual, inverter_limit) if relation == 'ge' else _le(actual, inverter_limit)
        margin = actual - inverter_limit if relation == 'ge' else inverter_limit - actual
        checks.append(_check(
            key, name, 'PASS' if ok else 'BLOCKED', actual=actual,
            required_min=inverter_limit if relation == 'ge' else None,
            required_max=inverter_limit if relation == 'le' else None,
            unit='V', margin=margin, margin_percent=_margin_percent(margin, inverter_limit),
            method='Battery stack voltage = per-unit voltage * series_count.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'vmin_v' if relation == 'ge' else 'vmax_v'),
                _evidence_for(inverter, 'battery_voltage_min_v' if relation == 'ge' else 'battery_voltage_max_v'),
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker=blocker if not ok else None,
        ))

    if battery.vnom_v is not None and inverter.battery_voltage_min_v is not None and inverter.battery_voltage_max_v is not None:
        nominal = battery.vnom_v * series
        nominal_ok = _ge(nominal, inverter.battery_voltage_min_v) and _le(nominal, inverter.battery_voltage_max_v)
        checks.append(_check(
            'battery_nominal_voltage', 'Battery nominal stack voltage',
            'PASS' if nominal_ok else 'WARNING', actual=nominal,
            required_min=inverter.battery_voltage_min_v,
            required_max=inverter.battery_voltage_max_v, unit='V',
            method='Nominal voltage is reported separately from absolute Vmin/Vmax compatibility.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'vnom_v'),
                _evidence_for(inverter, 'battery_voltage_min_v'),
                _evidence_for(inverter, 'battery_voltage_max_v'),
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
            warning='BATTERY_NOMINAL_VOLTAGE_MISMATCH' if not nominal_ok else None,
            required=False,
        ))
    if battery.series_limit is None:
        checks.append(_missing('battery_series_limit', 'Battery series connection limit', 'series_limit'))
    else:
        ok = series <= battery.series_limit
        checks.append(_check(
            'battery_series_limit', 'Battery series connection limit',
            'PASS' if ok else 'BLOCKED', actual=series,
            required_max=float(battery.series_limit), unit='count',
            margin=battery.series_limit - series,
            method='series_count <= manufacturer series_limit',
            evidence=_evidence_for(battery, 'series_limit'), confidence=battery.confidence,
            blocker='BATTERY_SERIES_LIMIT_EXCEEDED' if not ok else None,
        ))
    if battery.parallel_limit is None:
        checks.append(_missing('battery_parallel_limit', 'Battery parallel connection limit', 'parallel_limit'))
    else:
        ok = parallel <= battery.parallel_limit
        checks.append(_check(
            'battery_parallel_limit', 'Battery parallel connection limit',
            'PASS' if ok else 'BLOCKED', actual=parallel,
            required_max=float(battery.parallel_limit), unit='count',
            margin=battery.parallel_limit - parallel,
            method='parallel_count <= manufacturer parallel_limit',
            evidence=_evidence_for(battery, 'parallel_limit'), confidence=battery.confidence,
            blocker='BATTERY_PARALLEL_LIMIT_EXCEEDED' if not ok else None,
        ))

    charge_limit = battery.charge_current_max_a
    if charge_limit is None and battery.capacity_ah is not None and battery.charge_c_rate is not None:
        charge_limit = battery.capacity_ah * battery.charge_c_rate
        assumptions.append(CompatibilityAssumption(
            code='CHARGE_CURRENT_FROM_C_RATE',
            description='Battery charge-current limit derived from capacity_Ah * charge_C_rate.',
            source='DERIVED', confidence=battery.confidence,
        ))
    charge_limit = charge_limit * parallel if charge_limit is not None else None
    if charge_limit is None or inverter.charge_current_max_a is None:
        checks.append(_missing('battery_charge_current', 'Battery charge current compatibility', 'battery/inverter charge current'))
    else:
        ok = _ge(charge_limit, inverter.charge_current_max_a)
        margin = charge_limit - inverter.charge_current_max_a
        checks.append(_check(
            'battery_charge_current', 'Battery charge current compatibility',
            'PASS' if ok else 'BLOCKED', actual=charge_limit,
            required_min=inverter.charge_current_max_a, unit='A',
            margin=margin, margin_percent=_margin_percent(margin, inverter.charge_current_max_a),
            method='Available battery charge current = per-parallel-string limit * parallel_count; must cover inverter maximum charge current.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'charge_current_max_a'),
                _evidence_for(battery, 'charge_c_rate'),
                _evidence_for(inverter, 'charge_current_max_a'),
            ), assumptions=assumptions, confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BATTERY_CHARGE_CURRENT_INSUFFICIENT' if not ok else None,
        ))

    discharge_limit = battery.discharge_current_max_a or battery.continuous_current_a
    if discharge_limit is None and battery.capacity_ah is not None and battery.discharge_c_rate is not None:
        discharge_limit = battery.capacity_ah * battery.discharge_c_rate
        assumptions.append(CompatibilityAssumption(
            code='DISCHARGE_CURRENT_FROM_C_RATE',
            description='Battery discharge-current limit derived from capacity_Ah * discharge_C_rate.',
            source='DERIVED', confidence=battery.confidence,
        ))
    discharge_limit = discharge_limit * parallel if discharge_limit is not None else None
    if discharge_limit is None or inverter.discharge_current_max_a is None:
        checks.append(_missing('battery_discharge_current', 'Battery continuous discharge current compatibility', 'battery/inverter discharge current'))
    else:
        ok = _ge(discharge_limit, inverter.discharge_current_max_a)
        margin = discharge_limit - inverter.discharge_current_max_a
        checks.append(_check(
            'battery_discharge_current', 'Battery continuous discharge current compatibility',
            'PASS' if ok else 'BLOCKED', actual=discharge_limit,
            required_min=inverter.discharge_current_max_a, unit='A',
            margin=margin, margin_percent=_margin_percent(margin, inverter.discharge_current_max_a),
            method='Available battery discharge current = per-string limit * parallel_count.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'discharge_current_max_a'),
                _evidence_for(battery, 'continuous_current_a'),
                _evidence_for(inverter, 'discharge_current_max_a'),
            ), assumptions=assumptions, confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BATTERY_CONTINUOUS_CURRENT_INSUFFICIENT' if not ok else None,
        ))
    battery_cont_kw = battery.continuous_power_kw
    if battery_cont_kw is not None:
        battery_cont_kw *= series * parallel
    inverter_cont_kw = inverter.battery_discharge_power_max_kw
    if inverter_cont_kw is None and inverter.rated_ac_power_kw is not None and inverter.efficiency_fraction is not None:
        inverter_cont_kw = inverter.rated_ac_power_kw / inverter.efficiency_fraction
        assumptions.append(CompatibilityAssumption(
            code='BATTERY_SIDE_POWER_FROM_AC_AND_EFFICIENCY',
            description='Continuous inverter battery-side requirement derived as rated AC power / supplied inverter efficiency.',
            source='DERIVED', confidence=inverter.confidence,
        ))
    if battery_cont_kw is None or inverter_cont_kw is None:
        checks.append(_missing('battery_continuous_power', 'Battery continuous power compatibility', 'battery/inverter continuous power'))
    else:
        ok = _ge(battery_cont_kw, inverter_cont_kw)
        margin = battery_cont_kw - inverter_cont_kw
        checks.append(_check(
            'battery_continuous_power', 'Battery continuous power compatibility',
            'PASS' if ok else 'BLOCKED', actual=battery_cont_kw,
            required_min=inverter_cont_kw, unit='kW', margin=margin,
            margin_percent=_margin_percent(margin, inverter_cont_kw),
            method='Battery continuous power across configured units must cover inverter battery-side continuous requirement.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'continuous_power_kw'),
                _evidence_for(inverter, 'battery_discharge_power_max_kw'),
                _evidence_for(inverter, 'rated_ac_power_kw'),
                _evidence_for(inverter, 'efficiency_fraction'),
            ), assumptions=assumptions, confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BATTERY_CONTINUOUS_POWER_INSUFFICIENT' if not ok else None,
        ))

    battery_peak_kw = battery.peak_power_kw
    if battery_peak_kw is not None:
        battery_peak_kw *= series * parallel
    inverter_peak_kw = inverter.surge_power_kw
    if inverter_peak_kw is not None and inverter.efficiency_fraction is not None:
        inverter_peak_kw = inverter_peak_kw / inverter.efficiency_fraction
    if battery_peak_kw is None or inverter_peak_kw is None:
        checks.append(_missing('battery_peak_power', 'Battery peak power compatibility', 'battery peak power / inverter surge power', required=False))
    else:
        ok = _ge(battery_peak_kw, inverter_peak_kw)
        checks.append(_check(
            'battery_peak_power', 'Battery peak power compatibility',
            'PASS' if ok else 'BLOCKED', actual=battery_peak_kw,
            required_min=inverter_peak_kw, unit='kW',
            margin=battery_peak_kw - inverter_peak_kw,
            method='Configured battery peak power must cover inverter battery-side surge requirement.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'peak_power_kw'), _evidence_for(inverter, 'surge_power_kw')
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BATTERY_PEAK_POWER_INSUFFICIENT' if not ok else None,
            required=False,
        ))
        if inverter.surge_duration_s is not None:
            if battery.peak_duration_s is None:
                checks.append(_missing(
                    'battery_peak_duration', 'Battery peak duration compatibility',
                    'battery peak_duration_s', required=True,
                ))
            else:
                ok_duration = _ge(battery.peak_duration_s, inverter.surge_duration_s)
                checks.append(_check(
                    'battery_peak_duration', 'Battery peak duration compatibility',
                    'PASS' if ok_duration else 'BLOCKED',
                    actual=battery.peak_duration_s,
                    required_min=inverter.surge_duration_s, unit='s',
                    margin=battery.peak_duration_s - inverter.surge_duration_s,
                    method='Battery peak-power duration must be at least the inverter surge-duration requirement.',
                    evidence=_combine_evidence(
                        _evidence_for(battery, 'peak_duration_s'),
                        _evidence_for(inverter, 'surge_duration_s'),
                    ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
                    blocker='BATTERY_PEAK_DURATION_INSUFFICIENT' if not ok_duration else None,
                ))
    battery_charge_kw = battery.charge_power_max_kw
    if battery_charge_kw is not None:
        battery_charge_kw *= series * parallel
    elif battery.vnom_v is not None and charge_limit is not None:
        battery_charge_kw = battery.vnom_v * series * charge_limit / 1000.0
        assumptions.append(CompatibilityAssumption(
            code='CHARGE_POWER_FROM_NOMINAL_VOLTAGE_CURRENT',
            description='Battery charge power derived from nominal stack voltage and allowable charge current.',
            source='DERIVED', confidence=battery.confidence,
        ))
    inverter_charge_kw = inverter.battery_charge_power_max_kw
    if inverter_charge_kw is None and inverter.charge_current_max_a is not None and battery.vnom_v is not None:
        inverter_charge_kw = inverter.charge_current_max_a * battery.vnom_v * series / 1000.0
    if battery_charge_kw is None or inverter_charge_kw is None:
        checks.append(_missing('battery_charge_power', 'Battery charge power compatibility', 'battery/inverter charge power', required=False))
    else:
        ok = _ge(battery_charge_kw, inverter_charge_kw)
        checks.append(_check(
            'battery_charge_power', 'Battery charge power compatibility',
            'PASS' if ok else 'BLOCKED', actual=battery_charge_kw,
            required_min=inverter_charge_kw, unit='kW',
            margin=battery_charge_kw - inverter_charge_kw,
            method='Battery maximum charge power must cover inverter maximum battery charging power.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'charge_power_max_kw'),
                _evidence_for(inverter, 'battery_charge_power_max_kw'),
            ), assumptions=assumptions,
            confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BATTERY_CHARGE_POWER_INSUFFICIENT' if not ok else None,
            required=False,
        ))

    if battery.capacity_ah is not None and inverter.charge_current_max_a is not None and battery.charge_c_rate is not None:
        actual_c = inverter.charge_current_max_a / (battery.capacity_ah * parallel)
        ok = _le(actual_c, battery.charge_c_rate)
        checks.append(_check(
            'battery_charge_c_rate', 'Battery charge C-rate compatibility',
            'PASS' if ok else 'BLOCKED', actual=actual_c,
            required_max=battery.charge_c_rate, unit='C',
            method='C_rate = inverter_charge_current / total_parallel_capacity_Ah',
            evidence=_combine_evidence(
                _evidence_for(battery, 'capacity_ah'), _evidence_for(battery, 'charge_c_rate'),
                _evidence_for(inverter, 'charge_current_max_a'),
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BATTERY_CHARGE_C_RATE_EXCEEDED' if not ok else None,
        ))
    if battery.capacity_ah is not None and inverter.discharge_current_max_a is not None and battery.discharge_c_rate is not None:
        actual_c = inverter.discharge_current_max_a / (battery.capacity_ah * parallel)
        ok = _le(actual_c, battery.discharge_c_rate)
        checks.append(_check(
            'battery_discharge_c_rate', 'Battery discharge C-rate compatibility',
            'PASS' if ok else 'BLOCKED', actual=actual_c,
            required_max=battery.discharge_c_rate, unit='C',
            method='C_rate = inverter_discharge_current / total_parallel_capacity_Ah',
            evidence=_combine_evidence(
                _evidence_for(battery, 'capacity_ah'), _evidence_for(battery, 'discharge_c_rate'),
                _evidence_for(inverter, 'discharge_current_max_a'),
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BATTERY_DISCHARGE_C_RATE_EXCEEDED' if not ok else None,
        ))
    if inverter.supported_battery_chemistries:
        if battery.chemistry is None:
            checks.append(_missing('battery_chemistry', 'Battery chemistry compatibility', 'battery chemistry'))
        else:
            allowed = {normalize_identity(x) for x in inverter.supported_battery_chemistries}
            ok = normalize_identity(battery.chemistry) in allowed
            checks.append(_check(
                'battery_chemistry', 'Battery chemistry compatibility',
                'PASS' if ok else 'BLOCKED', actual=battery.chemistry,
                method='Battery chemistry must be present in inverter manufacturer-supported chemistry list.',
                evidence=_combine_evidence(
                    _evidence_for(battery, 'chemistry'),
                    _evidence_for(inverter, 'supported_battery_chemistries'),
                ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
                blocker='BATTERY_CHEMISTRY_UNSUPPORTED' if not ok else None,
            ))

    protocols = {
        'CAN': (battery.can_supported, inverter.can_supported),
        'RS485': (battery.rs485_supported, inverter.rs485_supported),
        'MODBUS': (battery.modbus_supported, inverter.modbus_supported),
    }
    common = [name for name, (b, i) in protocols.items() if b is True and i is True]
    known_battery = any(b is True for b, _ in protocols.values())
    known_inverter = any(i is True for _, i in protocols.values())
    if common:
        checks.append(_check(
            'bms_physical_interface', 'BMS physical/interface compatibility',
            'PASS', actual=common,
            method='At least one explicitly supported communication interface is common to battery and inverter.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'can_supported'), _evidence_for(battery, 'rs485_supported'),
                _evidence_for(battery, 'modbus_supported'), _evidence_for(inverter, 'can_supported'),
                _evidence_for(inverter, 'rs485_supported'), _evidence_for(inverter, 'modbus_supported'),
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
        ))
    elif known_battery and known_inverter:
        checks.append(_check(
            'bms_physical_interface', 'BMS physical/interface compatibility',
            'BLOCKED', actual=[],
            method='No explicitly supported communication interface is common.',
            confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='BMS_PROTOCOL_UNSUPPORTED',
        ))
    else:
        checks.append(_missing(
            'bms_physical_interface', 'BMS physical/interface compatibility',
            'battery/inverter communication interface',
        ))

    incompatible = (
        _list_matches(battery.incompatible_inverters, inverter.identity)
        or _list_matches(inverter.incompatible_batteries, battery.identity)
    )
    approved = (
        _list_matches(battery.compatible_inverters, inverter.identity)
        or _list_matches(inverter.approved_batteries, battery.identity)
    )
    if incompatible:
        checks.append(_check(
            'manufacturer_approved_compatibility', 'Manufacturer approved compatibility',
            'BLOCKED', actual='explicitly_incompatible',
            method='Explicit manufacturer incompatibility overrides generic electrical/interface compatibility.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'incompatible_inverters'),
                _evidence_for(inverter, 'incompatible_batteries'),
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
            blocker='MANUFACTURER_INCOMPATIBLE',
        ))
    elif approved:
        checks.append(_check(
            'manufacturer_approved_compatibility', 'Manufacturer approved compatibility',
            'PASS', actual='approved',
            method='At least one manufacturer-side approved compatibility list names the exact counterpart.',
            evidence=_combine_evidence(
                _evidence_for(battery, 'compatible_inverters'),
                _evidence_for(inverter, 'approved_batteries'),
            ), confidence=_min_confidence([battery.confidence, inverter.confidence]),
        ))
    else:
        checks.append(_check(
            'manufacturer_approved_compatibility', 'Manufacturer approved compatibility',
            'WARNING', actual='not_evidenced',
            method='Electrical/interface compatibility alone is not treated as manufacturer protocol approval.',
            evidence=_combine_evidence(battery.evidence, inverter.evidence),
            confidence='LOW', warning='MISSING_APPROVED_COMPATIBILITY_LIST',
        ))

    firmware_known = bool(
        inverter.minimum_bms_firmware or battery.minimum_inverter_firmware
        or inverter.protocol_version or battery.protocol_version
    )
    checks.append(_check(
        'firmware_dependency', 'Firmware/protocol version dependency',
        'WARNING' if firmware_known else 'PASS',
        actual={
            'minimum_bms_firmware': inverter.minimum_bms_firmware,
            'minimum_inverter_firmware': battery.minimum_inverter_firmware,
            'inverter_protocol_version': inverter.protocol_version,
            'battery_protocol_version': battery.protocol_version,
            'provided_inverter_firmware': req.inverter_firmware,
            'provided_bms_firmware': req.bms_firmware,
        },
        method='Foundation-only firmware fields are surfaced but semantic version compatibility is not inferred.',
        confidence='UNKNOWN', warning='FIRMWARE_COMPATIBILITY_UNVERIFIED' if firmware_known else None,
        required=False,
    ))

    return _aggregate(battery, inverter, checks, assumptions)


def system_compatibility(
    db_path: str | Path, req: SystemCompatibilityRequest
) -> dict:
    module_result = (
        module_inverter_compatibility(db_path, req.module_inverter)
        if req.module_inverter is not None else None
    )
    battery_result = (
        battery_inverter_compatibility(db_path, req.battery_inverter)
        if req.battery_inverter is not None else None
    )
    statuses = [
        r.overall_status for r in (module_result, battery_result) if r is not None
    ]
    if 'BLOCKED' in statuses:
        overall = 'BLOCKED'
    elif 'UNVERIFIED' in statuses:
        overall = 'UNVERIFIED'
    elif 'WARNING' in statuses:
        overall = 'WARNING'
    else:
        overall = 'PASS'
    return {
        'overall_status': overall,
        'module_inverter': module_result.model_dump(mode='json') if module_result else None,
        'battery_inverter': battery_result.model_dump(mode='json') if battery_result else None,
        'calculated_at': datetime.now(timezone.utc).isoformat(),
        'engine_version': ENGINE_VERSION,
        'side_effects': 'NONE_READ_ONLY_CALCULATION',
    }

def motor_start_compatibility(
    db_path: str | Path, req: MotorStartCompatibilityRequest
) -> MotorStartCompatibilityResult:
    surge = req.motor_surge
    inverter = resolve_inverter(db_path, req.inverter)
    battery = resolve_battery(db_path, req.battery) if req.battery is not None else None
    checks = _source_quality_checks(inverter, 'inverter')
    if battery is not None:
        checks += _source_quality_checks(battery, 'battery')

    motor_conf = _min_confidence([e.confidence for e in surge.evidence])
    motor_verified = all(
        e.verification_status == 'VERIFIED' for e in surge.evidence
    )
    if not motor_verified:
        checks.append(_check(
            'motor_start_source_verification', 'Motor starting data verification',
            'WARNING', actual='UNVERIFIED',
            method='Motor starting parameters require explicit provenance before VERIFIED compatibility.',
            evidence=surge.evidence, confidence=motor_conf,
            warning='UNVERIFIED_DATASHEET', required=False,
        ))

    if inverter.surge_apparent_power_kva is None:
        checks.append(_check(
            'inverter_surge_kva', 'Inverter apparent surge capacity',
            'UNVERIFIED', actual=surge.starting_kva,
            method='Motor starting kVA must be checked against a manufacturer surge kVA limit.',
            evidence=surge.evidence, confidence='UNKNOWN',
            warning='INVERTER_SURGE_KVA_UNVERIFIED',
        ))
    else:
        margin = inverter.surge_apparent_power_kva - surge.starting_kva
        ok = _ge(inverter.surge_apparent_power_kva, surge.starting_kva)
        checks.append(_check(
            'inverter_surge_kva', 'Inverter apparent surge capacity',
            'PASS' if ok else 'BLOCKED',
            actual=surge.starting_kva,
            required_max=inverter.surge_apparent_power_kva,
            unit='kVA', margin=margin,
            margin_percent=_margin_percent(margin, inverter.surge_apparent_power_kva),
            method='Motor starting apparent power <= inverter explicit surge apparent-power rating.',
            evidence=_combine_evidence(
                surge.evidence, _evidence_for(inverter, 'surge_apparent_power_kva')
            ),
            confidence=_min_confidence([motor_conf, inverter.confidence]),
            blocker='INVERTER_SURGE_KVA_INSUFFICIENT' if not ok else None,
        ))

    if inverter.surge_duration_s is None:
        checks.append(_check(
            'inverter_surge_duration', 'Inverter surge-duration capability',
            'UNVERIFIED', actual=surge.duration_s,
            method='Motor start duration requires an explicit inverter surge-duration rating.',
            evidence=surge.evidence, confidence='UNKNOWN',
            warning='INVERTER_SURGE_DURATION_UNVERIFIED',
        ))
    else:
        margin = inverter.surge_duration_s - surge.duration_s
        ok = _ge(inverter.surge_duration_s, surge.duration_s)
        checks.append(_check(
            'inverter_surge_duration', 'Inverter surge-duration capability',
            'PASS' if ok else 'BLOCKED', actual=surge.duration_s,
            required_max=inverter.surge_duration_s, unit='s',
            margin=margin,
            margin_percent=_margin_percent(margin, inverter.surge_duration_s),
            method='Motor start duration <= inverter explicit surge duration.',
            evidence=_combine_evidence(
                surge.evidence, _evidence_for(inverter, 'surge_duration_s')
            ),
            confidence=_min_confidence([motor_conf, inverter.confidence]),
            blocker='INVERTER_SURGE_DURATION_INSUFFICIENT' if not ok else None,
        ))
    if surge.starting_kw is None:
        checks.append(_check(
            'inverter_surge_kw', 'Inverter active surge power',
            'WARNING', actual=None,
            method='Starting kW is not inferred from kVA without a supplied starting power factor.',
            evidence=surge.evidence, confidence=motor_conf,
            warning='MOTOR_START_ACTIVE_POWER_UNVERIFIED', required=False,
        ))
    elif inverter.surge_power_kw is None:
        checks.append(_missing(
            'inverter_surge_kw', 'Inverter active surge power',
            'inverter surge_power_kw',
        ))
    else:
        margin = inverter.surge_power_kw - surge.starting_kw
        ok = _ge(inverter.surge_power_kw, surge.starting_kw)
        checks.append(_check(
            'inverter_surge_kw', 'Inverter active surge power',
            'PASS' if ok else 'BLOCKED', actual=surge.starting_kw,
            required_max=inverter.surge_power_kw, unit='kW',
            margin=margin, margin_percent=_margin_percent(
                margin, inverter.surge_power_kw
            ),
            method='Motor starting active power <= inverter explicit active surge rating.',
            evidence=_combine_evidence(
                surge.evidence, _evidence_for(inverter, 'surge_power_kw')
            ),
            confidence=_min_confidence([motor_conf, inverter.confidence]),
            blocker='INVERTER_SURGE_KVA_INSUFFICIENT' if not ok else None,
        ))

    if battery is not None:
        if surge.starting_kw is None:
            checks.append(_check(
                'battery_motor_start_power', 'Battery motor-start peak power',
                'UNVERIFIED', actual=None,
                method='Battery active peak power cannot be checked from motor kVA without starting PF/kW.',
                evidence=surge.evidence, confidence='UNKNOWN',
                warning='MOTOR_START_ACTIVE_POWER_UNVERIFIED',
            ))
        elif inverter.efficiency_fraction is None:
            checks.append(_missing(
                'battery_motor_start_power', 'Battery motor-start peak power',
                'inverter efficiency_fraction',
            ))
        elif battery.peak_power_kw is None:
            checks.append(_missing(
                'battery_motor_start_power', 'Battery motor-start peak power',
                'battery peak_power_kw',
            ))
        else:
            required_dc_kw = surge.starting_kw / inverter.efficiency_fraction
            available_kw = (
                battery.peak_power_kw * req.battery_series * req.battery_parallel
            )
            margin = available_kw - required_dc_kw
            ok = _ge(available_kw, required_dc_kw)
            checks.append(_check(
                'battery_motor_start_power', 'Battery motor-start peak power',
                'PASS' if ok else 'BLOCKED', actual=available_kw,
                required_min=required_dc_kw, unit='kW',
                margin=margin,
                margin_percent=_margin_percent(margin, required_dc_kw),
                method='Required battery-side active power = motor starting kW / supplied inverter efficiency; available peak power scales by configured battery units.',
                evidence=_combine_evidence(
                    surge.evidence,
                    _evidence_for(inverter, 'efficiency_fraction'),
                    _evidence_for(battery, 'peak_power_kw'),
                ),
                confidence=_min_confidence(
                    [motor_conf, inverter.confidence, battery.confidence]
                ),
                blocker='BATTERY_MOTOR_START_POWER_INSUFFICIENT' if not ok else None,
            ))

        if battery.peak_duration_s is None:
            checks.append(_missing(
                'battery_motor_start_duration',
                'Battery peak-power duration',
                'battery peak_duration_s',
            ))
        else:
            margin = battery.peak_duration_s - surge.duration_s
            ok = _ge(battery.peak_duration_s, surge.duration_s)
            checks.append(_check(
                'battery_motor_start_duration', 'Battery peak-power duration',
                'PASS' if ok else 'BLOCKED', actual=battery.peak_duration_s,
                required_min=surge.duration_s, unit='s', margin=margin,
                method='Battery peak-power duration >= motor start duration.',
                evidence=_combine_evidence(
                    surge.evidence, _evidence_for(battery, 'peak_duration_s')
                ),
                confidence=_min_confidence([motor_conf, battery.confidence]),
                blocker='BATTERY_PEAK_DURATION_INSUFFICIENT' if not ok else None,
            ))
        if (
            surge.starting_kw is None
            or inverter.efficiency_fraction is None
            or battery.vmin_v is None
            or battery.peak_current_a is None
        ):
            checks.append(_check(
                'battery_motor_start_current', 'Battery motor-start peak current',
                'UNVERIFIED', actual=None,
                method='Peak DC current requires motor starting kW, inverter efficiency, battery Vmin and battery peak-current limit.',
                evidence=_combine_evidence(surge.evidence, battery.evidence),
                confidence='UNKNOWN',
                warning='BATTERY_MOTOR_START_CURRENT_UNVERIFIED',
            ))
        else:
            stack_vmin = battery.vmin_v * req.battery_series
            required_dc_kw = surge.starting_kw / inverter.efficiency_fraction
            required_a = required_dc_kw * 1000.0 / stack_vmin
            available_a = battery.peak_current_a * req.battery_parallel
            margin = available_a - required_a
            ok = _ge(available_a, required_a)
            checks.append(_check(
                'battery_motor_start_current', 'Battery motor-start peak current',
                'PASS' if ok else 'BLOCKED', actual=available_a,
                required_min=required_a, unit='A', margin=margin,
                margin_percent=_margin_percent(margin, required_a),
                method='Required DC peak current = (motor starting kW / inverter efficiency) / battery stack Vmin.',
                evidence=_combine_evidence(
                    surge.evidence,
                    _evidence_for(inverter, 'efficiency_fraction'),
                    _evidence_for(battery, 'vmin_v'),
                    _evidence_for(battery, 'peak_current_a'),
                ),
                confidence=_min_confidence(
                    [motor_conf, inverter.confidence, battery.confidence]
                ),
                blocker='BATTERY_MOTOR_START_CURRENT_INSUFFICIENT' if not ok else None,
            ))

    blockers = list(dict.fromkeys(c.blocker for c in checks if c.blocker))
    warnings = list(dict.fromkeys(c.warning for c in checks if c.warning))
    required_unverified = any(
        c.required and c.status == 'UNVERIFIED' for c in checks
    )
    if blockers:
        overall = 'BLOCKED'
    elif required_unverified:
        overall = 'UNVERIFIED'
    elif any(c.status == 'WARNING' for c in checks):
        overall = 'WARNING'
    else:
        overall = 'PASS'

    equipment_verified = inverter.verification_status == 'VERIFIED'
    if battery is not None:
        equipment_verified = (
            equipment_verified and battery.verification_status == 'VERIFIED'
        )
    if required_unverified:
        level = 'UNVERIFIED'
    elif equipment_verified and motor_verified:
        level = 'VERIFIED'
    else:
        level = 'PARTIAL'
    confidence_values = [motor_conf, inverter.confidence]
    if battery is not None:
        confidence_values.append(battery.confidence)
    confidence_values += [c.confidence for c in checks if c.required]
    return MotorStartCompatibilityResult(
        motor_id=surge.motor_id, inverter=inverter.identity,
        battery=battery.identity if battery is not None else None,
        overall_status=overall, checks=checks, blockers=blockers,
        warnings=warnings, verification_level=level,
        confidence=_min_confidence(confidence_values),
        calculated_at=datetime.now(timezone.utc),
        engine_version=ENGINE_VERSION,
    )
