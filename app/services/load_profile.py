"""Deterministic schedule-based load profile engine with explicit provenance."""
from __future__ import annotations

import calendar
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ..platform.loads import (
    AggregateProfilesRequest, BillCalibrationRequest, LoadProfileGenerateRequest,
    LoadProfileResult, MeasuredProfileRequest, ProfilePoint, ProjectLoadInstance,
    ProjectLoadSummary,
)
from .engineering_common import finite_tree

RESOLUTION_HOURS = {
    '15_MIN': 0.25,
    'HOURLY': 1.0,
}
FIXED_ENGINE_VERSION = 'vida_load_profile_v1.0'


def _utc_interval_starts(req: LoadProfileGenerateRequest) -> tuple[list[datetime], float]:
    if req.resolution not in RESOLUTION_HOURS:
        base_resolution = 'HOURLY'
    else:
        base_resolution = req.resolution
    dt_h = RESOLUTION_HOURS[base_resolution]
    step = timedelta(hours=dt_h)
    zone = ZoneInfo(req.timezone)
    if req.time_basis == 'CALENDAR_YEAR':
        start_local = datetime(req.calendar_year, 1, 1, tzinfo=zone)
        end_local = datetime(req.calendar_year + 1, 1, 1, tzinfo=zone)
    else:
        start_local = req.period.start.astimezone(zone)
        end_local = req.period.end.astimezone(zone)
    start_utc = start_local.astimezone(timezone.utc)
    end_utc = end_local.astimezone(timezone.utc)
    seconds = (end_utc - start_utc).total_seconds()
    step_seconds = step.total_seconds()
    count = seconds / step_seconds
    if not math.isclose(count, round(count), abs_tol=1e-9):
        raise ValueError('Profile period must be exactly divisible by base timestep')
    return [start_utc + i * step for i in range(round(count))], dt_h


def _window_overlap_fraction(start_minute: float, interval_minutes: float, window) -> float:
    end_minute = start_minute + interval_minutes
    windows = []
    if window.start_minute < window.end_minute:
        windows.append((window.start_minute, window.end_minute))
    else:
        windows.extend([(window.start_minute, 1440), (0, window.end_minute)])
    overlap = 0.0
    for lo, hi in windows:
        overlap += max(0.0, min(end_minute, hi) - max(start_minute, lo))
    return min(1.0, overlap / interval_minutes)


def _schedule_fraction(instance: ProjectLoadInstance, local: datetime, dt_h: float) -> float:
    if instance.schedule is None:
        if instance.operating_hours_per_day is None:
            return 1.0
        return min(1.0, instance.operating_hours_per_day / 24.0)
    if local.date() in set(instance.schedule.holiday_dates):
        return instance.schedule.holiday_multiplier or 0.0
    start_minute = local.hour * 60 + local.minute + local.second / 60.0
    interval_minutes = dt_h * 60.0
    value = 0.0
    for rule in instance.schedule.rules:
        if local.weekday() not in rule.days_of_week or local.month not in rule.months:
            continue
        for window in rule.windows:
            value += rule.multiplier * _window_overlap_fraction(
                start_minute, interval_minutes, window
            )
    return min(1.0, value)


def _season_multiplier(instance: ProjectLoadInstance, month: int) -> float:
    if instance.seasonality is None:
        return 1.0
    return float(instance.seasonality.monthly_multiplier[month - 1])
def _instantaneous_instance_kw(
    instance: ProjectLoadInstance, local: datetime, dt_h: float
) -> tuple[float, float | None, float]:
    schedule_fraction = _schedule_fraction(instance, local, dt_h)
    season = _season_multiplier(instance, local.month)
    duty = instance.cycling.duty_cycle
    connected_kw = instance.typical_power_w * instance.count / 1000.0
    power_kw = (
        connected_kw * schedule_fraction * season * duty
        * instance.coincidence_factor
    )
    standby_kw = instance.standby_power_w * instance.count / 1000.0
    if schedule_fraction <= 0:
        power_kw = standby_kw
    elif standby_kw:
        power_kw = max(power_kw, standby_kw)
    q_kvar = None
    if power_kw > 0 and instance.power_factor is not None:
        pf = instance.power_factor
        q_kvar = power_kw * math.tan(math.acos(pf))
    return power_kw, q_kvar, schedule_fraction


