"""Yield adapters that copy authoritative simulation/physics results without recalculation."""
from ..engineering_models import YieldInput
from ..services.engineering_common import report, check


def simulation_yield(installed_dc_kwp: float, simulation_result: dict) -> dict | None:
    if simulation_result['time_basis'] != 'CALENDAR_YEAR':
        return None  # No annualization of partial data.
    energy = simulation_result['annual']['pv_kwh'] - simulation_result['annual']['curtailment_kwh']
    monthly = [m['pv_kwh'] - m['curtailment_kwh'] for m in simulation_result['monthly']]
    hours = simulation_result['interval_count'] * simulation_result['interval_hours']
    return report(YieldInput(installed_dc_kwp=installed_dc_kwp),
                  {'annual_energy_kwh': energy, 'monthly_energy_kwh': monthly,
                   'specific_yield_kwh_per_kwp': energy / installed_dc_kwp,
                   'capacity_factor': energy / (installed_dc_kwp * hours),
                   'production_type': 'SIMULATED', 'source': simulation_result['source']},
                  [check('yield_data_availability', 'PASS', energy, reason='Complete-year AC-bus dispatch production excluding curtailment')],
                  ['E_PV_generated = sum(PV_available_kWh - curtailment_kWh)',
                   'Specific yield = E_PV_generated / installed_DC_kWp',
                   'Capacity factor = E_PV_generated / (installed_DC_kWp * modeled_hours)'],
                  assumptions=['PV generation boundary is the AC bus, before battery conversion losses; not load savings.',
                               'Monthly and annual values are copied from dispatch aggregates; leap-year/timestep duration retained.'],
                  limitations=['Uses the authoritative AC profile supplied to dispatch; its weather/physics provenance is reported separately.'])


def physics_yield(physics_result: dict) -> dict | None:
    if physics_result.get('time_basis') != 'CALENDAR_YEAR' or physics_result.get('annual_energy_kwh') is None:
        return None
    monthly = [row['energy_kwh'] for row in physics_result.get('monthly_energy_kwh', [])]
    result = {'annual_energy_kwh': physics_result['annual_energy_kwh'],
              'monthly_energy_kwh': monthly,
              'specific_yield_kwh_per_kwp': physics_result.get('specific_yield_kwh_per_kwp'),
              'performance_ratio': physics_result.get('performance_ratio'),
              'capacity_factor': physics_result.get('capacity_factor'),
              'production_type': 'SIMULATED', 'source': physics_result.get('source')}
    return {'inputs': {}, 'normalized_inputs': {}, 'result': result, 'status': 'PASS',
            'checks': [check('yield_data_availability', 'PASS', result['annual_energy_kwh'], reason='Copied from authoritative local solar-physics AC chain')],
            'equations': [], 'assumptions': list(physics_result.get('assumptions', [])),
            'warnings': list(physics_result.get('warnings', [])),
            'limitations': list(physics_result.get('limitations', [])),
            'method': physics_result.get('method'), 'method_version': physics_result.get('method_version')}
