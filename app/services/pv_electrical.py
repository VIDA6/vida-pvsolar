import math

from ..engineering_models import InverterCompatibilityInput, StringSizingInput
from .engineering_common import check, compare, report


def corrected(voltage, coefficient, unit, reference, temperature):
    if any(x is None for x in (voltage, coefficient, unit, reference, temperature)):
        return None
    result = voltage * (1 + coefficient / 100 * (temperature - reference)) if unit == 'percent_per_c' else voltage + coefficient * (temperature - reference)
    if result <= 0 or not math.isfinite(result):
        raise ValueError('Temperature correction produces invalid voltage')
    return result


def _voltages(data):
    m = data.module
    args = (m.coefficient_unit, m.reference_temperature_c)
    voc_cold = corrected(m.voc_v, m.voc_temperature_coefficient, *args, data.minimum_cell_temperature_c)
    voc_hot = corrected(m.voc_v, m.voc_temperature_coefficient, *args, data.maximum_cell_temperature_c)
    vmp_cold = corrected(m.vmp_v, m.vmp_temperature_coefficient, *args, data.minimum_cell_temperature_c)
    vmp_hot = corrected(m.vmp_v, m.vmp_temperature_coefficient, *args, data.maximum_cell_temperature_c)
    for voc, vmp in ((voc_cold, vmp_cold), (voc_hot, vmp_hot)):
        if voc is not None and vmp is not None and vmp >= voc:
            raise ValueError('Temperature-corrected Vmp must remain below Voc')
    return voc_cold, voc_hot, vmp_cold, vmp_hot


def size_strings(data: StringSizingInput):
    m, inv = data.module, data.inverter
    vc, vh, mc, mh = _voltages(data)
    voc_max = max(vc, vh) if vc is not None and vh is not None else None
    vmp_min = min(mc, mh) if mc is not None and mh is not None else None
    vmp_max = max(mc, mh) if mc is not None and mh is not None else None
    max_dc = math.floor(inv.max_dc_voltage_v / voc_max) if inv.max_dc_voltage_v and voc_max else None
    min_mppt = math.ceil(inv.mppt_min_voltage_v / vmp_min) if inv.mppt_min_voltage_v and vmp_min else None
    max_mppt = math.floor(inv.mppt_max_voltage_v / vmp_max) if inv.mppt_max_voltage_v and vmp_max else None
    low = max(1, min_mppt) if min_mppt is not None else None
    high = min(max_dc, max_mppt) if max_dc is not None and max_mppt is not None else None
    complete = low is not None and high is not None
    checks = [check('string_length_interval', 'FAIL' if complete and low > high else 'PASS' if complete else 'NOT_CHECKED',
                    {'min': low, 'max': high}, reason='No valid string length' if complete and low > high else 'Interval requires all voltage limits and temperature coefficients')]
    n = data.modules_per_string
    string_voc = n * voc_max if n is not None and voc_max is not None else None
    string_vmin = n * vmp_min if n is not None and vmp_min is not None else None
    string_vmax = n * vmp_max if n is not None and vmp_max is not None else None
    checks.extend([
        compare('maximum_voc', string_voc, inv.max_dc_voltage_v),
        compare('mppt_minimum_voltage', string_vmin, inv.mppt_min_voltage_v, minimum=True),
        compare('mppt_maximum_voltage', string_vmax, inv.mppt_max_voltage_v),
    ])
    scope_known = inv.current_limit_scope is not None
    p = data.parallel_strings
    imp = p * m.imp_a if p is not None and m.imp_a is not None else None
    isc = p * m.isc_a if p is not None and m.isc_a is not None else None
    checks.extend([compare('inverter_input_current', imp, inv.max_input_current_a if scope_known else None),
                   compare('inverter_short_circuit_current', isc, inv.max_short_circuit_current_a if scope_known else None)])
    current_max = math.floor(inv.max_input_current_a / m.imp_a) if scope_known and inv.max_input_current_a and m.imp_a else None
    short_max = math.floor(inv.max_short_circuit_current_a / m.isc_a) if scope_known and inv.max_short_circuit_current_a and m.isc_a else None
    limits = [x for x in (current_max, short_max) if x is not None]
    warnings = []
    if any(x is not None and x > 0 for x in (m.voc_temperature_coefficient, m.vmp_temperature_coefficient)):
        warnings.append('Positive voltage temperature coefficient supplied; both temperature endpoints are checked.')
        checks.append(check('coefficient_sign', 'WARNING', reason=warnings[-1]))
    return report(data, {
        'voc_at_tmin_v': vc, 'voc_at_tmax_v': vh, 'vmp_at_tmin_v': mc, 'vmp_at_tmax_v': mh,
        'max_modules_by_dc_voltage': max_dc, 'min_modules_by_mppt': min_mppt,
        'max_modules_by_mppt': max_mppt,
        'valid_string_length_interval': {'min': low, 'max': high} if complete and low <= high else None,
        'string_max_voc_v': string_voc, 'string_operating_voltage_min_v': string_vmin,
        'string_operating_voltage_max_v': string_vmax, 'string_imp_a': m.imp_a, 'string_isc_a': m.isc_a,
        'connected_imp_a': imp, 'connected_isc_a': isc,
        'max_parallel_strings_by_operating_current': current_max,
        'max_parallel_strings_by_short_circuit_current': short_max,
        'max_parallel_strings_from_known_limits': min(limits) if limits else None,
        'current_limit_scope': inv.current_limit_scope,
    }, checks, ['V(T) = Vref * (1 + beta_percent/100 * (T-Tref)) OR Vref + beta_volt * (T-Tref)',
                'Nmin = ceil(MPPTmin / min(Vmp(T)))', 'Nmax = min(floor(Vdcmax/max(Voc(T))), floor(MPPTmax/max(Vmp(T))))',
                'Iparallel = Nparallel * Imodule'],
        ['Temperatures are cell temperatures, not unadjusted ambient temperatures.',
         'Current uses supplied module values; no irradiance, bifacial, tolerance or current-temperature uplift is invented.'], warnings,
        ['Current checks are provisional unless caller-supplied currents include applicable design factors.',
         'Missing Vmp coefficient prevents a verified MPPT interval; Voc coefficient is never substituted.'])


