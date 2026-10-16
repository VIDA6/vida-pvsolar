"""Deterministic meteorology calculations and provenance helpers."""
from __future__ import annotations

import hashlib
import math
from datetime import datetime
from statistics import fmean
from typing import Any

from ..platform.evidence import canonical_json
from ..platform.meteorology import (
    AirDensityRequest,
    AirDensityResult,
    WeatherDatasetProvenance,
    WeibullFitResult,
    WindObservation,
    WindRoseBin,
    WindRoseResult,
)


def wind_rose(
    observations: list[WindObservation],
    *,
    direction_bins: int = 16,
    calm_threshold_m_s: float = 0.0,
) -> WindRoseResult:
    if not observations:
        raise ValueError("WIND_ROSE_REQUIRES_OBSERVATIONS")
    if direction_bins < 4 or direction_bins > 72:
        raise ValueError("WIND_ROSE_DIRECTION_BINS_OUT_OF_RANGE")
    if calm_threshold_m_s < 0 or not math.isfinite(calm_threshold_m_s):
        raise ValueError("WIND_ROSE_CALM_THRESHOLD_INVALID")

    total = len(observations)
    width = 360.0 / direction_bins
    counts = [0] * direction_bins
    speeds: list[list[float]] = [[] for _ in range(direction_bins)]
    calm_count = 0

    for obs in observations:
        if obs.wind_speed_m_s <= calm_threshold_m_s:
            calm_count += 1
            continue
        index = min(
            direction_bins - 1,
            int(obs.wind_direction_deg // width),
        )
        counts[index] += 1
        speeds[index].append(float(obs.wind_speed_m_s))

    bins = [
        WindRoseBin(
            direction_start_deg=i * width,
            direction_end_deg=(i + 1) * width,
            count=counts[i],
            frequency_fraction=counts[i] / total,
            mean_speed_m_s=fmean(speeds[i]) if speeds[i] else None,
        )
        for i in range(direction_bins)
    ]
    calm_fraction = calm_count / total
    closure = calm_fraction + sum(item.frequency_fraction for item in bins)

    return WindRoseResult(
        direction_bins=direction_bins,
        observations=total,
        calm_threshold_m_s=calm_threshold_m_s,
        calm_count=calm_count,
        calm_fraction=calm_fraction,
        bins=bins,
        closure_fraction=closure,
    )


def fit_weibull_plot(speeds_m_s: list[float]) -> WeibullFitResult:
    if len(speeds_m_s) < 3:
        raise ValueError("WEIBULL_REQUIRES_AT_LEAST_THREE_SAMPLES")
    values = sorted(float(value) for value in speeds_m_s)
    if any(not math.isfinite(value) or value <= 0 for value in values):
        raise ValueError("WEIBULL_REQUIRES_FINITE_POSITIVE_SPEEDS")

    n = len(values)
    xs: list[float] = []
    ys: list[float] = []
    for index, speed in enumerate(values, start=1):
        f = (index - 0.5) / n
        xs.append(math.log(speed))
        ys.append(math.log(-math.log(1.0 - f)))

    x_mean = fmean(xs)
    y_mean = fmean(ys)
    sxx = math.fsum((x - x_mean) ** 2 for x in xs)
    if sxx <= 0:
        raise ValueError("WEIBULL_SPEED_VARIANCE_REQUIRED")
    sxy = math.fsum(
        (x - x_mean) * (y - y_mean)
        for x, y in zip(xs, ys)
    )
    shape = sxy / sxx
    if shape <= 0 or not math.isfinite(shape):
        raise ValueError("WEIBULL_FIT_INVALID_SHAPE")

    intercept = y_mean - shape * x_mean
    scale = math.exp(-intercept / shape)

    predicted = [intercept + shape * x for x in xs]
    ss_res = math.fsum((y - yhat) ** 2 for y, yhat in zip(ys, predicted))
    ss_tot = math.fsum((y - y_mean) ** 2 for y in ys)
    r_squared = 1.0 if ss_tot == 0 else max(0.0, min(1.0, 1.0 - ss_res / ss_tot))

    return WeibullFitResult(
        shape_k=shape,
        scale_lambda_m_s=scale,
        sample_count=n,
        r_squared=r_squared,
        limitations=[
            "Linearized Weibull-plot fit is a bounded descriptive fit, not proof that wind speed follows Weibull.",
            "Empirical distribution should be retained when goodness-of-fit is inadequate.",
            "Zero/calm speeds are not silently altered; this fit requires strictly positive samples.",
        ],
    )


def air_density(data: AirDensityRequest) -> AirDensityResult:
    temperature_k = data.temperature_c + 273.15
    # Buck (1981) saturation vapor pressure over water, Pa.
    saturation = 611.21 * math.exp(
        (18.678 - data.temperature_c / 234.5)
        * (data.temperature_c / (257.14 + data.temperature_c))
    )
    vapor = data.relative_humidity_fraction * saturation
    if vapor >= data.pressure_pa:
        raise ValueError("AIR_DENSITY_VAPOR_PRESSURE_EXCEEDS_TOTAL_PRESSURE")
    dry = data.pressure_pa - vapor

    r_dry = 287.058
    r_vapor = 461.495
    density = dry / (r_dry * temperature_k) + vapor / (r_vapor * temperature_k)

    return AirDensityResult(
        density_kg_m3=density,
        dry_air_partial_pressure_pa=dry,
        water_vapor_partial_pressure_pa=vapor,
        saturation_vapor_pressure_pa=saturation,
        assumptions=[
            "Ideal-gas mixture for dry air and water vapor.",
            "Buck 1981 saturation-vapor-pressure correlation over liquid water.",
            "Pressure is total static atmospheric pressure at the stated condition.",
        ],
    )


def _payload_bytes(value: bytes | str | dict[str, Any] | list[Any]) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf-8")
    return canonical_json(value).encode("utf-8")


def create_weather_provenance(
    *,
    provenance_id: str,
    provider: str,
    dataset: str,
    dataset_version: str,
    latitude_deg: float,
    longitude_deg: float,
    timezone_name: str,
    period_start: datetime,
    period_end: datetime,
    resolution: str,
    retrieved_at: datetime,
    transformations: list[str],
    raw_payload: bytes | str | dict[str, Any] | list[Any],
    normalized_payload: bytes | str | dict[str, Any] | list[Any],
) -> WeatherDatasetProvenance:
    return WeatherDatasetProvenance(
        provenance_id=provenance_id,
        provider=provider,
        dataset=dataset,
        dataset_version=dataset_version,
        latitude_deg=latitude_deg,
        longitude_deg=longitude_deg,
        timezone=timezone_name,
        period_start=period_start,
        period_end=period_end,
        resolution=resolution,
        retrieved_at=retrieved_at,
        transformations=list(transformations),
        raw_payload_sha256=hashlib.sha256(_payload_bytes(raw_payload)).hexdigest(),
        normalized_payload_sha256=hashlib.sha256(
            _payload_bytes(normalized_payload)
        ).hexdigest(),
    )
