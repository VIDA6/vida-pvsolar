from datetime import datetime, timedelta, timezone

import math
import pytest

from app.platform.loads import (
    AggregateProfilesRequest, BillingMonth, BillCalibrationRequest,
    CyclingPattern, DayNightWindow, LoadProfileGenerateRequest,
    MeasuredPoint, MeasuredProfileRequest, ProfilePeriod,
    ProjectLoadInstance, ScheduleRule, ScheduleTemplate, ScheduleWindow,
    StochasticLoadFoundation,
)
from app.services.load_profile import (
    aggregate_profiles, calibrate_to_bills, generate_profile,
    measured_profile, summarize_project,
)
from app.platform.units import convert


def instance(instance_id='load.fixture.1', **updates):
    values = dict(
        instance_id=instance_id,
        name='TEST FIXTURE load',
        count=1,
        rated_power_w=1000,
        typical_power_w=1000,
        standby_power_w=0,
        voltage_v=230,
        phase='SINGLE_PHASE',
        frequency_hz=50,
        power_factor=1.0,
        criticality='NON_CRITICAL',
        phase_assignment='L1',
        cycling=CyclingPattern(duty_cycle=1.0),
        source_type='USER_INPUT',
        source_reference='TEST FIXTURE project load',
        confidence='HIGH',
    )
    values.update(updates)
    return ProjectLoadInstance(**values)


def partial_request(*instances, resolution='HOURLY', start=None, end=None, **updates):
    start = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = end or start + timedelta(days=1)
    values = dict(
        instances=list(instances) or [instance()],
        resolution=resolution,
        timezone='UTC',
        time_basis='PARTIAL',
        period=ProfilePeriod(start=start, end=end),
        day_night_window=DayNightWindow(
            day_start_minute=360, day_end_minute=1080,
            source_type='USER_INPUT', source_reference='TEST FIXTURE 06-18'
        ),
    )
    values.update(updates)
    return LoadProfileGenerateRequest(**values)
def test_constant_hourly_profile_conserves_energy_and_day_night_split():
    result = generate_profile(partial_request(instance()))
    assert len(result.points) == 24
    assert math.isclose(result.total_energy_kwh, 24.0)
    assert math.isclose(result.day_energy_kwh, 12.0)
    assert math.isclose(result.night_energy_kwh, 12.0)
    assert result.peak_kw == 1.0
    assert result.peak_hourly_kw == 1.0
    assert result.peak_15min_kw is None
    assert result.load_factor == 1.0


def test_15_min_profile_has_96_points_and_consistent_hourly_peak():
    result = generate_profile(
        partial_request(instance(), resolution='15_MIN')
    )
    assert len(result.points) == 96
    assert math.isclose(result.total_energy_kwh, 24.0)
    assert result.peak_15min_kw == 1.0
    assert result.peak_hourly_kw == 1.0


@pytest.mark.parametrize('year,count', [(2025, 8760), (2024, 8784)])
def test_calendar_year_hour_counts(year, count):
    result = generate_profile(LoadProfileGenerateRequest(
        instances=[instance()],
        resolution='HOURLY',
        timezone='UTC',
        time_basis='CALENDAR_YEAR',
        calendar_year=year,
    ))
    assert len(result.points) == count
    assert math.isclose(result.total_energy_kwh, float(count))


def test_dst_calendar_year_keeps_exact_utc_hour_axis():
    result = generate_profile(LoadProfileGenerateRequest(
        instances=[instance()],
        resolution='HOURLY',
        timezone='America/New_York',
        time_basis='CALENDAR_YEAR',
        calendar_year=2025,
    ))
    utc_times = [p.timestamp.astimezone(timezone.utc) for p in result.points]
    assert len(utc_times) == 8760
    assert len(set(utc_times)) == 8760
    assert all(
        (b - a) == timedelta(hours=1)
        for a, b in zip(utc_times, utc_times[1:])
    )
def test_schedule_weekday_window_and_daily_monthly_resolution():
    schedule = ScheduleTemplate(
        schedule_id='schedule.fixture.office',
        rules=[ScheduleRule(
            days_of_week=[0],
            months=[1],
            windows=[ScheduleWindow(start_minute=540, end_minute=1020)],
            multiplier=1.0,
        )],
        source_type='USER_INPUT',
        source_reference='TEST FIXTURE Monday 09-17',
    )
    monday = datetime(2026, 1, 5, tzinfo=timezone.utc)
    hourly = generate_profile(partial_request(
        instance(schedule=schedule),
        start=monday, end=monday + timedelta(days=1),
    ))
    assert math.isclose(hourly.total_energy_kwh, 8.0)

    daily = generate_profile(partial_request(
        instance(), resolution='DAILY',
        start=monday, end=monday + timedelta(days=2),
    ))
    assert len(daily.points) == 2
    assert math.isclose(daily.total_energy_kwh, 48.0)
    assert daily.peak_15min_kw is None

    monthly = generate_profile(partial_request(
        instance(), resolution='MONTHLY',
        start=datetime(2026, 1, 1, tzinfo=timezone.utc),
        end=datetime(2026, 2, 1, tzinfo=timezone.utc),
    ))
    assert len(monthly.points) == 1
    assert math.isclose(monthly.total_energy_kwh, 31 * 24)