def _is_day(local: datetime, start_min: int, end_min: int) -> bool:
    minute = local.hour * 60 + local.minute
    if start_min < end_min:
        return start_min <= minute < end_min
    return minute >= start_min or minute < end_min


def _base_points(req: LoadProfileGenerateRequest):
    times_utc, dt_h = _utc_interval_starts(req)
    zone = ZoneInfo(req.timezone)
    points = []
    critical_energy = noncritical_energy = 0.0
    interval_details = []
    for timestamp_utc in times_utc:
        local = timestamp_utc.astimezone(zone)
        total_p = 0.0
        total_q = 0.0
        all_pf_known = True
        critical_p = 0.0
        per_load = []
        for instance in req.instances:
            p_kw, q_kvar, schedule_fraction = _instantaneous_instance_kw(
                instance, local, dt_h
            )
            total_p += p_kw
            if p_kw > 0 and q_kvar is None:
                all_pf_known = False
            elif q_kvar is not None:
                total_q += q_kvar
            if instance.criticality != 'NON_CRITICAL':
                critical_p += p_kw
            per_load.append((instance, p_kw, schedule_fraction))
        s_kva = math.hypot(total_p, total_q) if all_pf_known else None
        energy = total_p * dt_h
        critical = critical_p * dt_h
        critical_energy += critical
        noncritical_energy += max(0.0, energy - critical)
        points.append(ProfilePoint(
            timestamp=local, power_kw=total_p, energy_kwh=energy,
            reactive_power_kvar=total_q if all_pf_known else None,
            apparent_power_kva=s_kva, quality='CALCULATED',
        ))
        interval_details.append((local, per_load, critical))
    return points, dt_h, critical_energy, noncritical_energy, interval_details


def _aggregate_points(points: list[ProfilePoint], resolution: str) -> list[ProfilePoint]:
    if resolution in {'15_MIN', 'HOURLY'}:
        return points
    groups = defaultdict(list)
    for point in points:
        if resolution == 'DAILY':
            key = point.timestamp.date()
        elif resolution == 'MONTHLY':
            key = (point.timestamp.year, point.timestamp.month)
        else:
            raise ValueError('Unsupported profile resolution')
        groups[key].append(point)
    out = []
    for _, group in sorted(groups.items(), key=lambda x: x[0]):
        energy = math.fsum(float(p.energy_kwh or 0.0) for p in group)
        hours = len(group)
        avg_kw = energy / hours if hours else 0.0
        kvar_values = [p.reactive_power_kvar for p in group]
        kvar = None if any(v is None for v in kvar_values) else math.fsum(kvar_values) / hours
        kva = math.hypot(avg_kw, kvar) if kvar is not None else None
        out.append(ProfilePoint(
            timestamp=group[0].timestamp, power_kw=avg_kw, energy_kwh=energy,
            reactive_power_kvar=kvar, apparent_power_kva=kva,
            quality='CALCULATED',
        ))
    return out
def _peak_metrics(base_points: list[ProfilePoint], dt_h: float) -> tuple[float, float | None, float]:
    instantaneous = max((float(p.power_kw or 0.0) for p in base_points), default=0.0)
    if math.isclose(dt_h, 0.25):
        peak_15 = instantaneous
        groups = [
            base_points[i:i + 4] for i in range(0, len(base_points), 4)
            if len(base_points[i:i + 4]) == 4
        ]
        peak_hour = max(
            (math.fsum(float(p.energy_kwh or 0.0) for p in g) for g in groups),
            default=0.0,
        )
    else:
        peak_hour = instantaneous
        peak_15 = None
    return instantaneous, peak_15, peak_hour


