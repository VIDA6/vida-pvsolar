import math
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.models import SimulationInput
from app.platform.simulation import simulate
from app.platform.units import convert


def simulation_input(pv=(4, 0), load=(1, 2), **kwargs):
    values = dict(timestamps=[datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i) for i in range(len(pv))],
                  pv_ac_kw=list(pv), load_kw=list(load), grid_connected=False,
                  strategy='OFF_GRID_LOAD_FOLLOWING', time_basis='PARTIAL', timezone='UTC',
                  input_source='synthetic test')
    values.update(kwargs)
    return SimulationInput(**values)


BATTERY = dict(component_id='battery', revision=1, nominal_energy_kwh=10, charge_power_kw=5,
               discharge_power_kw=5, charge_efficiency=.8, discharge_efficiency=.9,
               soc_min=.1, soc_max=.9, initial_soc=.1, reserve_soc=.1, evidence_ids=['source'])


def test_bess_dispatch_golden_and_energy_balance():
    out = simulate(simulation_input(battery=BATTERY))
    first, second = out['rows']
    assert first['battery_charge_ac_kwh'] == 3
    assert first['stored_energy_kwh'] == pytest.approx(3.4)
    assert second['battery_discharge_ac_kwh'] == 2
    assert second['stored_energy_kwh'] == pytest.approx(3.4 - 2 / .9)
    assert out['reliability']['unserved_energy_kwh'] == 0
    assert out['annual_balance_residual_kwh'] == pytest.approx(0, abs=1e-10)
    assert all(abs(row['balance_residual_kwh']) < 1e-10 for row in out['rows'])
    assert out['qa']['manufacturer_compatibility'] == 'NOT_CHECKED'


@pytest.mark.parametrize('year,hours', [(2025, 8760), (2024, 8784)])
def test_full_year_hourly_invariant(year, hours):
    times = [datetime(year, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i) for i in range(hours)]
    data = SimulationInput(timestamps=times, pv_ac_kw=[4 if 8 <= t.hour < 16 else 0 for t in times],
                           load_kw=[1.0] * hours, battery=BATTERY, grid_connected=False,
                           strategy='OFF_GRID_LOAD_FOLLOWING', time_basis='CALENDAR_YEAR', timezone='UTC',
                           input_source='synthetic full year', critical_load_kw=[.5] * hours)
    first = simulate(data)
    assert first == simulate(data)
    assert first['interval_count'] == hours
    assert len(first['monthly']) == 12
    assert abs(first['annual_balance_residual_kwh']) < 1e-8
    assert all(.1 - 1e-12 <= row['soc'] <= .9 + 1e-12 for row in first['rows'])
    assert math.fsum(m['pv_kwh'] for m in first['monthly']) == first['annual']['pv_kwh']


def test_zero_export_grid_limits_critical_priority_and_outages():
    data = simulation_input(pv=(10, 0, 0), load=(1, 3, 3), critical_load_kw=[1, 1, 1])
    data = data.model_copy(update={'grid_connected': True, 'strategy': 'ZERO_EXPORT',
                                  'import_limit_kw': 1, 'grid_available': [True, True, False]})
    out = simulate(data)
    assert out['annual']['grid_export_kwh'] == 0
    assert out['annual']['curtailment_kwh'] == 9
    assert out['annual']['unserved_kwh'] == 5
    assert out['annual']['critical_unserved_kwh'] == 1
    assert out['reliability']['critical_load_coverage_fraction'] == pytest.approx(2 / 3)


def test_backup_reserve_released_only_in_outage():
    battery = {**BATTERY, 'initial_soc': .5, 'reserve_soc': .5}
    data = simulation_input(pv=(0, 0), load=(1, 1), battery=battery)
    out = simulate(data.model_copy(update={'grid_connected': True, 'strategy': 'BACKUP_RESERVE',
                                          'grid_available': [True, False]}))
    assert out['rows'][0]['battery_discharge_ac_kwh'] == 0
    assert out['rows'][1]['battery_discharge_ac_kwh'] == 1


def test_zero_load_and_depleted_battery_are_not_false_reliability():
    out = simulate(simulation_input(pv=(0,), load=(0,), battery=BATTERY))
    assert out['reliability']['lpsp_energy_fraction'] is None
    assert out['reliability']['critical_load_coverage_fraction'] is None
    assert simulate(simulation_input(pv=(0,), load=(2,), battery=BATTERY))['annual']['unserved_kwh'] == 2


