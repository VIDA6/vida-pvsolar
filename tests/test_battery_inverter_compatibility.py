from app.platform.compatibility import (
    BatteryCompatibilitySpec, BatteryInverterCompatibilityRequest,
    BatterySelector, CompatibilityEvidence, EquipmentIdentity,
    InverterCompatibilitySpec, InverterSelector,
)
from app.services.compatibility_service import battery_inverter_compatibility


def ev(parameter=None):
    return CompatibilityEvidence(
        parameter_name=parameter, source_type='USER_INPUT',
        source_reference='TEST FIXTURE - synthetic manufacturer data',
        revision='fixture-r1', verification_status='VERIFIED', confidence='HIGH',
    )


def battery(**updates):
    values = dict(
        identity=EquipmentIdentity(
            equipment_type='BATTERY', manufacturer='TestBatteryCo',
            model='TB-120', revision=1,
        ),
        chemistry='LiFePO4',
        vmin_v=100, vnom_v=120, vmax_v=140, capacity_ah=100,
        charge_current_max_a=50, discharge_current_max_a=100,
        continuous_current_a=100, peak_current_a=150,
        continuous_power_kw=12, peak_power_kw=15, charge_power_max_kw=8,
        peak_duration_s=10, charge_c_rate=0.5, discharge_c_rate=1.0,
        series_limit=5, parallel_limit=2,
        can_supported=True, rs485_supported=False, modbus_supported=False,
        compatible_inverters=['TestInvCo Hybrid-10'],
        incompatible_inverters=[],
        verification_status='VERIFIED', confidence='HIGH', evidence=[ev()],
    )
    values.update(updates)
    return BatteryCompatibilitySpec(**values)


def inverter(**updates):
    values = dict(
        identity=EquipmentIdentity(
            equipment_type='INVERTER', manufacturer='TestInvCo',
            model='Hybrid-10', revision=1,
        ),
        rated_ac_power_kw=10, efficiency_fraction=0.96,
        battery_voltage_min_v=350, battery_voltage_max_v=600,
        charge_current_max_a=40, discharge_current_max_a=80,
        battery_charge_power_max_kw=7, battery_discharge_power_max_kw=10.5,
        surge_power_kw=15, surge_duration_s=5,
        can_supported=True, rs485_supported=False, modbus_supported=False,
        supported_battery_chemistries=['LiFePO4'],
        approved_batteries=['TestBatteryCo TB-120'],
        incompatible_batteries=[],
        verification_status='VERIFIED', confidence='HIGH', evidence=[ev()],
    )
    values.update(updates)
    return InverterCompatibilitySpec(**values)
def request(battery_spec=None, inverter_spec=None, **updates):
    values = dict(
        battery=BatterySelector(explicit=battery_spec or battery()),
        inverter=InverterSelector(explicit=inverter_spec or inverter()),
        battery_series=4, battery_parallel=1,
    )
    values.update(updates)
    return BatteryInverterCompatibilityRequest(**values)


def by_id(result, check_id):
    return next(c for c in result.checks if c.check_id == check_id)


def test_valid_hv_battery_passes(tmp_path):
    result = battery_inverter_compatibility(tmp_path / 'none.db', request())
    assert result.overall_status == 'PASS'
    assert by_id(result, 'battery_min_voltage').status == 'PASS'
    assert by_id(result, 'battery_max_voltage').status == 'PASS'
    assert by_id(result, 'battery_charge_current').status == 'PASS'
    assert by_id(result, 'battery_discharge_current').status == 'PASS'
    assert by_id(result, 'manufacturer_approved_compatibility').status == 'PASS'


def test_battery_voltage_window_violations_block(tmp_path):
    high = battery_inverter_compatibility(
        tmp_path / 'a.db', request(battery_spec=battery(vmax_v=160))
    )
    assert by_id(high, 'battery_max_voltage').blocker == 'BATTERY_VOLTAGE_OUT_OF_RANGE'

    low = battery_inverter_compatibility(
        tmp_path / 'b.db', request(battery_spec=battery(vmin_v=80))
    )
    assert by_id(low, 'battery_min_voltage').blocker == 'BATTERY_VOLTAGE_OUT_OF_RANGE'


def test_continuous_current_insufficient_blocks(tmp_path):
    result = battery_inverter_compatibility(
        tmp_path / 'none.db',
        request(battery_spec=battery(discharge_current_max_a=50, continuous_current_a=50)),
    )
    check = by_id(result, 'battery_discharge_current')
    assert check.status == 'BLOCKED'
    assert check.blocker == 'BATTERY_CONTINUOUS_CURRENT_INSUFFICIENT'