def _summary_peaks(
    points: list[ProfilePoint], resolution: str
) -> tuple[float, float | None, float | None]:
    peak = max(
        (float(p.power_kw or 0.0) for p in points if p.power_kw is not None),
        default=0.0,
    )
    if resolution == '15_MIN':
        _, peak15, peakhour = _peak_metrics(points, 0.25)
        return peak, peak15, peakhour
    if resolution == 'HOURLY':
        return peak, None, peak
    return peak, None, None


def _day_night_energy(
    points: list[ProfilePoint], start_minute: int, end_minute: int
) -> tuple[float, float]:
    day = night = 0.0
    for point in points:
        energy = float(point.energy_kwh or 0.0)
        if _is_day(point.timestamp, start_minute, end_minute):
            day += energy
        else:
            night += energy
    return day, night


def generate_profile(req: LoadProfileGenerateRequest) -> LoadProfileResult:
    base_points, dt_h, critical_energy, noncritical_energy, details = _base_points(req)
    total = math.fsum(float(p.energy_kwh or 0.0) for p in base_points)
    day = night = 0.0
    for point in base_points:
        if _is_day(
            point.timestamp,
            req.day_night_window.day_start_minute,
            req.day_night_window.day_end_minute,
        ):
            day += float(point.energy_kwh or 0.0)
        else:
            night += float(point.energy_kwh or 0.0)
    instant, peak15, peakhour = _peak_metrics(base_points, dt_h)
    peak_kva_values = [
        p.apparent_power_kva for p in base_points if p.apparent_power_kva is not None
    ]
    peak_kva = max(peak_kva_values) if len(peak_kva_values) == len(base_points) else None
    hours = len(base_points) * dt_h
    load_factor = total / (instant * hours) if instant > 0 and hours > 0 else None
    points = _aggregate_points(base_points, req.resolution)
    confidence = min(
        (i.confidence for i in req.instances),
        key={'UNKNOWN': 0, 'LOW': 1, 'MEDIUM': 2, 'HIGH': 3}.get,
    )
    warnings = []
    if req.day_night_window.source_type == 'ENGINEERING_DEFAULT':
        warnings.append('DAY_NIGHT_WINDOW_ENGINEERING_DEFAULT')
    if any(i.diversity_factor != 1.0 for i in req.instances):
        warnings.append(
            'DIVERSITY_FACTOR_RETAINED_AS_METADATA; coincidence_factor drives interval power'
        )
    result = LoadProfileResult(
        profile_type=req.profile_type, resolution=req.resolution,
        timezone=req.timezone, source_type='USER_INPUT',
        confidence=confidence, points=points, total_energy_kwh=total,
        peak_kw=instant, peak_kva=peak_kva,
        instantaneous_peak_kw=instant, peak_15min_kw=peak15,
        peak_hourly_kw=peakhour,
        day_start_minute=req.day_night_window.day_start_minute,
        day_end_minute=req.day_night_window.day_end_minute,
        day_night_source_reference=req.day_night_window.source_reference,
        day_energy_kwh=day,
        night_energy_kwh=night, critical_energy_kwh=critical_energy,
        noncritical_energy_kwh=noncritical_energy,
        load_factor=load_factor, complete_for_simulation=req.resolution in {'15_MIN', 'HOURLY'},
        assumptions=[
            'Profile power is interval-average AC active power.',
            'Deterministic duty cycle is represented as an interval-average multiplier.',
            'Coincidence factor is explicit per project load instance; no hidden diversity factor is inferred.',
        ],
        warnings=warnings,
    )
    finite_tree(result.model_dump(mode='json'))
    return result
