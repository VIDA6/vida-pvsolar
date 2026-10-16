"""Deterministic local PV physics chain.

The implementation intentionally stays modest and auditable:
NOAA-style solar position approximation, isotropic-sky POA transposition,
NOCT cell-temperature approximation, linear Pmax temperature correction,
constant inverter efficiency and AC clipping.  No shading, spectral, IAM,
bifacial, tracker or terrain model is invented here.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .models import SolarPhysicsProfileInput, ModuleSpec, InverterSpec, LossInput
from .analytics import loss_tree
from .losses import split_factors, resolve_boundary
from ..services.engineering_common import finite_tree
from ..services.pv_electrical import corrected

METHOD = "noaa_isotropic_noct_linear_pv_v1"


def _validate_profile(data: SolarPhysicsProfileInput) -> list[datetime]:
    zone = ZoneInfo(data.timezone)
    dt = timedelta(hours=float(data.timestep_hours))
    times = [row.timestamp for row in data.weather]
    if any(t.tzinfo is None or t.utcoffset() is None for t in times):
        raise ValueError("Every weather timestamp must be timezone-aware")
    utc = [t.astimezone(timezone.utc) for t in times]
    if any(b <= a for a, b in zip(utc, utc[1:])):
        raise ValueError("Weather timestamps must be strictly increasing and unique")
    if any(abs((b - a).total_seconds() - dt.total_seconds()) > 1e-6 for a, b in zip(utc, utc[1:])):
        raise ValueError("Weather timestamps must be contiguous at timestep_hours; no implicit resampling")
    if data.time_basis == "CALENDAR_YEAR":
        local0 = utc[0].astimezone(zone)
        start = datetime(local0.year, 1, 1, tzinfo=zone)
        end = datetime(local0.year + 1, 1, 1, tzinfo=zone)
        duration_h = (end.astimezone(timezone.utc) - start.astimezone(timezone.utc)).total_seconds() / 3600
        expected = duration_h / data.timestep_hours
        if not math.isclose(expected, round(expected), abs_tol=1e-9):
            raise ValueError("timestep_hours does not evenly divide the local calendar year")
        if utc[0] != start.astimezone(timezone.utc) or utc[-1] + dt != end.astimezone(timezone.utc) or len(utc) != round(expected):
            raise ValueError("CALENDAR_YEAR requires every contiguous interval in the local year")
    return utc


def solar_position(timestamp: datetime, latitude_deg: float, longitude_deg: float, timezone_name: str) -> dict:
    """Approximate solar position using NOAA fractional-year equations.

    Azimuth is degrees clockwise from north.  This method is appropriate for
    deterministic screening/performance modeling, not high-precision solar
    metrology or legal sun-access studies.
    """
    if not -90 <= latitude_deg <= 90 or not -180 <= longitude_deg <= 180:
        raise ValueError("Invalid latitude/longitude")
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    zone = ZoneInfo(timezone_name)
    local = timestamp.astimezone(zone)
    day = local.timetuple().tm_yday
    hour = local.hour + local.minute / 60 + local.second / 3600 + local.microsecond / 3.6e9
    days = 366 if (local.year % 4 == 0 and (local.year % 100 != 0 or local.year % 400 == 0)) else 365
    gamma = 2 * math.pi / days * (day - 1 + (hour - 12) / 24)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                       - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    decl = (0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
            - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
            - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma))
    offset_minutes = local.utcoffset().total_seconds() / 60
    solar_minutes = (hour * 60 + eqtime + 4 * longitude_deg - offset_minutes) % 1440
    hour_angle_deg = solar_minutes / 4 - 180
    lat = math.radians(latitude_deg)
    ha = math.radians(hour_angle_deg)
    cos_zenith = max(-1.0, min(1.0, math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)))
    zenith = math.acos(cos_zenith)
    elevation_deg = 90 - math.degrees(zenith)
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(lat) - math.tan(decl) * math.cos(lat)))
    azimuth_deg = (az + 180) % 360
    return {
        "method": "NOAA_fractional_year_approximation",
        "zenith_deg": math.degrees(zenith),
        "elevation_deg": elevation_deg,
        "azimuth_deg": azimuth_deg,
        "declination_deg": math.degrees(decl),
        "equation_of_time_min": eqtime,
    }


def plane_of_array(*, ghi_w_m2: float, dni_w_m2: float, dhi_w_m2: float,
                   solar_zenith_deg: float, solar_azimuth_deg: float,
                   surface_tilt_deg: float, surface_azimuth_deg: float, albedo: float) -> dict:
    values = (ghi_w_m2, dni_w_m2, dhi_w_m2)
    if any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("Irradiance components must be finite and nonnegative")
    if not 0 <= albedo <= 1 or not 0 <= surface_tilt_deg <= 90 or not 0 <= surface_azimuth_deg < 360:
        raise ValueError("Invalid surface geometry/albedo")
    elevation = 90 - solar_zenith_deg
    if elevation <= 0:
        return {"poa_beam_w_m2": 0.0, "poa_sky_diffuse_w_m2": 0.0, "poa_ground_reflected_w_m2": 0.0,
                "poa_total_w_m2": 0.0, "cos_incidence": 0.0}
    z = math.radians(solar_zenith_deg)
    beta = math.radians(surface_tilt_deg)
    daz = math.radians(solar_azimuth_deg - surface_azimuth_deg)
    cos_i = math.cos(z) * math.cos(beta) + math.sin(z) * math.sin(beta) * math.cos(daz)
    cos_i = max(0.0, min(1.0, cos_i))
    beam = dni_w_m2 * cos_i
    sky = dhi_w_m2 * (1 + math.cos(beta)) / 2
    ground = ghi_w_m2 * albedo * (1 - math.cos(beta)) / 2
    return {"poa_beam_w_m2": beam, "poa_sky_diffuse_w_m2": sky, "poa_ground_reflected_w_m2": ground,
            "poa_total_w_m2": beam + sky + ground, "cos_incidence": cos_i}


def cell_temperature_noct(ambient_temperature_c: float, poa_w_m2: float, noct_c: float) -> float:
    if not all(math.isfinite(v) for v in (ambient_temperature_c, poa_w_m2, noct_c)) or poa_w_m2 < 0:
        raise ValueError("Invalid NOCT temperature inputs")
    return ambient_temperature_c + (noct_c - 20.0) / 800.0 * poa_w_m2


def dc_power_kw(array_dc_kwp: float, poa_w_m2: float, cell_temperature_c: float,
                power_temperature_coefficient_fraction_per_c: float) -> float:
    if array_dc_kwp <= 0 or poa_w_m2 < 0 or not math.isfinite(cell_temperature_c):
        raise ValueError("Invalid DC power inputs")
    factor = 1 + power_temperature_coefficient_fraction_per_c * (cell_temperature_c - 25.0)
    return max(0.0, array_dc_kwp * poa_w_m2 / 1000.0 * factor)


def inverter_ac_power_kw(pdc_kw: float, efficiency: float, rated_ac_kw: float, *, operating_voltage_v: float | None = None,
                         startup_voltage_v: float | None = None, mppt_min_voltage_v: float | None = None,
                         mppt_max_voltage_v: float | None = None) -> dict:
    if pdc_kw < 0 or rated_ac_kw <= 0 or not 0 < efficiency <= 1:
        raise ValueError("Invalid inverter power inputs")
    voltage_status = "NOT_CHECKED"
    enabled = pdc_kw > 0
    if operating_voltage_v is not None:
        limits = [x for x in (startup_voltage_v, mppt_min_voltage_v, mppt_max_voltage_v) if x is not None]
        if any(x <= 0 for x in limits) or operating_voltage_v <= 0:
            raise ValueError("Invalid inverter voltage inputs")
        voltage_status = "PASS"
        if startup_voltage_v is not None and operating_voltage_v < startup_voltage_v:
            enabled, voltage_status = False, "FAIL"
        if mppt_min_voltage_v is not None and operating_voltage_v < mppt_min_voltage_v:
            enabled, voltage_status = False, "FAIL"
        if mppt_max_voltage_v is not None and operating_voltage_v > mppt_max_voltage_v:
            enabled, voltage_status = False, "FAIL"
    preclip = pdc_kw * efficiency if enabled else 0.0
    ac = min(preclip, rated_ac_kw)
    return {"ac_kw": ac, "conversion_loss_kw": pdc_kw - preclip if enabled else pdc_kw,
            "clipping_kw": max(0.0, preclip - rated_ac_kw), "voltage_status": voltage_status,
            "enabled": enabled}


def simulate_pv_profile(data: SolarPhysicsProfileInput, module: ModuleSpec, inverter: InverterSpec,
                        module_count: int, modules_per_string: int, loss_factors=None) -> dict:
    times = _validate_profile(data)
    if module_count <= 0 or modules_per_string <= 0:
        raise ValueError("module_count and modules_per_string must be positive")
    if module.electrical.power_w is None or module.noct_c is None or module.power_temperature_coefficient_fraction_per_c is None:
        raise ValueError("Solar physics requires module power_w, noct_c and power_temperature_coefficient_fraction_per_c")
    if inverter.electrical.ac_nominal_power_kw is None or inverter.efficiency is None:
        raise ValueError("Solar physics requires inverter ac_nominal_power_kw and efficiency")
    use_pvlib = data.physics_engine == "PVLIB"
    pvlib_version = None
    if use_pvlib:
        from .pvlib_physics import library_version
        pvlib_version = library_version()
    array_dc_kwp = module_count * module.electrical.power_w / 1000
    dt = float(data.timestep_hours)
    factors = LossInput(
        gross_energy_kwh=0,
        basis="GROSS_BEFORE_LISTED_LOSSES",
        ordered_factors=list(loss_factors or []),
    ).ordered_factors
    pre_factors, post_factors = split_factors(factors)
    pre_stats = {
        f.category: {
            "category": f.category, "fraction": f.fraction, "source": f.source,
            "boundary": "PRE_INVERTER_DC", "basis_dc_energy_kwh": 0.0,
            "dc_loss_kwh": 0.0, "basis_energy_kwh": 0.0,
            "loss_kwh": 0.0, "output_energy_kwh": 0.0,
        } for f in pre_factors
    }
    rows = []
    warnings = []
    reference_ac_energy = 0.0
    gross_energy = 0.0
    poa_energy = 0.0
    for point, utc_time in zip(data.weather, times):
        if use_pvlib:
            from .pvlib_physics import solar_position_pvlib, plane_of_array_pvlib
            pos = solar_position_pvlib(utc_time, data.latitude_deg, data.longitude_deg)
        else:
            pos = solar_position(utc_time, data.latitude_deg, data.longitude_deg, data.timezone)
        night_irradiance = pos["elevation_deg"] <= 0 and max(point.ghi_w_m2, point.dni_w_m2, point.dhi_w_m2) > 0
        if night_irradiance:
            warnings.append(f"Night irradiance suppressed at {utc_time.isoformat()}; input quality SUSPECT")
        if use_pvlib:
            poa = plane_of_array_pvlib(
                timestamp=utc_time, ghi_w_m2=point.ghi_w_m2, dni_w_m2=point.dni_w_m2,
                dhi_w_m2=point.dhi_w_m2, solar_zenith_deg=pos["zenith_deg"],
                solar_azimuth_deg=pos["azimuth_deg"], surface_tilt_deg=data.surface_tilt_deg,
                surface_azimuth_deg=data.surface_azimuth_deg, albedo=data.albedo,
                model=data.transposition_model,
            )
        else:
            poa = plane_of_array(
                ghi_w_m2=point.ghi_w_m2, dni_w_m2=point.dni_w_m2, dhi_w_m2=point.dhi_w_m2,
                solar_zenith_deg=pos["zenith_deg"], solar_azimuth_deg=pos["azimuth_deg"],
                surface_tilt_deg=data.surface_tilt_deg, surface_azimuth_deg=data.surface_azimuth_deg,
                albedo=data.albedo,
            )
        tcell = cell_temperature_noct(point.ambient_temperature_c, poa["poa_total_w_m2"], module.noct_c)
        pdc = dc_power_kw(array_dc_kwp, poa["poa_total_w_m2"], tcell, module.power_temperature_coefficient_fraction_per_c)
        operating_v = None
        if module.electrical.vmp_v is not None and module.electrical.vmp_temperature_coefficient is not None and module.electrical.coefficient_unit and module.electrical.reference_temperature_c is not None:
            module_vmp = corrected(module.electrical.vmp_v, module.electrical.vmp_temperature_coefficient,
                                   module.electrical.coefficient_unit, module.electrical.reference_temperature_c, tcell)
            operating_v = module_vmp * modules_per_string if module_vmp is not None else None
        def run_inverter(value: float) -> dict:
            return inverter_ac_power_kw(
                value, inverter.efficiency, inverter.electrical.ac_nominal_power_kw,
                operating_voltage_v=operating_v, startup_voltage_v=inverter.startup_voltage_v,
                mppt_min_voltage_v=inverter.electrical.mppt_min_voltage_v,
                mppt_max_voltage_v=inverter.electrical.mppt_max_voltage_v,
            )

        reference_inv = run_inverter(pdc)
        current_pdc = pdc
        current_inv = reference_inv
        for factor in pre_factors:
            next_pdc = current_pdc * (1.0 - factor.fraction)
            next_inv = run_inverter(next_pdc)
            stat = pre_stats[factor.category]
            stat["basis_dc_energy_kwh"] += current_pdc * dt
            stat["dc_loss_kwh"] += (current_pdc - next_pdc) * dt
            stat["basis_energy_kwh"] += current_inv["ac_kw"] * dt
            stat["loss_kwh"] += max(0.0, current_inv["ac_kw"] - next_inv["ac_kw"]) * dt
            stat["output_energy_kwh"] += next_inv["ac_kw"] * dt
            current_pdc, current_inv = next_pdc, next_inv
        inv = current_inv
        reference_ac_energy += reference_inv["ac_kw"] * dt
        gross_energy += inv["ac_kw"] * dt
        poa_energy += poa["poa_total_w_m2"] * dt / 1000
        rows.append({
            "timestamp": utc_time.isoformat(), **pos, **poa,
            "ambient_temperature_c": point.ambient_temperature_c,
            "cell_temperature_c": tcell, "dc_power_kw": pdc,
            "dc_power_after_explicit_losses_kw": current_pdc,
            "string_vmp_v": operating_v,
            "gross_ac_power_kw": reference_inv["ac_kw"],
            "ac_power_after_pre_inverter_losses_kw": inv["ac_kw"],
            "pre_inverter_ac_equivalent_loss_kw": max(0.0, reference_inv["ac_kw"] - inv["ac_kw"]),
            "inverter_conversion_loss_kw": inv["conversion_loss_kw"],
            "clipping_kw": inv["clipping_kw"],
            "reference_clipping_kw_before_explicit_losses": reference_inv["clipping_kw"],
            "inverter_voltage_status": inv["voltage_status"],
            "input_quality": "SUSPECT" if night_irradiance else "VALID",
        })
    post_tree = loss_tree(LossInput(
        gross_energy_kwh=gross_energy,
        basis="GROSS_BEFORE_LISTED_LOSSES",
        ordered_factors=post_factors,
    ))
    post_multiplier = post_tree["net_energy_kwh"] / gross_energy if gross_energy > 0 else 1.0
    for row in rows:
        row["net_ac_power_kw"] = row["ac_power_after_pre_inverter_losses_kw"] * post_multiplier

    pre_waterfall = [pre_stats[f.category] for f in pre_factors]
    post_waterfall = [
        {**row, "boundary": resolve_boundary(factor)}
        for row, factor in zip(post_tree["waterfall"], post_factors)
    ]
    losses = {
        "method": "staged_loss_boundary_model_v2",
        "gross_energy_kwh": reference_ac_energy,
        "ac_energy_after_pre_inverter_losses_kwh": gross_energy,
        "net_energy_kwh": post_tree["net_energy_kwh"],
        "total_loss_kwh": reference_ac_energy - post_tree["net_energy_kwh"],
        "waterfall": pre_waterfall + post_waterfall,
        "boundary_order": ["PRE_INVERTER_DC", "POST_INVERTER_AC"],
        "limitations": [
            "PRE_INVERTER_DC factors are explicit fractional DC derates propagated through the inverter so clipping interaction is retained.",
            "AC-equivalent loss attribution is counterfactual and does not replace a dedicated physical model for shading, soiling, mismatch or degradation.",
            "POST_INVERTER_AC factors are ordered multiplicative AC-energy derates.",
            "Unknown categories require an explicit boundary; already-modeled orientation/tilt, temperature, inverter efficiency and clipping are rejected.",
        ],
    }
    monthly = {}
    zone = ZoneInfo(data.timezone)
    for row, t in zip(rows, times):
        key = t.astimezone(zone).strftime("%Y-%m")
        monthly[key] = monthly.get(key, 0.0) + row["net_ac_power_kw"] * dt
    period_energy = losses["net_energy_kwh"]
    annual = period_energy if data.time_basis == "CALENDAR_YEAR" else None
    specific_yield = period_energy / array_dc_kwp if array_dc_kwp else None
    pr = period_energy / (array_dc_kwp * poa_energy) if array_dc_kwp and poa_energy > 0 else None
    cf = annual / (array_dc_kwp * len(rows) * dt) if annual is not None and array_dc_kwp and rows else None
    method = METHOD
    libraries = {}
    assumptions = [
        "Solar position uses NOAA fractional-year approximation.",
        "POA uses isotropic sky diffuse and ground-reflected transposition.",
        "Cell temperature uses NOCT approximation with no wind correction.",
        "DC power uses linear Pmax temperature coefficient around 25 degC.",
        "Inverter conversion uses constant supplied efficiency and hard AC clipping.",
        "Explicit loss factors are routed to PRE_INVERTER_DC or POST_INVERTER_AC boundaries; pre-inverter factors propagate through clipping before AC loss attribution.",
    ]
    limitations = [
        "Explicit fractional losses do not substitute for dedicated spectral, IAM, horizon, near-shading, bifacial, tracker, terrain or mismatch solvers.",
        "NOAA approximation is not a substitute for high-precision solar metrology.",
        "Positive irradiance below the modeled horizon is flagged and produces zero PV power rather than being silently treated as daylight.",
    ]
    if use_pvlib:
        method = f"pvlib_{pvlib_version}_{data.transposition_model}_noct_linear_pv_v1"
        libraries = {"pvlib": pvlib_version}
        assumptions[0] = "Solar position uses pvlib get_solarposition with the nrel_numpy method."
        assumptions[1] = f"POA transposition uses pvlib model={data.transposition_model} with explicit GHI/DNI/DHI and albedo."
        limitations[1] = "pvlib solar position/transposition does not by itself validate weather quality, horizon obstruction or site geometry."
    result = {
        "method": method,
        "method_version": "1.2",
        "physics_engine": data.physics_engine,
        "loss_boundary_model": "PRE_INVERTER_DC -> POST_INVERTER_AC",
        "transposition_model": data.transposition_model,
        "library_versions": libraries,
        "production_type": "SIMULATED",
        "source": data.input_source,
        "time_basis": data.time_basis,
        "interval_count": len(rows),
        "interval_hours": dt,
        "array_dc_kwp": array_dc_kwp,
        "gross_ac_energy_kwh": reference_ac_energy,
        "ac_energy_after_pre_inverter_losses_kwh": gross_energy,
        "period_energy_kwh": period_energy,
        "annual_energy_kwh": annual,
        "monthly_energy_kwh": [{"month": k, "energy_kwh": v} for k, v in monthly.items()],
        "specific_yield_kwh_per_kwp": specific_yield,
        "performance_ratio": pr,
        "capacity_factor": cf,
        "poa_irradiation_kwh_m2": poa_energy,
        "losses": losses,
        "rows": rows,
        "warnings": list(dict.fromkeys(warnings)),
        "assumptions": assumptions,
        "limitations": limitations,
    }
    finite_tree(result)
    return result
