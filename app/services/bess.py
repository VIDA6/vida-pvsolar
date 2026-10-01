import math

from ..engineering_models import BessSizingInput
from .engineering_common import check, compare, report


def size_bess(data: BessSizingInput):
    requirements = [data.required_energy_kwh] if data.required_energy_kwh is not None else []
    if data.peak_power_kw is not None and data.autonomy_hours is not None:
        requirements.append(data.peak_power_kw * data.autonomy_hours)
    usable = max(requirements) if requirements else None
    nominal = usable / (data.usable_dod * data.discharge_efficiency) if usable is not None and data.usable_dod and data.discharge_efficiency else None
    reserved = nominal * (1 + data.reserve_fraction) if nominal is not None else None
    power_energy = data.peak_power_kw / data.max_c_rate if data.peak_power_kw and data.max_c_rate else None
    target = max(reserved, power_energy or 0) if reserved is not None else None
    quantity = math.ceil(target / data.battery_module_energy_kwh) if target is not None and data.battery_module_energy_kwh else None
    if quantity is not None and data.peak_power_kw and data.module_max_continuous_power_kw:
        quantity = max(quantity, math.ceil(data.peak_power_kw / data.module_max_continuous_power_kw))
    checks, warnings = [], []
    series = parallel = None
    voltage_status = 'NOT_CHECKED'
    voltage_reason = 'Manufacturer series, parallel and BMS compatibility limits are required'
    if data.nominal_system_voltage_v is not None and data.battery_module_voltage_v is not None:
        ratio = data.nominal_system_voltage_v / data.battery_module_voltage_v
        if not math.isclose(ratio, round(ratio), abs_tol=1e-9) or ratio < 1:
            voltage_status, voltage_reason = 'FAIL', 'Nominal voltage ratio is not a positive integer; no direct arrangement'
        elif data.bms_compatible is False:
            voltage_status, voltage_reason = 'FAIL', 'Caller reports incompatible BMS'
        elif ratio > 1 and data.series_connection_supported is False:
            voltage_status, voltage_reason = 'FAIL', 'Required series connection is explicitly unsupported'
        elif ratio > 1 and data.max_modules_in_series is not None and ratio > data.max_modules_in_series:
            voltage_status, voltage_reason = 'FAIL', 'Series count exceeds manufacturer limit'
        elif quantity is not None and data.bms_compatible is True and data.max_parallel_strings is not None:
            series_permitted = ratio == 1 or (data.series_connection_supported is True and data.max_modules_in_series is not None)
            if series_permitted:
                proposed_series = round(ratio)
                proposed_parallel = math.ceil(quantity / proposed_series)
                if proposed_parallel > data.max_parallel_strings:
                    voltage_status, voltage_reason = 'FAIL', 'Parallel count exceeds manufacturer limit'
                else:
                    series, parallel = proposed_series, proposed_parallel
                    quantity = series * parallel
                    voltage_status, voltage_reason = 'PASS', 'Nominal arrangement fits caller-supplied connection and BMS limits; operating voltage window remains unverified'
    installed = quantity * data.battery_module_energy_kwh if quantity is not None else None
    actual_usable = installed * data.usable_dod * data.discharge_efficiency if installed is not None and data.usable_dod and data.discharge_efficiency else None
    checks.append(compare('battery_usable_energy', actual_usable, usable * (1 + data.reserve_fraction) if usable is not None else None, minimum=True))
    checks.append(check('battery_energy_sizing', 'PASS' if reserved is not None else 'NOT_CHECKED', reserved,
                        reason='Explicit DoD and discharge efficiency required; round-trip efficiency cannot identify discharge efficiency'))
    powers = []
    if quantity is not None and data.module_max_continuous_power_kw:
        powers.append(quantity * data.module_max_continuous_power_kw)
    if installed is not None and data.max_c_rate:
        powers.append(installed * data.max_c_rate)
    available_power = min(powers) if powers else None
    checks.append(compare('battery_power', available_power, data.peak_power_kw, minimum=True))
    checks.append(check('bess_voltage_compatibility', voltage_status,
                        {'series': series, 'parallel': parallel}, data.nominal_system_voltage_v, voltage_reason))
    if data.round_trip_efficiency is not None and data.discharge_efficiency is None:
        warnings.append('Round-trip efficiency supplied without discharge efficiency: energy capacity NOT_CHECKED.')
    if voltage_status == 'NOT_CHECKED':
        warnings.append(voltage_reason)
    return report(data, {'usable_energy_requirement_kwh': usable, 'nominal_energy_requirement_kwh': nominal,
                         'reserve_adjusted_energy_kwh': reserved, 'power_adjusted_energy_kwh': target,
                         'required_discharge_power_kw': data.peak_power_kw, 'approximate_module_quantity': quantity,
                         'installed_nominal_energy_kwh': installed, 'installed_usable_energy_kwh': actual_usable,
                         'available_continuous_power_kw': available_power,
                         'arrangement': {'series': series, 'parallel': parallel} if series is not None else None}, checks,
                  ['Eusable = max(explicit_energy, peak_power * autonomy_hours)',
                   'Enominal = Eusable / (DoD * discharge_efficiency)',
                   'Ereserve = Enominal * (1 + reserve)', 'C_rate_power_kW = nominal_energy_kWh * C_rate_per_hour'],
                  ['Reserve is added as capacity overhead and defaults to zero.',
                   'If autonomy is used, peak power is conservatively sustained for the entire autonomy period.',
                   'C-rate and module power limits refer to continuous DC discharge; peak_power_kw uses the same basis.'], warnings,
                  ['No arbitrary HV, series, BMS, inverter operating-voltage-window or manufacturer compatibility is inferred.',
                   'Module quantity is an energy/power lower bound until a valid arrangement is established.'])
