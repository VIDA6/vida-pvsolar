from dataclasses import replace

import pytest
from pydantic import ValidationError

from app.platform.capabilities import (
    CAPABILITY_STATUSES,
    FEATURES,
    Feature,
    operational,
    registry,
)
from app.plugin_compatibility import compatibility_payload
from app.services import google_solar


def _feature(status: str) -> Feature:
    return Feature(
        feature=f"fixture_{status.lower()}",
        status=status,
        module="app/main.py",
        method="fixture",
        tests=["tests/test_capability_registry_v2.py"],
        limitations="fixture",
        external_dependency=None,
    )


def test_exact_five_state_vocabulary_and_model_acceptance():
    assert CAPABILITY_STATUSES == (
        "IMPLEMENTED",
        "FOUNDATION_ONLY",
        "HOST_REQUIRED",
        "EXTERNAL_CREDENTIAL_REQUIRED",
        "NOT_IMPLEMENTED",
    )
    assert [_feature(status).status for status in CAPABILITY_STATUSES] == list(
        CAPABILITY_STATUSES
    )
    with pytest.raises(ValidationError):
        _feature("LIVE")


def test_host_and_external_credential_capabilities_are_not_locally_operational():
    by_name = {feature.feature: feature for feature in FEATURES}

    assert by_name["pvsyst_desktop_execution"].status == "HOST_REQUIRED"
    assert by_name["sketchup_desktop_execution"].status == "HOST_REQUIRED"
    assert by_name["sam_desktop_execution"].status == "HOST_REQUIRED"
    assert by_name["google_solar"].status == "EXTERNAL_CREDENTIAL_REQUIRED"
    assert by_name["earth_engine"].status == "EXTERNAL_CREDENTIAL_REQUIRED"
    assert by_name["earth_engine_solar_resource"].status == "FOUNDATION_ONLY"

    local = set(operational())
    for name in (
        "pvsyst_desktop_execution",
        "sketchup_desktop_execution",
        "sam_desktop_execution",
        "google_solar",
        "earth_engine",
        "earth_engine_solar_resource",
    ):
        assert name not in local

    # Ordinary backend-executable capabilities remain operational.
    assert "pvgis" in local
    assert "capacity_expansion_single_period" in local


def test_provider_configuration_changes_readiness_not_static_maturity(monkeypatch):
    static = {row["feature"]: row["status"] for row in registry()}
    assert static["google_solar"] == "EXTERNAL_CREDENTIAL_REQUIRED"

    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key=""),
    )
    unconfigured = google_solar.status()
    assert unconfigured["configured"] is False
    assert unconfigured["state"] == "GOOGLE_SOLAR_UNAVAILABLE"

    monkeypatch.setattr(
        google_solar,
        "settings",
        replace(google_solar.settings, google_solar_api_key="configured-test-key"),
    )
    configured = google_solar.status()
    assert configured["configured"] is True
    assert configured["state"] == "GOOGLE_SOLAR_READY_NOT_LIVE"

    # Static maturity does not change when transient provider configuration changes.
    assert {row["feature"]: row["status"] for row in registry()}[
        "google_solar"
    ] == "EXTERNAL_CREDENTIAL_REQUIRED"


def test_mcp_capability_payload_separates_static_status_and_runtime_readiness():
    from app.mcp_server import get_capabilities

    payload = get_capabilities()
    assert payload["capability_status_vocabulary"] == list(CAPABILITY_STATUSES)
    assert payload["feature_registry"] == registry()
    assert payload["platform_operational_features"] == operational()

    readiness = payload["runtime_readiness"]
    assert {
        "earth_engine",
        "google_solar",
        "pvsyst_desktop",
        "sketchup_desktop",
        "sam_desktop",
    } <= set(readiness)
    assert readiness["pvsyst_desktop"]["capability_status"] == "HOST_REQUIRED"
    assert readiness["sketchup_desktop"]["capability_status"] == "HOST_REQUIRED"
    assert readiness["sam_desktop"]["capability_status"] == "HOST_REQUIRED"


def test_rest_capabilities_matches_canonical_static_registry():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).get("/capabilities")
    assert response.status_code == 200
    payload = response.json()
    assert payload["capability_status_vocabulary"] == list(CAPABILITY_STATUSES)
    assert payload["feature_registry"] == registry()
    assert payload["platform_operational_features"] == operational()


def test_plugin_compatibility_reports_all_five_static_states():
    payload = compatibility_payload()
    backend = payload["backend"]
    assert backend["capability_status_vocabulary"] == list(CAPABILITY_STATUSES)
    assert set(backend["feature_counts"]) == set(CAPABILITY_STATUSES)
    assert sum(backend["feature_counts"].values()) == len(FEATURES)
