import math

from ..engineering_models import SystemSizingInput
from .engineering_common import check, compare, report


def size_system(data: SystemSizingInput):
    checks, candidates, missing = [], [], []
    annual = data.required_annual_energy_kwh
    if data.required_daily_energy_kwh is not None:
        daily_annual = data.required_daily_energy_kwh * 365
        if annual is not None and not math.isclose(annual, daily_annual, rel_tol=0.01):
            raise ValueError('Daily and annual energy requirements disagree by more than 1%')
        annual = annual if annual is not None else daily_annual
    if annual is not None:
        if data.specific_yield_kwh_per_kwp is None:
            missing.append('specific_yield_kwh_per_kwp')
            checks.append(check('energy_sizing', 'NOT_CHECKED', reason='Energy sizing requires explicit specific yield'))
        else:
            candidates.append(annual / data.specific_yield_kwh_per_kwp)
            checks.append(check('energy_sizing', 'PASS', candidates[-1], reason='Caller-supplied annual specific yield used'))
    if data.peak_load_kw is not None:
        candidates.append(data.peak_load_kw * (data.target_dc_ac_ratio or 1))
    required = max(candidates) * (1 + data.reserve_fraction) if candidates else None
    count = math.ceil(required * 1000 / data.module_power_w) if required is not None and data.module_power_w else None
    nominal = count * data.module_power_w / 1000 if count is not None else None
    if required is None:
        missing.append('peak_load_kw or energy requirement with specific yield')
    if data.module_power_w is None:
        missing.append('module_power_w')
    checks.append(check('module_count_dc_capacity', 'PASS' if count is not None else 'NOT_CHECKED',
                        {'module_count': count, 'nominal_dc_kwp': nominal}, required,
                        'Module count rounded up to meet preliminary DC target' if count is not None else 'Sizing basis or module power missing'))
    area = count * data.module_area_m2 if count is not None and data.module_area_m2 else None
    checks.append(compare('area_constraint', area, data.available_area_m2))
    ac = nominal / data.target_dc_ac_ratio if nominal is not None and data.target_dc_ac_ratio else None
    checks.append(check('dc_ac_ratio', 'PASS' if ac is not None else 'NOT_CHECKED', data.target_dc_ac_ratio,
                        reason='Explicit target ratio' if ac is not None else 'Supply target_dc_ac_ratio to suggest AC capacity'))
    return report(data, {
        'required_dc_kwp': required, 'module_count': count, 'nominal_dc_kwp': nominal,
        'suggested_ac_capacity_kw': {'min': ac, 'max': ac}, 'required_module_area_m2': area,
        'area_limited_module_count': math.floor(data.available_area_m2 / data.module_area_m2)
        if data.available_area_m2 is not None and data.module_area_m2 else None,
        'missing_inputs': missing,
    }, checks, ['Pdc = max(Eannual / specific_yield, peak_load * ratio) * (1 + reserve)',
                'module_count = ceil(Pdc * 1000 / module_power_w)', 'Pac = nominal_Pdc / target_dc_ac_ratio'],
        ['365-day energy year; reserve defaults to zero.',
         'For peak-load sizing without a ratio, the DC lower bound equals peak load; this does not guarantee load coverage.',
         'A single supplied DC/AC ratio gives a single-point AC range.'],
        limitations=['Module area excludes access paths, spacing, shading and setbacks; area pass is only a lower-bound check.',
                     'Peak load does not establish time-coincident PV supply or off-grid autonomy.'])
