"""Preliminary resistive cable calculations; no unsupplied ampacity tables."""
import math

from .models import CableInput
from ..services.engineering_common import finite_tree


def cable_calculation(data: CableInput) -> dict:
    temperature_factor = 1 + data.resistance_temperature_coefficient_per_c * (data.conductor_temperature_c - data.reference_temperature_c)
    if temperature_factor <= 0: raise ValueError('Nonpositive temperature-corrected conductor resistance')
    r = data.resistivity_ohm_mm2_per_m * data.one_way_length_m / data.section_mm2 * temperature_factor
    conductors = 3 if data.circuit == 'AC_THREE_PHASE_RESISTIVE' else 2
    drop = math.sqrt(3) * data.current_a * r if conductors == 3 else 2 * data.current_a * r
    loss = conductors * data.current_a ** 2 * r
    ampacity = data.reference_ampacity_a * data.ambient_derating * data.grouping_derating if all(
        x is not None for x in (data.reference_ampacity_a, data.ambient_derating, data.grouping_derating,
                               data.installation_method, data.standards_reference)) else None
    fraction = drop / data.voltage_v
    output = {'cable_id': data.cable_id, 'method': 'resistive_cable_v1', 'inputs': data.model_dump(),
            'resistance_per_conductor_ohm': r, 'voltage_drop_v': drop, 'voltage_drop_fraction': fraction,
            'power_loss_w': loss, 'energy_loss_kwh': loss / 1000 * data.operating_hours if data.operating_hours is not None else None,
            'derated_ampacity_a': ampacity,
            'checks': [{'category': 'voltage_drop', 'status': 'NOT_CHECKED' if data.allowable_voltage_drop_fraction is None else
                        'PASS' if fraction <= data.allowable_voltage_drop_fraction else 'FAIL'},
                       {'category': 'ampacity', 'status': 'NOT_CHECKED' if ampacity is None else 'PASS' if data.current_a <= ampacity else 'FAIL'},
                       {'category': 'construction_approval', 'status': 'NOT_CHECKED'}],
            'assumptions': ['Length is one-way; section is mm2; resistivity explicitly supplied in ohm mm2/m.',
                            'Balanced resistive AC load, unity power factor, no reactance or neutral current; DC has two conductors.',
                            'Current and conductor temperature held constant over supplied operating hours.'],
            'limitations': ['Preliminary schedule only; thermal design, installation compliance, fault duty and protection are not verified.']}
    finite_tree(output)
    return output
