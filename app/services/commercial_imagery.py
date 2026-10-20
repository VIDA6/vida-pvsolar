"""Read-only Vantor and UP42 archive discovery; never orders imagery."""
from __future__ import annotations
import asyncio
import json
import os
from datetime import datetime, timezone
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from pydantic import BaseModel, ConfigDict, Field, model_validator

class ImagerySearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    provider: Literal["VANTOR", "UP42"] = "VANTOR"
    bbox: tuple[float, float, float, float]
    collections: list[str] = Field(default_factory=list, max_length=20)
    datetime_interval: str | None = Field(default=None, max_length=128)
    host: str = Field(default="oneatlas", pattern=r"^[A-Za-z0-9_-]{1,64}$")
    limit: int = Field(default=10, ge=1, le=50)

    @model_validator(mode="after")
    def validate_bbox(self):
        w, s, e, n = self.bbox
        if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
            raise ValueError("bbox must be west,south,east,north in WGS84; split dateline areas")
        if any(not x or len(x) > 128 for x in self.collections):
            raise ValueError("Invalid collection name")
        return self

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def _request_json(url, headers, payload, *, form=False):
    raw = (urlencode(payload).encode() if form else json.dumps(payload).encode())
    req = Request(url, data=raw, headers={
        **headers, "Content-Type": "application/x-www-form-urlencoded" if form else "application/json",
        "Accept": "application/json"}, method="POST")
    with build_opener(_NoRedirect).open(req, timeout=25) as response:
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("Provider response too large")
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError("Invalid provider response")
        return result

def provider_status():
    up = bool(os.getenv("VIDA_UP42_USERNAME") and os.getenv("VIDA_UP42_PASSWORD"))
    return {
        "VANTOR": {"state": "CONFIGURED_UNVERIFIED" if os.getenv("VIDA_VANTOR_API_KEY") else "CONFIGURATION_REQUIRED",
                   "credential_variable": "VIDA_VANTOR_API_KEY"},
        "UP42": {"state": "CONFIGURED_UNVERIFIED" if up else "CONFIGURATION_REQUIRED",
                 "credential_variables": ["VIDA_UP42_USERNAME", "VIDA_UP42_PASSWORD"]},
    }

def _search(req):
    provider = req.provider
    result = {"provider": provider, "retrieved_at": datetime.now(timezone.utc).isoformat(),
              "state": "CONFIGURATION_REQUIRED", "items": [],
              "warnings": [], "data_kind": "ARCHIVE_CATALOG_METADATA",
              "license": "Provider terms and account entitlement apply; discovery is not a download license."}
    payload = {"bbox": list(req.bbox), "limit": req.limit}
    if req.collections:
        payload["collections"] = req.collections
    if req.datetime_interval:
        payload["datetime"] = req.datetime_interval
    try:
        if provider == "VANTOR":
            key = os.getenv("VIDA_VANTOR_API_KEY", "").strip()
            if not key:
                return result
            url = "https://api.maxar.com/discovery/v1/search"
            headers = {"maxar-api-key": key}
            payload.setdefault("collections", ["ge01", "wv01", "wv02", "wv03-vnir", "wv04", "lg01", "lg02", "lg03", "lg04"])
        else:
            username = os.getenv("VIDA_UP42_USERNAME", "").strip()
            password = os.getenv("VIDA_UP42_PASSWORD", "")
            if not username or not password:
                return result
            auth = _request_json("https://auth.up42.com/realms/public/protocol/openid-connect/token", {},
                {"username": username, "password": password, "grant_type": "password", "client_id": "up42-api"}, form=True)
            token = auth.get("access_token")
            if not isinstance(token, str) or not token:
                raise ValueError("Missing provider token")
            headers = {"Authorization": "Bearer " + token}
            url = "https://api.up42.com/catalog/hosts/" + req.host + "/stac/search"
        data = _request_json(url, headers, payload)
        features = data.get("features")
        if not isinstance(features, list):
            raise ValueError("Missing STAC features")
        for feature in features[:req.limit]:
            if not isinstance(feature, dict):
                raise ValueError("Invalid STAC feature")
            props = feature.get("properties") or {}
            if not isinstance(props, dict):
                raise ValueError("Invalid STAC properties")
            # Deliberately exclude asset URLs, provider links and auth-bearing responses.
            result["items"].append({
                "id": feature.get("id"), "collection": feature.get("collection"),
                "acquisition_datetime": props.get("datetime") or props.get("acquisitionDate"),
                "resolution_m": props.get("gsd"),
                "cloud_cover_percent": props.get("eo:cloud_cover", props.get("cloudCoverage")),
                "bbox": feature.get("bbox"),
            })
        result["state"] = "LIVE" if result["items"] else "NO_RESULTS"
        result["warnings"] = ["Catalog matches can only partially intersect the AOI. Previews and full-resolution downloads are separate operations."]
    except HTTPError as exc:
        result["state"] = "ERROR"
        result["items"] = []
        result["warnings"] = ["PROVIDER_AUTHORIZATION_FAILED" if exc.code in (401, 403) else "PROVIDER_HTTP_" + str(exc.code)]
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        result["state"] = "ERROR"
        result["items"] = []
        result["warnings"] = ["PROVIDER_UNAVAILABLE_OR_INVALID_RESPONSE"]
    return result

async def search_imagery(req: ImagerySearchRequest):
    return await asyncio.to_thread(_search, req)
