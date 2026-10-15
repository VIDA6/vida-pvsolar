"""Bounded pvlib adapter for solar position and POA transposition.

Vida owns the input/output contract, provenance and downstream power/loss logic.
pvlib supplies selected physical calculations only; no implicit ModelChain defaults
are accepted by this adapter.
"""
from __future__ import annotations

import math
from datetime import datetime

import pandas as pd
import pvlib

METHOD = "pvlib_solarposition_transposition_v1"


def library_version() -> str:
    return pvlib.__version__


def _validate_geometry(latitude_deg: float, longitude_deg: float,
                       surface_tilt_deg: float, surface_azimuth_deg: float,
                       albedo: float) -> None:
    if not -90 <= latitude_deg <= 90 or not -180 <= longitude_deg <= 180:
        raise ValueError("Invalid latitude/longitude")
    if not 0 <= surface_tilt_deg <= 90 or not 0 <= surface_azimuth_deg < 360:
        raise ValueError("Invalid surface geometry")
    if not 0 <= albedo <= 1:
        raise ValueError("Invalid albedo")
def solar_position_pvlib(timestamp: datetime, latitude_deg: float,
                          longitude_deg: float) -> dict:
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    _validate_geometry(latitude_deg, longitude_deg, 0.0, 0.0, 0.0)
    index = pd.DatetimeIndex([timestamp])
    frame = pvlib.solarposition.get_solarposition(
        index, latitude_deg, longitude_deg, method="nrel_numpy"
    )
    row = frame.iloc[0]
    values = {
        "zenith_deg": float(row["apparent_zenith"]),
        "elevation_deg": float(row["apparent_elevation"]),
        "azimuth_deg": float(row["azimuth"]),
        "equation_of_time_min": float(row["equation_of_time"]),
        "true_zenith_deg": float(row["zenith"]),
        "true_elevation_deg": float(row["elevation"]),
    }
    if not all(math.isfinite(v) for v in values.values()):
        raise ValueError("pvlib returned non-finite solar position")
    return {
        "method": "pvlib.solarposition.get_solarposition:nrel_numpy",
        **values,
    }


def plane_of_array_pvlib(*, timestamp: datetime, ghi_w_m2: float,
                         dni_w_m2: float, dhi_w_m2: float,
                         solar_zenith_deg: float, solar_azimuth_deg: float,
                         surface_tilt_deg: float, surface_azimuth_deg: float,
                         albedo: float, model: str) -> dict:
    _validate_geometry(0.0, 0.0, surface_tilt_deg, surface_azimuth_deg, albedo)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    values = (ghi_w_m2, dni_w_m2, dhi_w_m2, solar_zenith_deg, solar_azimuth_deg)
    if any(not math.isfinite(v) for v in values):
        raise ValueError("Irradiance and solar angles must be finite")
    if any(v < 0 for v in (ghi_w_m2, dni_w_m2, dhi_w_m2)):
        raise ValueError("Irradiance components must be nonnegative")
    if model not in {"isotropic", "haydavies", "perez"}:
        raise ValueError("Unsupported pvlib transposition model")
    if solar_zenith_deg >= 90:
        return {
            "poa_beam_w_m2": 0.0,
            "poa_sky_diffuse_w_m2": 0.0,
            "poa_ground_reflected_w_m2": 0.0,
            "poa_total_w_m2": 0.0,
            "cos_incidence": 0.0,
            "transposition_model": model,
        }
    index = pd.DatetimeIndex([timestamp])
    dni_extra = float(pvlib.irradiance.get_extra_radiation(index).iloc[0])
    airmass = float(pvlib.atmosphere.get_relative_airmass(solar_zenith_deg))
    poa = pvlib.irradiance.get_total_irradiance(
        surface_tilt_deg, surface_azimuth_deg,
        solar_zenith_deg, solar_azimuth_deg,
        dni_w_m2, ghi_w_m2, dhi_w_m2,
        dni_extra=dni_extra, airmass=airmass,
        albedo=albedo, model=model,
    )
    beam = max(0.0, float(poa["poa_direct"]))
    sky = max(0.0, float(poa["poa_sky_diffuse"]))
    ground = max(0.0, float(poa["poa_ground_diffuse"]))
    total = max(0.0, float(poa["poa_global"]))
    cos_i = float(pvlib.irradiance.aoi_projection(
        surface_tilt_deg, surface_azimuth_deg,
        solar_zenith_deg, solar_azimuth_deg,
    ))
    cos_i = max(0.0, min(1.0, cos_i))
    result = {
        "poa_beam_w_m2": beam,
        "poa_sky_diffuse_w_m2": sky,
        "poa_ground_reflected_w_m2": ground,
        "poa_total_w_m2": total,
        "cos_incidence": cos_i,
        "transposition_model": model,
    }
    if not all(math.isfinite(v) for v in result.values() if isinstance(v, float)):
        raise ValueError("pvlib returned non-finite POA result")
    return result
