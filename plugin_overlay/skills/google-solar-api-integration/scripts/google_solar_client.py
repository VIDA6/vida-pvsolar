#!/usr/bin/env python3
"""Google Solar API client scaffold.
Requires server-side GOOGLE_MAPS_SOLAR_API_KEY.
Never log or serialize the secret.
"""
from __future__ import annotations
import os

BASE = "https://solar.googleapis.com/v1"

def _key():
    k=os.environ.get("GOOGLE_MAPS_SOLAR_API_KEY")
    if not k:
        raise RuntimeError("GOOGLE_SOLAR_READY_NOT_LIVE: server-side credential missing")
    return k

def building_insights_url(lat, lon, required_quality="HIGH"):
    # Intended for a trusted server-side HTTP client.
    return (f"{BASE}/buildingInsights:findClosest"
            f"?location.latitude={float(lat):.7f}"
            f"&location.longitude={float(lon):.7f}"
            f"&requiredQuality={required_quality}"
            f"&key={_key()}")

def data_layers_url(lat, lon, radius_m=100, required_quality="HIGH",
                    pixel_size_m=0.1):
    return (f"{BASE}/dataLayers:get"
            f"?location.latitude={float(lat):.7f}"
            f"&location.longitude={float(lon):.7f}"
            f"&radiusMeters={float(radius_m)}"
            f"&requiredQuality={required_quality}"
            f"&pixelSizeMeters={float(pixel_size_m)}"
            f"&key={_key()}")

def redact_url(url):
    if "&key=" in url:
        return url.split("&key=",1)[0] + "&key=REDACTED"
    if "?key=" in url:
        return url.split("?key=",1)[0] + "?key=REDACTED"
    return url