def inverter_compatibility(data: InverterCompatibilityInput):
    base = size_strings(StringSizingInput.model_validate(data.model_dump(exclude={
        'strings_per_mppt', 'pv_dc_nominal_power_kw', 'dc_ac_ratio_min', 'dc_ac_ratio_max'})))
    checks = [c for c in base['checks'] if c['category'] not in {'inverter_input_current', 'inverter_short_circuit_current'}]
    inv, m, strings = data.inverter, data.module, data.strings_per_mppt
    total = sum(strings) if strings is not None else None
    occupied = sum(x > 0 for x in strings) if strings is not None else None
    checks.append(check('string_count', 'NOT_CHECKED' if total is None else 'PASS' if total > 0 else 'FAIL', total,
                        reason='At least one connected string required'))
    checks.append(compare('mppt_count', len(strings) if strings is not None else None, inv.mppt_count))
    checks.append(compare('input_count', total, inv.input_count))
    checks.append(compare('strings_per_mppt', max(strings) if strings else None, inv.inputs_per_mppt))
    utilization = None if inv.mppt_count is None or occupied is None else occupied / inv.mppt_count
    checks.append(check('mppt_input_utilization', 'NOT_CHECKED' if utilization is None else 'WARNING' if utilization < 1 else 'PASS' if utilization == 1 else 'FAIL',
                        utilization, 1, 'Unused MPPT channels are a utilization warning, not an electrical failure'))
    count_for_limit = None if strings is None or inv.current_limit_scope is None else max(strings) if inv.current_limit_scope == 'per_mppt' else total
    imp = count_for_limit * m.imp_a if count_for_limit is not None and m.imp_a is not None else None
    isc = count_for_limit * m.isc_a if count_for_limit is not None and m.isc_a is not None else None
    checks.extend([compare('inverter_input_current', imp, inv.max_input_current_a),
                   compare('inverter_short_circuit_current', isc, inv.max_short_circuit_current_a)])
    derived_power = total * data.modules_per_string * m.power_w / 1000 if total is not None and data.modules_per_string and m.power_w else None
    power = data.pv_dc_nominal_power_kw if data.pv_dc_nominal_power_kw is not None else derived_power
    if derived_power is not None and data.pv_dc_nominal_power_kw is not None:
        checks.append(check('dc_power_consistency', 'PASS' if math.isclose(derived_power, power, rel_tol=0.01) else 'FAIL', power, derived_power,
                            'Declared DC power must agree with module count and nameplate power within 1%'))
    checks.append(compare('pv_dc_power', power, inv.max_dc_power_kw))
    checks.append(check('inverter_ac_nominal_power', 'PASS' if inv.ac_nominal_power_kw is not None else 'NOT_CHECKED', inv.ac_nominal_power_kw,
                        reason='Caller-supplied nameplate AC capacity; ambient derating is not evaluated'))
    ratio = power / inv.ac_nominal_power_kw if power is not None and inv.ac_nominal_power_kw else None
    ratio_checked = ratio is not None and data.dc_ac_ratio_min is not None and data.dc_ac_ratio_max is not None
    checks.append(check('dc_ac_ratio', 'NOT_CHECKED' if not ratio_checked else 'PASS' if data.dc_ac_ratio_min <= ratio <= data.dc_ac_ratio_max else 'WARNING',
                        ratio, {'min': data.dc_ac_ratio_min, 'max': data.dc_ac_ratio_max}, 'Compare against caller-selected design range; no universal ideal ratio'))
    return report(data, {**base['result'], 'total_strings': total, 'pv_dc_nominal_power_kw': power,
                        'dc_ac_ratio': ratio, 'total_connected_imp_a': total * m.imp_a if total is not None and m.imp_a is not None else None,
                        'total_connected_isc_a': total * m.isc_a if total is not None and m.isc_a is not None else None},
                  checks, base['equations'] + ['DC/AC = Pdc_nameplate / Pac_nameplate'],
                  base['assumptions'] + ['One direct-connected string per physical input; external combiners require a separate assessment.',
                                        'strings_per_mppt is an ordered list, including zero for unused channels; strings share the supplied module/string specification.'],
                  base['warnings'], base['limitations'])