def test_critical_and_noncritical_energy_are_separated():
    result = generate_profile(partial_request(
        instance('critical', criticality='CRITICAL'),
        instance('normal', criticality='NON_CRITICAL'),
    ))
    assert math.isclose(result.total_energy_kwh, 48.0)
    assert math.isclose(result.critical_energy_kwh, 24.0)
    assert math.isclose(result.noncritical_energy_kwh, 24.0)


def test_stochastic_foundation_is_metadata_not_silent_random_engine():
    foundation = StochasticLoadFoundation(
        occupancy_reference='TEST FIXTURE occupancy chain',
        start_time_distribution='normal(18:00, 60min)',
        duration_distribution='lognormal fixture',
        event_probability=0.4,
        random_seed=42,
    )
    assert foundation.random_seed == 42
    assert foundation.occupancy_reference.startswith('TEST FIXTURE')
def test_measured_profile_requires_exact_spacing_and_explicit_missing_points():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match='exact regular timestamps'):
        measured_profile(MeasuredProfileRequest(
            points=[
                MeasuredPoint(timestamp=start, power_kw=1),
                MeasuredPoint(timestamp=start + timedelta(hours=2), power_kw=1),
            ],
            resolution='HOURLY', timezone='UTC',
            source_reference='TEST FIXTURE meter',
        ))

    result = measured_profile(MeasuredProfileRequest(
        points=[
            MeasuredPoint(timestamp=start, power_kw=1),
            MeasuredPoint(
                timestamp=start + timedelta(hours=1),
                quality='MISSING',
            ),
            MeasuredPoint(timestamp=start + timedelta(hours=2), power_kw=2),
        ],
        resolution='HOURLY', timezone='UTC',
        source_reference='TEST FIXTURE meter',
    ))
    assert result.complete_for_simulation is False
    assert result.points[1].power_kw is None
    assert 'MEASURED_PROFILE_HAS_MISSING_POINTS' in result.warnings
    assert result.peak_15min_kw is None


def test_bill_calibration_hits_monthly_energy_target_and_recomputes_day_night():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    template = generate_profile(partial_request(
        instance(), start=start, end=start + timedelta(days=2)
    ))
    calibrated = calibrate_to_bills(BillCalibrationRequest(
        template=template,
        bills=[BillingMonth(month='2026-01', monthly_kwh=96)],
    ))
    assert math.isclose(calibrated.total_energy_kwh, 96.0)
    assert math.isclose(calibrated.peak_kw, 2.0)
    assert math.isclose(
        calibrated.day_energy_kwh + calibrated.night_energy_kwh,
        calibrated.total_energy_kwh,
    )
    assert calibrated.profile_type == 'BILL_CALIBRATED'
    assert calibrated.confidence == 'LOW'
def test_aggregate_profiles_conserves_energy_and_recomputes_peak():
    a = generate_profile(partial_request(instance('a')))
    b = generate_profile(partial_request(instance('b')))
    result = aggregate_profiles(AggregateProfilesRequest(profiles=[a, b]))
    assert math.isclose(result.total_energy_kwh, 48.0)
    assert math.isclose(result.peak_kw, 2.0)
    assert result.peak_hourly_kw == 2.0
    assert result.profile_type == 'HYBRID'


def test_project_summary_reports_connected_phase_balance():
    a = instance('l1', phase_assignment='L1', typical_power_w=1000)
    b = instance(
        'l2', phase_assignment='L2', rated_power_w=500, typical_power_w=500
    )
    c = instance(
        '3ph', phase='THREE_PHASE', phase_assignment='THREE_PHASE',
        typical_power_w=3000, rated_power_w=3000,
    )
    profile = generate_profile(partial_request(a, b, c))
    summary = summarize_project([a, b, c], profile, largest_starting_kva=25)
    assert math.isclose(summary.connected_load_kw, 4.5)
    assert math.isclose(summary.phase_connected_kw['L1'], 2.0)
    assert math.isclose(summary.phase_connected_kw['L2'], 1.5)
    assert math.isclose(summary.phase_connected_kw['L3'], 1.0)
    assert math.isclose(summary.phase_imbalance_percent, 66.66666666666666)
    assert summary.largest_starting_kva == 25


def test_phase7_explicit_unit_conversions():
    assert convert(1, 'kVA', 'VA') == 1000
    assert convert(1, 'kvar', 'var') == 1000
    assert convert(1, 'h', 's') == 3600
    assert convert(15, 'min', 's') == 900