def calibrate_to_bills(req: BillCalibrationRequest) -> LoadProfileResult:
    points = [p.model_copy(deep=True) for p in req.template.points]
    month_targets = {b.month: b.monthly_kwh for b in req.bills}
    grouped = defaultdict(list)
    for index, point in enumerate(points):
        grouped[point.timestamp.strftime('%Y-%m')].append(index)
    warnings = list(req.template.warnings)
    for month, target in month_targets.items():
        indices = grouped.get(month, [])
        if not indices:
            warnings.append(f'BILL_MONTH_NOT_IN_TEMPLATE:{month}')
            continue
        base = math.fsum(float(points[i].energy_kwh or 0.0) for i in indices)
        if base <= 0 and target > 0:
            raise ValueError(f'Cannot calibrate zero-energy template month {month}')
        factor = target / base if base > 0 else 0.0
        for i in indices:
            p = points[i]
            power = None if p.power_kw is None else p.power_kw * factor
            energy = None if p.energy_kwh is None else p.energy_kwh * factor
            q = None if p.reactive_power_kvar is None else p.reactive_power_kvar * factor
            s = None if p.apparent_power_kva is None else p.apparent_power_kva * factor
            points[i] = p.model_copy(update={
                'power_kw': power, 'energy_kwh': energy,
                'reactive_power_kvar': q, 'apparent_power_kva': s,
                'quality': 'ESTIMATED',
            })
    total = math.fsum(float(p.energy_kwh or 0.0) for p in points)
    peak, peak15, peakhour = _summary_peaks(points, req.template.resolution)
    peak_kva_values = [p.apparent_power_kva for p in points if p.apparent_power_kva is not None]
    peak_kva = max(peak_kva_values) if len(peak_kva_values) == len(points) else None
    day, night = _day_night_energy(
        points, req.template.day_start_minute, req.template.day_end_minute
    )
    ratio = total / req.template.total_energy_kwh if req.template.total_energy_kwh > 0 else 0.0
    if req.template.resolution == '15_MIN':
        elapsed_hours = len(points) * 0.25
    elif req.template.resolution == 'HOURLY':
        elapsed_hours = len(points)
    else:
        elapsed_hours = None
    return req.template.model_copy(update={
        'profile_type': 'BILL_CALIBRATED',
        'source_type': 'ESTIMATED',
        'confidence': 'LOW',
        'points': points,
        'total_energy_kwh': total,
        'peak_kw': peak,
        'peak_kva': peak_kva,
        'instantaneous_peak_kw': peak if req.template.resolution in {'15_MIN', 'HOURLY'} else None,
        'peak_15min_kw': peak15,
        'peak_hourly_kw': peakhour,
        'day_energy_kwh': day,
        'night_energy_kwh': night,
        'critical_energy_kwh': req.template.critical_energy_kwh * ratio,
        'noncritical_energy_kwh': req.template.noncritical_energy_kwh * ratio,
        'load_factor': (
            total / (peak * elapsed_hours)
            if peak > 0 and elapsed_hours is not None and elapsed_hours > 0 else None
        ),
        'warnings': [
            *warnings,
            'BILL_CALIBRATED_PROFILE_IS_ESTIMATED',
            'CRITICAL_SPLIT_PROPORTIONALLY_SCALED_AFTER_BILL_CALIBRATION',
        ],
    })