@pytest.mark.parametrize('change', ['duplicate', 'missing', 'naive', 'length', 'critical', 'incomplete_year'])
def test_time_series_rejects_ambiguous_or_missing_intervals(change):
    raw = simulation_input().model_dump()
    if change == 'duplicate': raw['timestamps'][1] = raw['timestamps'][0]
    if change == 'missing': raw['timestamps'][1] += timedelta(hours=1)
    if change == 'naive': raw['timestamps'][0] = raw['timestamps'][0].replace(tzinfo=None)
    if change == 'length': raw['load_kw'] = [1]
    if change == 'critical': raw['critical_load_kw'] = [2, 2]
    if change == 'incomplete_year': raw['time_basis'] = 'CALENDAR_YEAR'
    with pytest.raises(ValueError): simulate(SimulationInput(**raw))


def test_dst_offsets_are_consecutive_in_utc():
    raw = simulation_input().model_dump()
    raw['timestamps'] = [datetime.fromisoformat('2025-11-02T01:00:00-04:00'),
                         datetime.fromisoformat('2025-11-02T01:00:00-05:00')]
    raw['timezone'] = 'America/New_York'
    assert simulate(SimulationInput(**raw))['interval_count'] == 2


@pytest.mark.parametrize('source,target,value,expected', [('kW', 'W', 2, 2000), ('MWh', 'kWh', 2, 2000),
    ('mA', 'A', 50, .05), ('mm', 'm', 2, .002), ('ha', 'm2', 2, 20000),
    ('degC', 'K', 25, 298.15), ('%', 'fraction', 20, .2), ('%/degC', 'fraction/degC', -.3, -.003)])
def test_units_round_trip(source, target, value, expected):
    assert convert(value, source, target) == pytest.approx(expected)
    assert convert(convert(value, source, target), target, source) == pytest.approx(value)


@pytest.mark.parametrize('value,source,target', [(1, 'W', 'Wh'), (1, 'IRR', 'TOMAN'),
                                             (float('nan'), 'W', 'W'), (True, 'W', 'W'), (1, 'V/degC', '%/degC')])
def test_bad_units_fail_closed(value, source, target):
    with pytest.raises(ValueError): convert(value, source, target)


def test_nonfinite_and_unknown_fields_rejected():
    with pytest.raises(ValidationError): simulation_input(pv=(float('inf'),), load=(1,))
    with pytest.raises(ValidationError): simulation_input(battery={**BATTERY, 'initial_soc': .99})
    with pytest.raises(ValueError): simulate(simulation_input(battery={**BATTERY, 'pcs_compatible': False}))


def test_half_hour_timestep_energy_balance_and_peak_reduction():
    times = [datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=30 * i) for i in range(4)]
    battery = {**BATTERY, 'initial_soc': .9, 'reserve_soc': .1}
    data = SimulationInput(timestamps=times, pv_ac_kw=[0, 0, 0, 0], load_kw=[4, 4, 4, 4],
                           battery=battery, grid_connected=True, strategy='PEAK_REDUCTION',
                           peak_import_target_kw=2, timestep_hours=.5, time_basis='PARTIAL', timezone='UTC',
                           input_source='half-hour golden')
    out = simulate(data)
    assert out['interval_hours'] == .5
    assert out['dispatch']['achieved_peak_import_kw'] <= 2 + 1e-12
    assert abs(out['annual_balance_residual_kwh']) < 1e-10
    assert all(abs(row['balance_residual_kwh']) < 1e-10 for row in out['rows'])


def test_timestep_mismatch_is_rejected_without_resampling():
    raw = simulation_input().model_dump()
    raw['timestep_hours'] = .5
    with pytest.raises(ValueError):
        simulate(SimulationInput(**raw))


def test_explicit_outage_resilience_survival_metrics():
    battery = {**BATTERY, 'initial_soc': .5, 'reserve_soc': .2}
    data = simulation_input(
        pv=(0, 0, 0, 0), load=(1, 1, 1, 1), critical_load_kw=[1, 1, 1, 1],
        battery=battery, grid_connected=True, strategy='BACKUP_RESERVE',
        grid_available=[True, False, False, True])
    out = simulate(data)
    r = out['resilience']
    assert r['outage_count'] == 1
    assert r['outage_events'][0]['duration_hours'] == 2
    assert r['outage_events'][0]['critical_load_kwh'] == 2
    assert r['outage_events'][0]['served_critical_kwh'] == 2
    assert r['outage_events'][0]['unserved_critical_kwh'] == 0
    assert r['outage_events'][0]['survival_duration_hours'] == 2


def test_resilience_survival_stops_at_first_critical_shortfall():
    battery = {**BATTERY, 'nominal_energy_kwh': 1, 'initial_soc': .9, 'soc_min': 0, 'reserve_soc': 0,
               'discharge_power_kw': 1}
    data = simulation_input(
        pv=(0, 0, 0), load=(1, 1, 1), critical_load_kw=[1, 1, 1],
        battery=battery, grid_connected=True, strategy='BACKUP_RESERVE',
        grid_available=[False, False, False])
    out = simulate(data)
    event = out['resilience']['outage_events'][0]
    assert event['survival_duration_hours'] == 0
    assert event['unserved_critical_kwh'] > 0
