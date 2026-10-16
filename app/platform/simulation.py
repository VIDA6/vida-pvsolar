"""Deterministic AC-bus PV/load/BESS/grid dispatch with explicit constant timestep."""
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .models import SimulationInput
from ..services.engineering_common import finite_tree

METHOD = 'ac_bus_load_following_v2'


def validate_time(data: SimulationInput) -> list[datetime]:
    zone = ZoneInfo(data.timezone)
    times = data.timestamps
    if any(t.tzinfo is None or t.utcoffset() is None for t in times):
        raise ValueError('Every timestamp must be timezone-aware; ambiguous local times need an explicit offset')
    utc = [t.astimezone(timezone.utc) for t in times]
    expected_step = timedelta(hours=float(data.timestep_hours))
    if any(b <= a for a, b in zip(utc, utc[1:])):
        raise ValueError('Timestamps must be ordered and unique')
    if any(abs((b - a).total_seconds() - expected_step.total_seconds()) > 1e-6 for a, b in zip(utc, utc[1:])):
        raise ValueError('Timestamps must be contiguous at timestep_hours in UTC; no implicit resampling')
    size = len(times)
    if data.pv_ac_kw is None:
        raise ValueError('pv_ac_kw is required by the standalone dispatch engine')
    for series in (data.pv_ac_kw, data.load_kw, data.critical_load_kw, data.grid_available):
        if series is not None and len(series) != size:
            raise ValueError('All interval series must have the same length')
    if data.critical_load_kw is not None and any(c > l for c, l in zip(data.critical_load_kw, data.load_kw)):
        raise ValueError('Critical load cannot exceed total load')
    if data.strategy == 'OFF_GRID_LOAD_FOLLOWING' and data.grid_connected:
        raise ValueError('Off-grid strategy requires grid_connected=false')
    if data.strategy == 'PEAK_REDUCTION':
        if not data.grid_connected or data.peak_import_target_kw is None:
            raise ValueError('PEAK_REDUCTION requires grid_connected=true and peak_import_target_kw')
    if data.time_basis == 'CALENDAR_YEAR':
        start_local = utc[0].astimezone(zone)
        expected_start = datetime(start_local.year, 1, 1, tzinfo=zone)
        expected_end = datetime(start_local.year + 1, 1, 1, tzinfo=zone)
        duration_h = (expected_end.astimezone(timezone.utc) - expected_start.astimezone(timezone.utc)).total_seconds() / 3600
        expected_count = duration_h / data.timestep_hours
        if not math.isclose(expected_count, round(expected_count), abs_tol=1e-9):
            raise ValueError('timestep_hours does not evenly divide the local calendar year')
        if (utc[0] != expected_start.astimezone(timezone.utc) or
                utc[-1] + expected_step != expected_end.astimezone(timezone.utc) or
                size != round(expected_count)):
            raise ValueError('CALENDAR_YEAR requires every contiguous interval in the local year')
    return utc


