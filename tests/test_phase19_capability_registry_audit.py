from __future__ import annotations

from dataclasses import replace

from app import config
from app.mcp_server import get_capabilities
from app.platform.capabilities import ADDED_TOOLS, FEATURES, operational, registry
from app.services import earth_engine, google_solar


def _features():
    return {item.feature: item for item in FEATURES}


def test_phase19_sensitive_capability_status_lock():
    by_name = _features()

    expected = {
        "pvsyst_pan_ond_catalog_validation": "IMPLEMENTED",
        "pvsyst_desktop_execution": "HOST_REQUIRED",
        "sketchup_desktop_execution": "HOST_REQUIRED",
        "sam_desktop_execution": "HOST_REQUIRED",
        "google_solar": "EXTERNAL_CREDENTIAL_REQUIRED",
        "earth_engine": "EXTERNAL_CREDENTIAL_REQUIRED",
        "earth_engine_solar_resource": "FOUNDATION_ONLY",
        "earth_engine_geospatial_provider_boundary": "FOUNDATION_ONLY",
        "geospatial_provider_abstraction": "IMPLEMENTED",
        "geocode_provider_contract": "FOUNDATION_ONLY",
        "ocr_runtime": "FOUNDATION_ONLY",
        "datasheet_parameter_extraction_v2": "IMPLEMENTED",
        "datasheet_intelligence_foundation": "FOUNDATION_ONLY",
        "automatic_datasheet_ingestion": "NOT_IMPLEMENTED",
        "diagram_api": "IMPLEMENTED",
        "rooftop_intelligence_v2": "IMPLEMENTED",
        "building_stock_profile_adapters": "FOUNDATION_ONLY",
        "direct_3d_shading": "IMPLEMENTED",
        "layout_3d_shading": "FOUNDATION_ONLY",
    }
    assert {name: by_name[name].status for name in expected} == expected


def test_nonlocal_maturity_states_never_enter_operational_feature_list():
    local = set(operational())
    by_name = _features()

    for name in (
        "pvsyst_desktop_execution",
        "sketchup_desktop_execution",
        "sam_desktop_execution",
        "google_solar",
        "earth_engine",
        "earth_engine_solar_resource",
        "earth_engine_geospatial_provider_boundary",
        "geocode_provider_contract",
        "ocr_runtime",
        "datasheet_intelligence_foundation",
        "automatic_datasheet_ingestion",
        "building_stock_profile_adapters",
        "layout_3d_shading",
    ):
        assert by_name[name].status != "IMPLEMENTED"
        assert name not in local

    for name in (
        "pvsyst_pan_ond_catalog_validation",
        "geospatial_provider_abstraction",
        "datasheet_parameter_extraction_v2",
        "diagram_api",
        "rooftop_intelligence_v2",
        "direct_3d_shading",
    ):
        assert by_name[name].status == "IMPLEMENTED"
        assert name in local


def test_provider_configuration_does_not_promote_static_registry(monkeypatch):
    static_before = {row["feature"]: row["status"] for row in registry()}

    google_cfg = replace(
        google_solar.settings,
        google_solar_api_key="phase19-configured-key",
    )
    monkeypatch.setattr(google_solar, "settings", google_cfg)
    assert google_solar.status()["configured"] is True
    assert google_solar.status()["state"] == "GOOGLE_SOLAR_READY_NOT_LIVE"

    ee_cfg = replace(
        earth_engine.settings,
        earth_engine_project="phase19-project",
        google_service_account_json="phase19-service-account-json",
    )
    monkeypatch.setattr(earth_engine, "settings", ee_cfg)
    ee_status = earth_engine.status()
    assert ee_status["project_configured"] is True
    assert ee_status["service_account_json_configured"] is True
    assert ee_status["state"] in {
        "EARTH_ENGINE_READY_NOT_LIVE",
        "EARTH_ENGINE_UNAVAILABLE",
    }

    static_after = {row["feature"]: row["status"] for row in registry()}
    assert static_after == static_before
    assert static_after["google_solar"] == "EXTERNAL_CREDENTIAL_REQUIRED"
    assert static_after["earth_engine"] == "EXTERNAL_CREDENTIAL_REQUIRED"
    assert static_after["earth_engine_solar_resource"] == "FOUNDATION_ONLY"


def test_mcp_readiness_never_claims_backend_native_desktop_execution():
    payload = get_capabilities()
    readiness = payload["runtime_readiness"]

    for key in ("pvsyst_desktop", "sketchup_desktop", "sam_desktop"):
        desktop = readiness[key]
        assert desktop["capability_status"] == "HOST_REQUIRED"
        assert desktop["state"] == "HOST_CAPABILITY_REQUIRED"
        assert desktop["backend_native_execution"] is False
        assert "host-assisted" in desktop["integration_mode"]


def test_geocode_foundation_is_not_accidentally_promoted_to_mcp_tool():
    assert "geocode" not in ADDED_TOOLS
    assert "reverse_geocode" not in ADDED_TOOLS


def test_automatic_datasheet_ingestion_remains_distinct_from_supported_extraction():
    by_name = _features()
    extraction = by_name["datasheet_parameter_extraction_v2"]
    automatic = by_name["automatic_datasheet_ingestion"]

    assert extraction.status == "IMPLEMENTED"
    assert automatic.status == "NOT_IMPLEMENTED"
    assert "supported labels/units" in extraction.limitations
    assert "official-source resolver" in automatic.limitations


def test_imagery_abstraction_does_not_promote_provider_specific_query_capability():
    by_name = _features()
    assert by_name["geospatial_provider_abstraction"].status == "IMPLEMENTED"
    assert by_name["google_solar"].status == "EXTERNAL_CREDENTIAL_REQUIRED"
    assert by_name["earth_engine_geospatial_provider_boundary"].status == "FOUNDATION_ONLY"
    assert by_name["earth_engine_solar_resource"].status == "FOUNDATION_ONLY"


def test_3d_and_building_boundaries_remain_precise():
    by_name = _features()
    direct = by_name["direct_3d_shading"]
    layout = by_name["layout_3d_shading"]
    building = by_name["building_stock_profile_adapters"]

    assert direct.status == "IMPLEMENTED"
    assert "Direct-beam" in direct.limitations
    assert layout.status == "FOUNDATION_ONLY"
    assert "no automatic roof/terrain reconstruction" in layout.limitations
    assert building.status == "FOUNDATION_ONLY"
    assert "No runtime ResStock/ComStock/EnergyPlus/OpenStudio adapter" in building.limitations


def test_registry_has_no_live_static_status_vocabulary():
    statuses = {feature.status for feature in FEATURES}
    assert "LIVE" not in statuses
    assert statuses <= {
        "IMPLEMENTED",
        "FOUNDATION_ONLY",
        "HOST_REQUIRED",
        "EXTERNAL_CREDENTIAL_REQUIRED",
        "NOT_IMPLEMENTED",
    }
