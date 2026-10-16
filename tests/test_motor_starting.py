from datetime import datetime, timezone
import math
import pytest
from pydantic import ValidationError

from app.platform.compatibility import (
    BatteryCompatibilitySpec, BatterySelector, CompatibilityEvidence,
    EquipmentIdentity, InverterCompatibilitySpec, InverterSelector,
    MotorStartCompatibilityRequest,
)
from app.platform.loads import LoadSource, MotorModel
from app.services.compatibility_service import motor_start_compatibility
from app.services.motor_starting import (
    aggregate_starts, calculate_start, to_surge_requirement,
)


def source(source_type='USER_INPUT', verification='VERIFIED', confidence='HIGH'):
    return LoadSource(
        source_id=f'fixture.{source_type.lower()}',
        source_type=source_type,
        source_reference='TEST FIXTURE motor source',
        confidence=confidence,
        verification_status=verification,
        last_verified=(
            datetime(2026, 10, 2, tzinfo=timezone.utc)
            if verification == 'VERIFIED' else None
        ),
    )


def motor(motor_id='motor.fixture.1', **updates):
    values = dict(
        motor_id=motor_id,
        rated_power_kw=7.5,
        rated_current_a=15,
        voltage_v=400,
        phase='THREE_PHASE',
        frequency_hz=50,
        power_factor=0.85,
        efficiency=0.9,
        starting_method='DOL',
        starting_current_multiplier=6,
        starting_pf=0.3,
        start_duration_sec=5,
        source=source(),
        starting_parameter_source=source(),
    )
    values.update(updates)
    return MotorModel(**values)


def compatibility_evidence():
    return [CompatibilityEvidence(
        parameter_name='fixture',
        source_type='USER_INPUT',
        source_reference='TEST FIXTURE exact equipment specification',
        verification_status='VERIFIED',
        confidence='HIGH',
    )]
def inverter(**updates):
    values = dict(
        identity=EquipmentIdentity(
            equipment_type='INVERTER',
            manufacturer='Fixture Inverter Co',
            model='INV-50',
            revision=1,
        ),
        rated_ac_power_kw=20,
        efficiency_fraction=0.95,
        surge_power_kw=40,
        surge_apparent_power_kva=70,
        surge_duration_s=10,
        verification_status='VERIFIED',
        confidence='HIGH',
        evidence=compatibility_evidence(),
    )
    values.update(updates)
    return InverterCompatibilitySpec(**values)


def battery(**updates):
    values = dict(
        identity=EquipmentIdentity(
            equipment_type='BATTERY',
            manufacturer='Fixture Battery Co',
            model='BAT-HV',
            revision=1,
        ),
        vmin_v=100,
        vnom_v=120,
        vmax_v=140,
        peak_current_a=200,
        peak_power_kw=100,
        peak_duration_s=15,
        verification_status='VERIFIED',
        confidence='HIGH',
        evidence=compatibility_evidence(),
    )
    values.update(updates)
    return BatteryCompatibilitySpec(**values)


def by_id(result, check_id):
    return next(c for c in result.checks if c.check_id == check_id)
def test_dol_motor_start_keeps_kva_and_kw_separate():
    result = calculate_start(motor())
    expected_current = 15 * 6
    expected_kva = math.sqrt(3) * 400 * expected_current / 1000
    assert math.isclose(result.starting_current_a, expected_current)
    assert math.isclose(result.starting_kva, expected_kva)
    assert math.isclose(result.starting_kw, expected_kva * 0.3)
    assert result.starting_method == 'DOL'


@pytest.mark.parametrize(
    'method,multiplier',
    [('STAR_DELTA', 2.0), ('SOFT_STARTER', 2.5), ('VFD', 1.2)],
)
def test_non_dol_methods_require_explicit_start_data(method, multiplier):
    result = calculate_start(motor(
        starting_method=method,
        starting_current_multiplier=multiplier,
    ))
    assert math.isclose(result.starting_multiplier, multiplier)


def test_engineering_default_multiplier_requires_engineering_default_provenance():
    with pytest.raises(ValidationError, match='ENGINEERING_DEFAULT'):
        motor(
            starting_current_multiplier=None,
            engineering_default_multiplier=5,
            starting_parameter_source=source('USER_INPUT'),
        )

    result = calculate_start(motor(
        starting_current_multiplier=None,
        engineering_default_multiplier=5,
        starting_parameter_source=source(
            'ENGINEERING_DEFAULT', verification='UNVERIFIED', confidence='LOW'
        ),
    ))
    assert math.isclose(result.starting_multiplier, 5)
    assert 'ENGINEERING_DEFAULT_STARTING_MULTIPLIER' in result.warnings


