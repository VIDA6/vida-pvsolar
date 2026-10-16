import math

import pytest
from pydantic import ValidationError

from app.platform.compatibility import (
    CompatibilityEvidence, DesignConditions, EquipmentIdentity,
    InverterCompatibilitySpec, InverterSelector, ModuleCompatibilitySpec,
    ModuleInverterCompatibilityRequest, ModuleSelector, MPPTAssignment,
    TemperatureCoefficient,
)
from app.services.compatibility_service import module_inverter_compatibility


def ev(parameter=None):
    return CompatibilityEvidence(
        parameter_name=parameter, source_type='USER_INPUT',
        source_reference='TEST FIXTURE - synthetic manufacturer data',
        revision='fixture-r1', verification_status='VERIFIED', confidence='HIGH',
    )


def module(**updates):
    values = dict(
        identity=EquipmentIdentity(
            equipment_type='PV_MODULE', manufacturer='TestModuleCo',
            model='TM-500', revision=1,
        ),
        pmax_w=500, voc_v=50, vmp_v=42, isc_a=13, imp_a=12,
        technology='mono-Si',
        voc_temperature_coefficient=TemperatureCoefficient(
            value=-0.0028, unit='fraction_per_c', evidence=[ev('voc_temp_coeff')]
        ),
        vmp_temperature_coefficient=TemperatureCoefficient(
            value=-0.0035, unit='fraction_per_c', evidence=[ev('vmp_temp_coeff')]
        ),
        verification_status='VERIFIED', confidence='HIGH',
        evidence=[ev()],
    )
    values.update(updates)
    return ModuleCompatibilitySpec(**values)


def inverter(**updates):
    values = dict(
        identity=EquipmentIdentity(
            equipment_type='INVERTER', manufacturer='TestInvCo',
            model='TI-10', revision=1,
        ),
        max_dc_voltage_v=1000, startup_voltage_v=150,
        mppt_min_voltage_v=200, mppt_max_voltage_v=850,
        full_power_mppt_min_voltage_v=250, full_power_mppt_max_voltage_v=800,
        mppt_count=2, inputs_per_mppt=2, input_count=4,
        max_current_per_mppt_a=20, max_isc_per_mppt_a=25,
        rated_ac_power_kw=10, max_dc_power_kw=15, efficiency_fraction=0.98,
        verification_status='VERIFIED', confidence='HIGH',
        evidence=[ev()],
    )
    values.update(updates)
    return InverterCompatibilitySpec(**values)
def request(module_spec=None, inverter_spec=None, **updates):
    values = dict(
        module=ModuleSelector(explicit=module_spec or module()),
        inverter=InverterSelector(explicit=inverter_spec or inverter()),
        design_conditions=DesignConditions(
            minimum_ambient_temperature_c=-10,
            maximum_ambient_temperature_c=45,
            design_cell_temperature_min_c=-10,
            design_cell_temperature_max_c=70,
            altitude_m=100, source_type='USER_INPUT',
            source_reference='TEST FIXTURE', confidence='HIGH',
        ),
        modules_per_string=12,
        strings_per_mppt=[1, 1],
    )
    values.update(updates)
    return ModuleInverterCompatibilityRequest(**values)


def by_id(result, check_id):
    return next(c for c in result.checks if c.check_id == check_id)


def test_valid_string_passes_with_temperature_aware_voltage_checks(tmp_path):
    result = module_inverter_compatibility(tmp_path / 'none.db', request())
    assert result.overall_status == 'PASS'
    assert by_id(result, 'maximum_dc_voltage').status == 'PASS'
    assert by_id(result, 'mppt_minimum_voltage').status == 'PASS'
    assert by_id(result, 'mppt_maximum_voltage').status == 'PASS'
    expected_voc = 50 * (1 - 0.0028 * (-10 - 25))
    assert math.isclose(
        by_id(result, 'maximum_dc_voltage').actual_value,
        12 * expected_voc, rel_tol=1e-12,
    )


