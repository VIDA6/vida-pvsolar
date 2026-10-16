from __future__ import annotations
from ..config import settings
from threading import Lock

_initialization_lock = Lock()


def status() -> dict:
    try:
        import ee  # noqa
        available = True
    except Exception:
        available = False
    configured = bool(settings.earth_engine_project)
    return {
        "library_available": available,
        "project_configured": configured,
        "service_account_json_configured": bool(settings.google_service_account_json),
        "state": "EARTH_ENGINE_READY_NOT_LIVE" if (available and configured) else "EARTH_ENGINE_UNAVAILABLE",
        "note": "LIVE is only declared after successful initialization. Authorization and Earth Engine eligibility remain Google-side requirements.",
    }


def initialize(project: str | None = None) -> dict:
    # ee.Initialize mutates SDK-global state. Serialize probes; retain no fake LIVE cache.
    with _initialization_lock:
        try:
            return _initialize(project)
        except Exception:
            raise RuntimeError('Earth Engine initialization/authorization failed; verify server-side configuration') from None


def _initialize(project: str | None = None) -> dict:
    import ee
    project = (project or settings.earth_engine_project).strip()
    if not project:
        raise RuntimeError("EARTH_ENGINE_PROJECT is not configured")
    if settings.google_service_account_json:
        creds = ee.ServiceAccountCredentials(key_data=settings.google_service_account_json)
        ee.Initialize(credentials=creds, project=project)
        auth_mode = "service_account_json_env"
    else:
        ee.Initialize(project=project)
        auth_mode = "application_default_credentials"
    # lightweight server call to prove authorization actually works
    _ = ee.Number(1).getInfo()
    return {"state": "EARTH_ENGINE_LIVE", "project": project, "auth_mode": auth_mode}