def test_supplied_starting_kva_must_match_voltage_phase_and_current():
    with pytest.raises(ValueError, match='conflicts'):
        calculate_start(motor(starting_kva=10))
def test_simultaneous_and_sequential_motor_starts_use_actual_overlap():
    a = motor(
        'motor.a', starting_current_multiplier=4,
        simultaneous_start_group='G1', start_delay_sec=0,
        start_duration_sec=5,
    )
    b = motor(
        'motor.b', starting_current_multiplier=3,
        simultaneous_start_group='G1', start_delay_sec=2,
        start_duration_sec=5,
    )
    c = motor(
        'motor.c', starting_current_multiplier=2,
        simultaneous_start_group='G1', start_delay_sec=10,
        start_duration_sec=3,
    )
    result = aggregate_starts([a, b, c])
    kva_a = calculate_start(a).starting_kva
    kva_b = calculate_start(b).starting_kva
    assert math.isclose(result.worst_case_starting_kva, kva_a + kva_b)
    assert math.isclose(result.largest_simultaneous_group_kva, kva_a + kva_b)
    assert result.worst_case_window_start_sec == 2


def test_aggregate_requires_start_duration():
    with pytest.raises(ValueError, match='start_duration_sec'):
        aggregate_starts([motor(start_duration_sec=None)])


def test_motor_result_converts_to_phase6_surge_requirement_with_provenance():
    calculated = calculate_start(motor())
    surge = to_surge_requirement(calculated)
    assert surge.motor_id == calculated.motor_id
    assert surge.starting_kva == calculated.starting_kva
    assert surge.starting_kw == calculated.starting_kw
    assert surge.evidence[0].source_type == 'USER_INPUT'
    assert surge.evidence[0].verification_status == 'VERIFIED'
def test_motor_inverter_battery_compatibility_passes_with_complete_fixture(tmp_path):
    surge = to_surge_requirement(calculate_start(motor()))
    result = motor_start_compatibility(
        tmp_path / 'none.db',
        MotorStartCompatibilityRequest(
            motor_surge=surge,
            inverter=InverterSelector(explicit=inverter()),
            battery=BatterySelector(explicit=battery()),
            battery_series=4,
            battery_parallel=1,
        ),
    )
    assert result.overall_status == 'PASS'
    assert by_id(result, 'inverter_surge_kva').status == 'PASS'
    assert by_id(result, 'inverter_surge_duration').status == 'PASS'
    assert by_id(result, 'battery_motor_start_power').status == 'PASS'
    assert by_id(result, 'battery_motor_start_current').status == 'PASS'


def test_inverter_surge_kva_shortfall_blocks(tmp_path):
    surge = to_surge_requirement(calculate_start(motor()))
    result = motor_start_compatibility(
        tmp_path / 'none.db',
        MotorStartCompatibilityRequest(
            motor_surge=surge,
            inverter=InverterSelector(explicit=inverter(
                surge_apparent_power_kva=20
            )),
        ),
    )
    assert by_id(result, 'inverter_surge_kva').blocker == 'INVERTER_SURGE_KVA_INSUFFICIENT'
    assert result.overall_status == 'BLOCKED'


def test_battery_peak_power_shortfall_blocks(tmp_path):
    surge = to_surge_requirement(calculate_start(motor()))
    result = motor_start_compatibility(
        tmp_path / 'none.db',
        MotorStartCompatibilityRequest(
            motor_surge=surge,
            inverter=InverterSelector(explicit=inverter()),
            battery=BatterySelector(explicit=battery(peak_power_kw=1)),
            battery_series=4,
            battery_parallel=1,
        ),
    )
    assert by_id(result, 'battery_motor_start_power').blocker == 'BATTERY_MOTOR_START_POWER_INSUFFICIENT'


def test_missing_starting_pf_prevents_battery_active_power_approval(tmp_path):
    calculated = calculate_start(motor(starting_pf=None))
    assert calculated.starting_kw is None
    result = motor_start_compatibility(
        tmp_path / 'none.db',
        MotorStartCompatibilityRequest(
            motor_surge=to_surge_requirement(calculated),
            inverter=InverterSelector(explicit=inverter()),
            battery=BatterySelector(explicit=battery()),
            battery_series=4,
        ),
    )
    assert by_id(result, 'battery_motor_start_power').status == 'UNVERIFIED'
    assert result.overall_status == 'UNVERIFIED'