def test_voc_cold_over_absolute_dc_limit_is_blocked(tmp_path):
    result = module_inverter_compatibility(
        tmp_path / 'none.db', request(inverter_spec=inverter(max_dc_voltage_v=650))
    )
    check = by_id(result, 'maximum_dc_voltage')
    assert check.status == 'BLOCKED'
    assert check.blocker == 'MODULE_STRING_VOC_EXCEEDS_INVERTER_MAX_DC'
    assert result.overall_status == 'BLOCKED'


def test_vmp_hot_below_mppt_minimum_is_blocked(tmp_path):
    result = module_inverter_compatibility(
        tmp_path / 'none.db', request(inverter_spec=inverter(mppt_min_voltage_v=450))
    )
    assert by_id(result, 'mppt_minimum_voltage').blocker == 'STRING_VMP_BELOW_MPPT_MIN'


def test_vmp_cold_above_mppt_maximum_is_blocked(tmp_path):
    result = module_inverter_compatibility(
        tmp_path / 'none.db', request(inverter_spec=inverter(mppt_max_voltage_v=550))
    )
    assert by_id(result, 'mppt_maximum_voltage').blocker == 'STRING_VMP_ABOVE_MPPT_MAX'
def test_mppt_current_and_isc_limits_are_independent(tmp_path):
    current = module_inverter_compatibility(
        tmp_path / 'none.db',
        request(inverter_spec=inverter(max_current_per_mppt_a=11)),
    )
    assert by_id(current, 'mppt_operating_current').blocker == 'MPPT_CURRENT_EXCEEDED'

    isc = module_inverter_compatibility(
        tmp_path / 'none2.db',
        request(inverter_spec=inverter(max_isc_per_mppt_a=12)),
    )
    assert by_id(isc, 'mppt_short_circuit_current').blocker == 'MPPT_ISC_EXCEEDED'


def test_too_many_physical_strings_is_blocked(tmp_path):
    result = module_inverter_compatibility(
        tmp_path / 'none.db',
        request(
            inverter_spec=inverter(inputs_per_mppt=1, input_count=2),
            strings_per_mppt=[2, 1],
        ),
    )
    assert by_id(result, 'strings_per_mppt').status == 'BLOCKED'
    assert 'INSUFFICIENT_MPPT_INPUTS' in result.blockers


def test_mixed_orientation_on_same_mppt_is_warning(tmp_path):
    assignments = [
        MPPTAssignment(
            mppt_index=1, string_count=1, modules_per_string=12,
            surface_azimuth_deg=90, surface_tilt_deg=10, module_model='TM-500',
        ),
        MPPTAssignment(
            mppt_index=1, string_count=1, modules_per_string=12,
            surface_azimuth_deg=270, surface_tilt_deg=10, module_model='TM-500',
        ),
    ]
    result = module_inverter_compatibility(
        tmp_path / 'none.db',
        request(modules_per_string=None, strings_per_mppt=None, mppt_assignments=assignments,
                inverter_spec=inverter(max_current_per_mppt_a=30, max_isc_per_mppt_a=30)),
    )
    check = by_id(result, 'orientation_consistency')
    assert check.status == 'WARNING'
    assert check.warning == 'MIXED_ORIENTATION_SAME_MPPT'
    assert result.overall_status == 'WARNING'


def test_high_but_electrically_permitted_dc_ac_ratio_is_warning(tmp_path):
    result = module_inverter_compatibility(
        tmp_path / 'none.db',
        request(dc_ac_preferred_min=0.9, dc_ac_preferred_max=1.1),
    )
    check = by_id(result, 'dc_ac_ratio')
    assert check.status == 'WARNING'
    assert check.warning == 'HIGH_DC_AC_RATIO'
    assert result.overall_status == 'WARNING'
def test_missing_vmp_temperature_coefficient_prevents_verified_pass(tmp_path):
    result = module_inverter_compatibility(
        tmp_path / 'none.db',
        request(module_spec=module(vmp_temperature_coefficient=None)),
    )
    assert by_id(result, 'mppt_minimum_voltage').status == 'UNVERIFIED'
    assert result.overall_status == 'UNVERIFIED'


