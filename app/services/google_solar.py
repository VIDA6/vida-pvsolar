from __future__ import annotations
import httpx
from ..config import settings

BASE = "https://solar.googleapis.com/v1"


def status() -> dict:
    return {
        "state": "GOOGLE_SOLAR_READY_NOT_LIVE" if settings.google_solar_api_key else "GOOGLE_SOLAR_UNAVAILABLE",
        "configured": bool(settings.google_solar_api_key),
        "note": "LIVE is only declared after a successful current request. Billing-enabled Google Maps Platform credentials are required by Google.",
    }


async def _get(path: str, params: dict) -> dict:
    if not settings.google_solar_api_key:
        raise RuntimeError("GOOGLE_MAPS_SOLAR_API_KEY is not configured")
    safe_params = {**params, "key": settings.google_solar_api_key}
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        r = await client.get(f"{BASE}/{path}", params=safe_params)
    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text}
    if r.status_code != 200:
        raise RuntimeError(f"Google Solar API returned HTTP {r.status_code}: {data}")
    return data


async def building_insights(latitude: float, longitude: float, required_quality: str) -> dict:
    return await _get("buildingInsights:findClosest", {
        "location.latitude": f"{latitude:.7f}",
        "location.longitude": f"{longitude:.7f}",
        "required_quality": required_quality,
    })


async def data_layers(latitude: float, longitude: float, radius_meters: int, required_quality: str) -> dict:
    return await _get("dataLayers:get", {
        "location.latitude": f"{latitude:.7f}",
        "location.longitude": f"{longitude:.7f}",
        "radius_meters": str(radius_meters),
        "required_quality": required_quality,
    })