def test_peak_power_and_duration_are_separate_constraints(tmp_path):
    weak = battery_inverter_compatibility(
        tmp_path / 'a.db',
        request(battery_spec=battery(peak_power_kw=3)),
    )
    assert by_id(weak, 'battery_peak_power').blocker == 'BATTERY_PEAK_POWER_INSUFFICIENT'

    short = battery_inverter_compatibility(
        tmp_path / 'b.db',
        request(battery_spec=battery(peak_duration_s=1)),
    )
    assert by_id(short, 'battery_peak_power').status == 'PASS'
    assert by_id(short, 'battery_peak_duration').blocker == 'BATTERY_PEAK_DURATION_INSUFFICIENT'


def test_unsupported_bms_interface_blocks(tmp_path):
    result = battery_inverter_compatibility(
        tmp_path / 'none.db',
        request(
            battery_spec=battery(can_supported=True, rs485_supported=False, modbus_supported=False),
            inverter_spec=inverter(can_supported=False, rs485_supported=True, modbus_supported=False),
        ),
    )
    assert by_id(result, 'bms_physical_interface').blocker == 'BMS_PROTOCOL_UNSUPPORTED'


def test_electrically_compatible_without_approved_list_warns(tmp_path):
    result = battery_inverter_compatibility(
        tmp_path / 'none.db',
        request(
            battery_spec=battery(compatible_inverters=[]),
            inverter_spec=inverter(approved_batteries=[]),
        ),
    )
    check = by_id(result, 'manufacturer_approved_compatibility')
    assert check.status == 'WARNING'
    assert check.warning == 'MISSING_APPROVED_COMPATIBILITY_LIST'
    assert result.overall_status == 'WARNING'


def test_explicit_manufacturer_incompatibility_blocks(tmp_path):
    result = battery_inverter_compatibility(
        tmp_path / 'none.db',
        request(battery_spec=battery(
            compatible_inverters=[],
            incompatible_inverters=['TestInvCo Hybrid-10'],
        )),
    )
    check = by_id(result, 'manufacturer_approved_compatibility')
    assert check.status == 'BLOCKED'
    assert check.blocker == 'MANUFACTURER_INCOMPATIBLE'
def test_series_parallel_limits_block_independently(tmp_path):
    series = battery_inverter_compatibility(
        tmp_path / 'a.db', request(battery_spec=battery(series_limit=3))
    )
    assert by_id(series, 'battery_series_limit').blocker == 'BATTERY_SERIES_LIMIT_EXCEEDED'

    parallel = battery_inverter_compatibility(
        tmp_path / 'b.db',
        request(battery_spec=battery(parallel_limit=1), battery_parallel=2),
    )
    assert by_id(parallel, 'battery_parallel_limit').blocker == 'BATTERY_PARALLEL_LIMIT_EXCEEDED'


def test_unsupported_chemistry_blocks_when_restriction_is_known(tmp_path):
    result = battery_inverter_compatibility(
        tmp_path / 'none.db',
        request(inverter_spec=inverter(supported_battery_chemistries=['NMC'])),
    )
    assert by_id(result, 'battery_chemistry').blocker == 'BATTERY_CHEMISTRY_UNSUPPORTED'


def test_missing_critical_battery_voltage_is_unverified(tmp_path):
    result = battery_inverter_compatibility(
        tmp_path / 'none.db',
        request(battery_spec=battery(vmin_v=None)),
    )
    assert by_id(result, 'battery_min_voltage').status == 'UNVERIFIED'
    assert result.overall_status == 'UNVERIFIED'

def test_known_firmware_dependency_is_warning_until_semantic_check_exists(tmp_path):
    result = battery_inverter_compatibility(
        tmp_path / 'none.db',
        request(
            battery_spec=battery(minimum_inverter_firmware='2.0.0'),
            inverter_spec=inverter(minimum_bms_firmware='1.5.0'),
        ),
    )
    check = by_id(result, 'firmware_dependency')
    assert check.status == 'WARNING'
    assert check.warning == 'FIRMWARE_COMPATIBILITY_UNVERIFIED'
    assert result.overall_status == 'WARNING'

def test_zero_parallel_count_is_rejected():
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        request(battery_parallel=0)
