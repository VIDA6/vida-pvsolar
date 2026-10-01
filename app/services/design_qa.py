from ..engineering_models import Check, DesignValidationInput
from .engineering_common import check, finite_tree, report

CATEGORIES = {
    'system_sizing': ('module_count_dc_capacity', 'area_constraint'),
    'string_sizing': ('maximum_voc', 'mppt_minimum_voltage', 'mppt_maximum_voltage'),
    'inverter_compatibility': ('inverter_input_current', 'inverter_short_circuit_current',
                             'string_count', 'mppt_count', 'input_count', 'strings_per_mppt',
                             'mppt_input_utilization', 'dc_ac_ratio'),
    'bess_sizing': ('battery_usable_energy', 'battery_power', 'bess_voltage_compatibility'),
    'yield_estimate': ('yield_data_availability',),
}


def validate_design(data: DesignValidationInput):
    checks = []
    finite_tree(data.model_dump())
    for field, categories in CATEGORIES.items():
        supplied = getattr(data, field)
        parsed = []
        if supplied is not None:
            if not isinstance(supplied.get('checks'), list):
                raise ValueError(f'{field} must be a structured tool result containing checks')
            parsed = [Check.model_validate(c).model_dump() for c in supplied['checks']]
            names = [c['category'] for c in parsed]
            if len(set(names)) != len(names):
                raise ValueError(f'{field} contains duplicate check categories')
        by_name = {c['category']: c for c in parsed}
        for category in categories:
            item = by_name.get(category)
            if item is None:
                checks.append(check(category, 'NOT_CHECKED', reason=f'Missing {field} check', source=data.input_source))
            else:
                checks.append({**item, 'source': f'caller-supplied {field}; {item["source"]}'})
        # Never drop a failure/warning just because it is outside required categories.
        checks.extend({**c, 'category': f'{field}.{c["category"]}',
                       'source': f'caller-supplied {field}; {c["source"]}'} for c in parsed if c['category'] not in categories)
    if data.module_data is None:
        checks.append(check('module_data', 'NOT_CHECKED', reason='Module datasheet not supplied'))
    else:
        missing_module = [name for name in ('voc_v', 'vmp_v', 'isc_a', 'imp_a', 'power_w') if getattr(data.module_data, name) is None]
        checks.append(check('module_data', 'NOT_CHECKED' if missing_module else 'PASS', missing_module,
                            reason='Missing module fields' if missing_module else 'Caller module values passed consistency validation; provenance not independently verified'))
        if data.system_sizing is not None:
            sizing = data.system_sizing.get('result', {})
            count, nominal = sizing.get('module_count'), sizing.get('nominal_dc_kwp')
            if count is not None and nominal is not None and data.module_data.power_w is not None:
                import math
                if isinstance(count, bool) or not isinstance(count, int) or count <= 0 or isinstance(nominal, bool) or not isinstance(nominal, (float, int)) or nominal <= 0:
                    raise ValueError('Invalid module count or nominal DC capacity in system_sizing')
                expected = count * data.module_data.power_w / 1000
                checks.append(check('module_power_consistency', 'PASS' if math.isclose(expected, nominal, rel_tol=0.01) else 'FAIL',
                                    nominal, expected, 'Module nameplate and sizing capacity must agree within 1%'))
    missing = [c['category'] for c in checks if c['status'] == 'NOT_CHECKED']
    checks.append(check('missing_critical_inputs', 'NOT_CHECKED' if missing else 'PASS', missing,
                        reason='Incomplete checks remain NOT_CHECKED, not FAIL' if missing else 'All required categories supplied'))
    counts = {s: sum(c['status'] == s for c in checks) for s in ('PASS', 'WARNING', 'FAIL', 'NOT_CHECKED')}
    return report(data, {'status_counts': counts, 'missing_checks': missing, 'construction_ready': False,
                         'approval_scope': 'Preliminary electrical/energy checks only'}, checks,
                  ['Worst supplied check: FAIL > WARNING > NOT_CHECKED > PASS; counts preserve missing-data distinctions'],
                  ['Aggregates caller-supplied structured checks; does not authenticate datasheets or certify prior calculations.'],
                  limitations=['No structural, civil, geotechnical, grid-interconnection, regulatory or construction approval.',
                               'PASS means only that the supplied checks pass; it is not an independent engineering certification.'])