def measured_profile(req: MeasuredProfileRequest) -> LoadProfileResult:
    ordered = sorted(req.points, key=lambda p: p.timestamp.astimezone(timezone.utc))
    if len({p.timestamp.astimezone(timezone.utc) for p in ordered}) != len(ordered):
        raise ValueError('Measured profile timestamps must be unique')
    step_h = RESOLUTION_HOURS.get(req.resolution)
    if step_h is None:
        raise ValueError('Measured profile currently requires 15_MIN or HOURLY resolution')
    expected_seconds = step_h * 3600.0
    for previous, current in zip(ordered, ordered[1:]):
        delta = (
            current.timestamp.astimezone(timezone.utc)
            - previous.timestamp.astimezone(timezone.utc)
        ).total_seconds()
        if not math.isclose(delta, expected_seconds, abs_tol=1e-6):
            raise ValueError(
                'Measured profile must have exact regular timestamps; represent missing intervals explicitly with quality=MISSING'
            )
    points = []
    total = 0.0
    for p in ordered:
        if p.quality == 'MISSING':
            points.append(ProfilePoint(
                timestamp=p.timestamp, power_kw=None, energy_kwh=None, quality='MISSING'
            ))
            continue
        power = p.power_kw
        energy = p.energy_kwh
        if energy is None and power is not None:
            energy = power * step_h
        elif power is None and energy is not None:
            power = energy / step_h
        total += float(energy or 0.0)
        points.append(ProfilePoint(
            timestamp=p.timestamp, power_kw=power, energy_kwh=energy,
            quality=p.quality,
        ))
    complete = all(p.quality != 'MISSING' for p in req.points)
    peak, peak15, peakhour = _summary_peaks(points, req.resolution)
    day, night = _day_night_energy(
        points,
        req.day_night_window.day_start_minute,
        req.day_night_window.day_end_minute,
    )
    warnings = [] if complete else ['MEASURED_PROFILE_HAS_MISSING_POINTS']
    if req.resolution == 'HOURLY':
        warnings.append('PEAK_15MIN_UNAVAILABLE_FROM_HOURLY_MEASUREMENT')
    return LoadProfileResult(
        profile_type='MEASURED', resolution=req.resolution, timezone=req.timezone,
        source_type='MEASURED', confidence=req.confidence, points=points,
        total_energy_kwh=total, peak_kw=peak,
        instantaneous_peak_kw=peak, peak_15min_kw=peak15,
        peak_hourly_kw=peakhour,
        day_start_minute=req.day_night_window.day_start_minute,
        day_end_minute=req.day_night_window.day_end_minute,
        day_night_source_reference=req.day_night_window.source_reference,
        day_energy_kwh=day, night_energy_kwh=night,
        critical_energy_kwh=0.0, noncritical_energy_kwh=total,
        load_factor=(
            total / (peak * len(points) * step_h)
            if peak > 0 and points else None
        ),
        complete_for_simulation=complete,
        assumptions=['No missing measured point is silently filled.'],
        warnings=warnings,
    )


def aggregate_profiles(req: AggregateProfilesRequest) -> LoadProfileResult:
    first = req.profiles[0]
    keys = [p.timestamp.astimezone(timezone.utc) for p in first.points]
    if any(
        [p.timestamp.astimezone(timezone.utc) for p in profile.points] != keys
        or profile.resolution != first.resolution
        or profile.timezone != first.timezone
        or profile.day_start_minute != first.day_start_minute
        or profile.day_end_minute != first.day_end_minute
        for profile in req.profiles[1:]
    ):
        raise ValueError(
            'Profiles must share identical timestamps, resolution, timezone and day/night window'
        )
    points = []
    for idx, timestamp in enumerate(keys):
        rows = [p.points[idx] for p in req.profiles]
        if any(r.power_kw is None or r.energy_kwh is None for r in rows):
            points.append(ProfilePoint(
                timestamp=rows[0].timestamp, power_kw=None, energy_kwh=None,
                quality='MISSING',
            ))
            continue
        p_kw = math.fsum(r.power_kw for r in rows)
        e_kwh = math.fsum(r.energy_kwh for r in rows)
        q_known = all(r.reactive_power_kvar is not None for r in rows)
        q = math.fsum(r.reactive_power_kvar for r in rows) if q_known else None
        s = math.hypot(p_kw, q) if q is not None else None
        points.append(ProfilePoint(
            timestamp=rows[0].timestamp, power_kw=p_kw, energy_kwh=e_kwh,
            reactive_power_kvar=q, apparent_power_kva=s, quality='CALCULATED',
        ))
    total = math.fsum(float(p.energy_kwh or 0.0) for p in points)
    peak, peak15, peakhour = _summary_peaks(points, first.resolution)
    peak_kva_values = [p.apparent_power_kva for p in points if p.apparent_power_kva is not None]
    peak_kva = max(peak_kva_values) if len(peak_kva_values) == len(points) else None
    complete = (
        all(p.complete_for_simulation for p in req.profiles)
        and all(point.quality != 'MISSING' for point in points)
    )
    warnings = list(dict.fromkeys(w for p in req.profiles for w in p.warnings))
    if not complete:
        warnings.append('AGGREGATE_PROFILE_HAS_MISSING_OR_INCOMPLETE_POINTS')
    return first.model_copy(update={
        'profile_type': 'HYBRID',
        'source_type': 'HYBRID',
        'confidence': min(
            (p.confidence for p in req.profiles),
            key={'UNKNOWN': 0, 'LOW': 1, 'MEDIUM': 2, 'HIGH': 3}.get,
        ),
        'points': points,
        'total_energy_kwh': total,
        'peak_kw': peak,
        'peak_kva': peak_kva,
        'instantaneous_peak_kw': (
            peak if first.resolution in {'15_MIN', 'HOURLY'} else None
        ),
        'peak_15min_kw': peak15,
        'peak_hourly_kw': peakhour,
        'day_energy_kwh': math.fsum(p.day_energy_kwh for p in req.profiles),
        'night_energy_kwh': math.fsum(p.night_energy_kwh for p in req.profiles),
        'critical_energy_kwh': math.fsum(p.critical_energy_kwh for p in req.profiles),
        'noncritical_energy_kwh': math.fsum(p.noncritical_energy_kwh for p in req.profiles),
        'complete_for_simulation': complete,
        'warnings': warnings,
    })


