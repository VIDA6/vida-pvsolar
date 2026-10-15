"""Solar-resource provider layer for Phase 9."""
from __future__ import annotations

from datetime import datetime, timezone
from statistics import fmean
import httpx

from ..config import settings
from ..platform.compatibility import DesignConditions
from ..platform.providers import SolarResourceProvider
from ..platform.solar_resource import (
    SolarProviderStatus,
    SolarProvidersStatus,
    SolarResourcePoint,
    SolarResourceQuery,
    SolarResourceResult,
)
from . import earth_engine

PVGIS_TMY_ENDPOINT = "https://re.jrc.ec.europa.eu/api/v5_3/tmy"


def _parse_pvgis_time(value: str) -> datetime:
    for fmt in ("%Y%m%d:%H%M", "%Y%m%d:%H%M%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError("PVGIS_TMY_TIMESTAMP_INVALID")


def _summary(
    provider: str,
    state: str,
    source: str,
    quality: str,
    confidence: float,
    points: list[SolarResourcePoint],
    metadata: dict | None = None,
    warnings: list[str] | None = None,
) -> SolarResourceResult:
    if not points:
        raise ValueError("SOLAR_RESOURCE_EMPTY")
    ghi = [p.ghi_w_m2 for p in points if p.ghi_w_m2 is not None]
    dni = [p.dni_w_m2 for p in points if p.dni_w_m2 is not None]
    dhi = [p.dhi_w_m2 for p in points if p.dhi_w_m2 is not None]
    temps = [p.temperature_c for p in points if p.temperature_c is not None]
    winds = [p.wind_speed_m_s for p in points if p.wind_speed_m_s is not None]
    return SolarResourceResult(
        provider=provider,
        state=state,
        source=source,
        quality=quality,
        confidence=confidence,
        timezone=points[0].timezone,
        points=points,
        annual_ghi_kwh_m2=sum(ghi) / 1000.0 if ghi else None,
        annual_dni_kwh_m2=sum(dni) / 1000.0 if dni else None,
        annual_dhi_kwh_m2=sum(dhi) / 1000.0 if dhi else None,
        minimum_temperature_c=min(temps) if temps else None,
        maximum_temperature_c=max(temps) if temps else None,
        mean_wind_speed_m_s=fmean(winds) if winds else None,
        metadata=metadata or {},
        warnings=warnings or [],
    )
async def _fetch_pvgis_tmy(request: SolarResourceQuery) -> dict:
    params = {
        "lat": request.latitude_deg,
        "lon": request.longitude_deg,
        "outputformat": "json",
    }
    if request.radiation_database:
        params["raddatabase"] = request.radiation_database
    try:
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            follow_redirects=False,
        ) as client:
            response = await client.get(PVGIS_TMY_ENDPOINT, params=params)
    except httpx.TimeoutException:
        raise RuntimeError("PVGIS request timed out") from None
    except httpx.RequestError:
        raise RuntimeError("PVGIS network request failed") from None
    if response.status_code != 200:
        raise RuntimeError(f"PVGIS returned HTTP {response.status_code}")
    try:
        return response.json()
    except Exception:
        raise RuntimeError("PVGIS returned invalid JSON") from None


def _parse_pvgis_payload(payload: dict) -> SolarResourceResult:
    rows = payload.get("outputs", {}).get("tmy_hourly")
    if not isinstance(rows, list) or len(rows) < 8000:
        raise RuntimeError("PVGIS TMY payload is missing hourly data")
    points: list[SolarResourcePoint] = []
    for row in rows:
        if not isinstance(row, dict):
            raise RuntimeError("PVGIS TMY row is invalid")
        timestamp = row.get("time(UTC)") or row.get("time")
        if not isinstance(timestamp, str):
            raise RuntimeError("PVGIS TMY timestamp is missing")
        points.append(SolarResourcePoint(
            timestamp=_parse_pvgis_time(timestamp),
            ghi_w_m2=row.get("G(h)"),
            dni_w_m2=row.get("Gb(n)"),
            dhi_w_m2=row.get("Gd(h)"),
            temperature_c=row.get("T2m"),
            wind_speed_m_s=row.get("WS10m"),
            timezone="UTC",
            source="PVGIS TMY",
            quality="PROVIDER",
            confidence=0.85,
        ))
    return _summary(
        "PVGIS",
        "LIVE",
        "European Commission JRC PVGIS 5.3 TMY",
        "PROVIDER",
        0.85,
        points,
        metadata={
            "endpoint": PVGIS_TMY_ENDPOINT,
            "inputs": payload.get("inputs", {}),
            "meta": payload.get("meta", {}),
        },
    )
async def query_resource(request: SolarResourceQuery) -> SolarResourceResult:
    if request.provider == "PVGIS":
        payload = await _fetch_pvgis_tmy(request)
        return _parse_pvgis_payload(payload)
    if request.provider == "USER_WEATHER":
        return _summary(
            "USER_WEATHER", "USER_SUPPLIED", "user supplied weather",
            "USER_SUPPLIED",
            min((p.confidence for p in request.points), default=0.0),
            request.points,
        )
    if request.provider == "MEASURED_WEATHER":
        return _summary(
            "MEASURED_WEATHER", "MEASURED", "measured weather",
            "MEASURED",
            min((p.confidence for p in request.points), default=0.0),
            request.points,
        )
    if request.provider == "EARTH_ENGINE":
        raise RuntimeError(
            "EARTH_ENGINE_SOLAR_RESOURCE_NOT_IMPLEMENTED"
        )
    raise ValueError("UNKNOWN_SOLAR_RESOURCE_PROVIDER")


def provider_status() -> SolarProvidersStatus:
    ee = earth_engine.status()
    return SolarProvidersStatus(providers=[
        SolarProviderStatus(
            provider="PVGIS",
            implementation_status="IMPLEMENTED",
            state="READY_EXTERNAL",
            live=False,
            note=(
                "PVGIS 5.3 TMY adapter is implemented; LIVE is declared only "
                "after a successful current request."
            ),
        ),
        SolarProviderStatus(
            provider="USER_WEATHER",
            implementation_status="IMPLEMENTED",
            state="READY",
            live=True,
            note="Validated user-supplied timezone-aware weather points.",
        ),
        SolarProviderStatus(
            provider="MEASURED_WEATHER",
            implementation_status="IMPLEMENTED",
            state="READY",
            live=True,
            note="Validated measured timezone-aware weather points.",
        ),
        SolarProviderStatus(
            provider="EARTH_ENGINE",
            implementation_status="FOUNDATION_ONLY",
            state=ee["state"],
            live=False,
            note=(
                "Earth Engine initialization foundation exists, but no solar "
                "resource query adapter is implemented in Phase 9."
            ),
        ),
    ])
def design_conditions_from_resource(
    resource: SolarResourceResult,
    *,
    altitude_m: float | None = None,
) -> DesignConditions:
    confidence = (
        "HIGH" if resource.confidence >= 0.9
        else "MEDIUM" if resource.confidence >= 0.65
        else "LOW" if resource.confidence > 0
        else "UNKNOWN"
    )
    source_type = (
        "MEASURED"
        if resource.provider == "MEASURED_WEATHER"
        else "USER_INPUT"
        if resource.provider == "USER_WEATHER"
        else "PROVIDER"
    )
    return DesignConditions(
        minimum_ambient_temperature_c=resource.minimum_temperature_c,
        maximum_ambient_temperature_c=resource.maximum_temperature_c,
        altitude_m=altitude_m,
        source_type=source_type,
        source_reference=resource.source,
        confidence=confidence,
    )