def test_unverified_spec_produces_warning_not_silent_pass(tmp_path):
    result = module_inverter_compatibility(
        tmp_path / 'none.db',
        request(module_spec=module(verification_status='UNVERIFIED')),
    )
    assert 'UNVERIFIED_DATASHEET' in result.warnings
    assert result.overall_status == 'WARNING'


def test_temperature_coefficient_units_normalize_equivalently(tmp_path):
    fraction = module(voc_temperature_coefficient=TemperatureCoefficient(
        value=-0.0028, unit='fraction_per_c', evidence=[ev()]
    ))
    percent = module(voc_temperature_coefficient=TemperatureCoefficient(
        value=-0.28, unit='percent_per_c', evidence=[ev()]
    ))
    a = module_inverter_compatibility(tmp_path / 'a.db', request(module_spec=fraction))
    b = module_inverter_compatibility(tmp_path / 'b.db', request(module_spec=percent))
    assert math.isclose(
        by_id(a, 'maximum_dc_voltage').actual_value,
        by_id(b, 'maximum_dc_voltage').actual_value,
        rel_tol=1e-12,
    )


def test_equal_hard_limits_pass_and_invalid_units_are_rejected(tmp_path):
    base = module_inverter_compatibility(tmp_path / 'a.db', request())
    exact_max = by_id(base, 'maximum_dc_voltage').actual_value
    exact_mppt_min = by_id(base, 'mppt_minimum_voltage').actual_value

    result = module_inverter_compatibility(
        tmp_path / 'b.db',
        request(inverter_spec=inverter(
            max_dc_voltage_v=exact_max,
            mppt_min_voltage_v=exact_mppt_min,
        )),
    )
    assert by_id(result, 'maximum_dc_voltage').status == 'PASS'
    assert by_id(result, 'mppt_minimum_voltage').status == 'PASS'

    with pytest.raises(ValidationError):
        TemperatureCoefficient(value=-0.3, unit='banana_per_c', evidence=[ev()])

def test_request_validation_rejects_zero_nan_and_duplicate_assignments():
    with pytest.raises(ValidationError):
        ModuleInverterCompatibilityRequest(
            module=ModuleSelector(explicit=module()),
            inverter=InverterSelector(explicit=inverter()),
            design_conditions=DesignConditions(
                design_cell_temperature_min_c=-10,
                design_cell_temperature_max_c=70,
            ),
            modules_per_string=0,
            strings_per_mppt=[1],
        )

    with pytest.raises(ValidationError):
        module(voc_v=float('nan'))

    duplicated = MPPTAssignment(
        mppt_index=1, string_count=1, modules_per_string=12,
        surface_azimuth_deg=180, surface_tilt_deg=20,
    )
    with pytest.raises(ValidationError, match='Duplicate MPPT assignment'):
        request(
            modules_per_string=None, strings_per_mppt=None,
            mppt_assignments=[duplicated, duplicated],
        )

    with pytest.raises(ValidationError):
        request(strings_per_mppt=[0], modules_per_string=12)

def test_explicit_equipment_identity_requires_revision():
    with pytest.raises(ValidationError):
        EquipmentIdentity(
            equipment_type='PV_MODULE',
            manufacturer='NoRevisionCo',
            model='NR-1',
        )

def test_volt_per_c_coefficient_and_equal_current_limits_pass(tmp_path):
    volts = module(voc_temperature_coefficient=TemperatureCoefficient(
        value=-0.14, unit='volt_per_c', evidence=[ev()]
    ))
    result = module_inverter_compatibility(
        tmp_path / 'v.db',
        request(
            module_spec=volts,
            inverter_spec=inverter(
                max_current_per_mppt_a=12,
                max_isc_per_mppt_a=13,
            ),
        ),
    )
    expected_voc = 50 + (-0.14) * (-10 - 25)
    assert math.isclose(
        by_id(result, 'maximum_dc_voltage').actual_value,
        12 * expected_voc,
        rel_tol=1e-12,
    )
    assert by_id(result, 'mppt_operating_current').status == 'PASS'
    assert by_id(result, 'mppt_short_circuit_current').status == 'PASS'