def summarize_project(
    instances: list[ProjectLoadInstance], profile: LoadProfileResult,
    *, largest_starting_kva: float = 0.0,
) -> ProjectLoadSummary:
    connected = math.fsum(
        (i.rated_power_w or i.typical_power_w) * i.count / 1000.0 for i in instances
    )
    motor_kw = math.fsum(
        i.motor_parameters.rated_power_kw * i.count
        for i in instances if i.motor_parameters is not None
    )
    largest_motor = max(
        (i.motor_parameters.rated_power_kw for i in instances if i.motor_parameters),
        default=0.0,
    )
    phase_connected = {'L1': 0.0, 'L2': 0.0, 'L3': 0.0, 'DC': 0.0, 'UNASSIGNED': 0.0}
    for instance in instances:
        kw = (instance.rated_power_w or instance.typical_power_w) * instance.count / 1000.0
        if instance.phase_assignment == 'THREE_PHASE':
            share = kw / 3.0
            phase_connected['L1'] += share
            phase_connected['L2'] += share
            phase_connected['L3'] += share
        elif instance.phase_assignment in phase_connected:
            phase_connected[instance.phase_assignment] += kw
        else:
            phase_connected['UNASSIGNED'] += kw
    ac_values = [phase_connected['L1'], phase_connected['L2'], phase_connected['L3']]
    ac_avg = math.fsum(ac_values) / 3.0
    phase_imbalance = (
        (max(ac_values) - min(ac_values)) / ac_avg * 100.0
        if ac_avg > 0 else None
    )
    daily = profile.total_energy_kwh
    annual = None
    if profile.points:
        start = profile.points[0].timestamp
        end = profile.points[-1].timestamp
        days = max(1, (end.date() - start.date()).days + 1)
        daily = profile.total_energy_kwh / days
        if days in {365, 366}:
            annual = profile.total_energy_kwh
    return ProjectLoadSummary(
        connected_load_kw=connected, estimated_peak_kw=profile.peak_kw,
        peak_kva=profile.peak_kva, daily_energy_kwh=daily,
        annual_energy_kwh=annual, day_energy_kwh=profile.day_energy_kwh,
        night_energy_kwh=profile.night_energy_kwh,
        critical_energy_kwh=profile.critical_energy_kwh,
        noncritical_energy_kwh=profile.noncritical_energy_kwh,
        motor_running_kw=motor_kw, largest_motor_kw=largest_motor,
        largest_starting_kva=largest_starting_kva,
        phase_connected_kw=phase_connected,
        phase_imbalance_percent=phase_imbalance,
    )