def simulate(data: SimulationInput) -> dict:
    times = validate_time(data)
    dt = float(data.timestep_hours)
    battery = data.battery
    if battery and (battery.bms_compatible is False or battery.pcs_compatible is False):
        raise ValueError('Explicitly incompatible BESS cannot be simulated as a connected bank')
    energy = battery.initial_soc * battery.nominal_energy_kwh if battery else 0.0
    initial = energy
    rows, depletion_events = [], 0
    previously_depleted = False
    for i, timestamp in enumerate(times):
        pv_kw, load_kw = data.pv_ac_kw[i], data.load_kw[i]
        pv, load = pv_kw * dt, load_kw * dt
        grid = data.grid_connected and (data.grid_available is None or data.grid_available[i])
        direct = min(pv, load)
        surplus, deficit = pv - direct, load - direct
        before = energy
        charge = discharge = conversion_loss = 0.0
        if battery:
            maximum = battery.nominal_energy_kwh * battery.soc_max
            floor_soc = battery.soc_min if data.strategy == 'BACKUP_RESERVE' and not grid else battery.reserve_soc
            minimum = battery.nominal_energy_kwh * floor_soc
            c_rate_power_kw = battery.nominal_energy_kwh * battery.max_c_rate_per_hour if battery.max_c_rate_per_hour is not None else math.inf
            max_charge_input_kwh = min(battery.charge_power_kw, c_rate_power_kw) * dt
            charge = min(surplus, max_charge_input_kwh, max(0.0, maximum - energy) / battery.charge_efficiency)
            energy += charge * battery.charge_efficiency
            surplus -= charge
            max_discharge_output_kwh = min(battery.discharge_power_kw, c_rate_power_kw) * dt
            discharge_target = deficit
            if data.strategy == 'PEAK_REDUCTION' and grid:
                discharge_target = max(0.0, deficit - data.peak_import_target_kw * dt)
            discharge = min(discharge_target, max_discharge_output_kwh,
                            max(0.0, energy - minimum) * battery.discharge_efficiency)
            energy -= discharge / battery.discharge_efficiency
            deficit -= discharge
            conversion_loss = charge * (1 - battery.charge_efficiency) + discharge * (1 / battery.discharge_efficiency - 1)
            depleted = energy <= minimum + 1e-9
            if depleted and not previously_depleted:
                depletion_events += 1
            previously_depleted = depleted
        import_limit_kwh = data.import_limit_kw * dt if data.import_limit_kw is not None else math.inf
        imported = min(deficit, import_limit_kwh) if grid else 0.0
        unserved = max(0.0, deficit - imported)
        export_limit_kw = 0.0 if data.strategy == 'ZERO_EXPORT' else data.export_limit_kw
        export_limit_kwh = export_limit_kw * dt if export_limit_kw is not None else math.inf
        exported = min(surplus, export_limit_kwh) if grid else 0.0
        curtailment = max(0.0, surplus - exported)
        critical = data.critical_load_kw[i] * dt if data.critical_load_kw is not None else None
        critical_unserved = max(0.0, critical - (load - unserved)) if critical is not None else None
        delta = energy - before
        residual = math.fsum([pv, imported, unserved, -load, -exported, -curtailment, -conversion_loss, -delta])
        tolerance = 1e-9 * max(1.0, pv, load, before)
        if abs(residual) > tolerance:
            raise ArithmeticError('Timestep energy balance invariant violated')
        rows.append({'timestamp': timestamp.isoformat(), 'timestep_hours': dt, 'pv_kwh': pv, 'load_kwh': load,
                     'pv_direct_kwh': direct, 'battery_charge_ac_kwh': charge, 'battery_discharge_ac_kwh': discharge,
                     'grid_import_kwh': imported, 'grid_export_kwh': exported, 'curtailment_kwh': curtailment,
                     'unserved_kwh': unserved, 'critical_load_kwh': critical, 'critical_unserved_kwh': critical_unserved,
                     'conversion_loss_kwh': conversion_loss, 'stored_energy_delta_kwh': delta,
                     'stored_energy_kwh': energy, 'soc': energy / battery.nominal_energy_kwh if battery else None,
                     'balance_residual_kwh': residual})
    keys = [key for key in rows[0] if key.endswith('_kwh') and key not in {'stored_energy_kwh', 'balance_residual_kwh'}]

    def totals(group):
        return {key: math.fsum(row[key] for row in group) if group[0][key] is not None else None for key in keys}

    annual = totals(rows)
    monthly_groups = {}
    zone = ZoneInfo(data.timezone)
    for row, t in zip(rows, times):
        month = t.astimezone(zone).strftime('%Y-%m')
        monthly_groups.setdefault(month, []).append(row)
    monthly = [{'month': month, **totals(group)} for month, group in monthly_groups.items()]
    critical_total = annual['critical_load_kwh']
    coverage = 1 - annual['critical_unserved_kwh'] / critical_total if critical_total else None
    annual_balance = math.fsum([annual['pv_kwh'], annual['grid_import_kwh'], annual['unserved_kwh'],
                              -annual['load_kwh'], -annual['grid_export_kwh'], -annual['curtailment_kwh'],
                              -annual['conversion_loss_kwh'], -(energy - initial)])
    peak_import_kw = max((row['grid_import_kwh'] / dt for row in rows), default=0.0)

    resilience = None
    if data.grid_connected and data.grid_available is not None and data.critical_load_kw is not None:
        events = []
        start = None
        for i, available in enumerate(data.grid_available + [True]):
            if not available and start is None:
                start = i
            elif available and start is not None:
                event_rows = rows[start:i]
                first_unserved = next((j for j, row in enumerate(event_rows)
                                       if (row['critical_unserved_kwh'] or 0.0) > 1e-12), None)
                survival_h = (first_unserved if first_unserved is not None else len(event_rows)) * dt
                soc_values = [row['soc'] for row in event_rows if row['soc'] is not None]
                events.append({
                    'start': rows[start]['timestamp'],
                    'duration_hours': len(event_rows) * dt,
                    'critical_load_kwh': math.fsum((row['critical_load_kwh'] or 0.0) for row in event_rows),
                    'served_critical_kwh': math.fsum((row['critical_load_kwh'] or 0.0) - (row['critical_unserved_kwh'] or 0.0) for row in event_rows),
                    'unserved_critical_kwh': math.fsum((row['critical_unserved_kwh'] or 0.0) for row in event_rows),
                    'survival_duration_hours': survival_h,
                    'minimum_soc': min(soc_values) if soc_values else None,
                })
                start = None
        resilience = {
            'outage_events': events,
            'outage_count': len(events),
            'minimum_survival_duration_hours': min((e['survival_duration_hours'] for e in events), default=None),
            'total_served_critical_kwh': math.fsum(e['served_critical_kwh'] for e in events),
            'total_unserved_critical_kwh': math.fsum(e['unserved_critical_kwh'] for e in events),
            'method': 'explicit_grid_outage_critical_load_v1',
            'limitations': ['Only explicit supplied grid outages are evaluated; no outage probability/statistics are inferred.'],
        }

    output = {'method': METHOD, 'method_version': '2.0', 'production_type': 'SIMULATED',
            'time_basis': data.time_basis, 'interval_hours': dt, 'interval_count': len(rows),
            'source': data.input_source, 'annual': annual, 'monthly': monthly, 'rows': rows,
            'initial_stored_energy_kwh': initial, 'final_stored_energy_kwh': energy,
            'annual_balance_residual_kwh': annual_balance,
            'dispatch': {'strategy': data.strategy, 'peak_import_target_kw': data.peak_import_target_kw,
                         'achieved_peak_import_kw': peak_import_kw},
            'resilience': resilience,
            'reliability': {'served_energy_kwh': annual['load_kwh'] - annual['unserved_kwh'],
                            'unserved_energy_kwh': annual['unserved_kwh'],
                            'lpsp_energy_fraction': annual['unserved_kwh'] / annual['load_kwh'] if annual['load_kwh'] else None,
                            'critical_load_coverage_fraction': coverage,
                            'battery_depletion_events': depletion_events if battery else None},
            'qa': {'energy_balance': 'PASS', 'manufacturer_compatibility':
                   'PASS' if battery and battery.bms_compatible is True and battery.pcs_compatible is True else 'NOT_CHECKED'},
            'assumptions': ['PV/load inputs are average AC power over each explicit constant timestep.',
                            'AC-coupled storage; charge/discharge efficiencies include PCS conversion.',
                            'PV serves load before storage/grid; no grid charging or simultaneous charging/discharging.',
                            'Critical load is served first; absent grid availability means available whenever grid_connected is true.',
                            'Backup reserve is released only during grid outage/off-grid intervals.',
                            'One bank; fixed capacity during simulation; no standby loss or self-discharge modeled.'],
            'limitations': ['Not a weather-to-PV, voltage/power-flow or manufacturer-approval model.',
                            'PARTIAL results are period totals, never annualized.',
                            'Peak reduction is deterministic import-target dispatch, not tariff optimization.']}
    finite_tree(output)
    return output
