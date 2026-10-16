from __future__ import annotations

from dataclasses import replace

from app import mcp_server
from app.platform.gis import GeometryValidationRequest
from app.platform.capabilities import ADDED_TOOLS, ORIGINAL_TOOLS


def test_stage_g_mcp_registry_exposes_backend_truth_tools():
    caps = mcp_server.get_capabilities()
    expected = {
        "catalog_health",
        "catalog_search_modules",
        "catalog_search_inverters",
        "catalog_search_batteries",
        "catalog_search_loads",
        "catalog_load_taxonomy",
        "catalog_pin_selection",
        "gis_validate_geometry",
        "gis_geometry_metrics",
        "gis_usable_area",
        "site_intelligence_build",
        "site_suitability_evaluate",
        "integration_inbox",
        "integration_request_detail",
        "integration_project_draft",
        "market_store_status",
        "market_latest",
        "market_history",
        "market_report_latest",
        "tsetmc_fetch_daily_snapshots",
        "pvsyst_prepare_catalog_record",
    }
    assert caps["mcp_tool_count"] == len(ORIGINAL_TOOLS + ADDED_TOOLS)
    assert expected <= set(caps["mcp_tool_names"])


def test_stage_g_pvsyst_pan_bridge_is_read_only_and_provenance_bearing():
    pan = "\n".join([
        "Manufacturer=Vida MCP Test",
        "Model=PAN-620",
        "PNom=620",
        "Voc=50",
        "Vmp=42",
        "Isc=15",
        "Imp=14",
        "Width=1.13",
        "Height=2.28",
        "VMaxIEC=1500",
    ])
    result = mcp_server.pvsyst_prepare_catalog_record("test.PAN", pan)
    assert result["record"]["manufacturer"] == "Vida MCP Test"
    assert result["record"]["model"] == "PAN-620"
    assert result["record"]["verification_status"] == "UNVERIFIED"
    assert result["record"]["sources"][0]["source_type"] == "PVSYST_PAN"
    assert len(result["file_sha256"]) == 64


def test_stage_g_gis_metrics_are_metric_and_crs_safe():
    request = GeometryValidationRequest(
        geometry={
            "type": "Polygon",
            "coordinates": [[
                [51.4000, 35.7000],
                [51.4010, 35.7000],
                [51.4010, 35.7010],
                [51.4000, 35.7010],
                [51.4000, 35.7000],
            ]],
        },
        crs="EPSG:4326",
    )
    result = mcp_server.gis_geometry_metrics(request)
    assert result["area_m2"] > 0
    assert result["perimeter_m"] > 0
    assert result["working_crs"] != "EPSG:4326"


def test_stage_g_integration_and_market_read_paths_are_safe_on_empty_stores(
    tmp_path, monkeypatch
):
    integration_db = tmp_path / "integrations.sqlite3"
    market_db = tmp_path / "market.sqlite3"
    monkeypatch.setattr(
        mcp_server,
        "settings",
        replace(
            mcp_server.settings,
            integration_db_path=str(integration_db),
            market_db_path=str(market_db),
        ),
    )

    inbox = mcp_server.integration_inbox()
    assert inbox["total"] == 0
    assert inbox["items"] == []

    status = mcp_server.market_store_status()
    assert status["state"] in {"MISSING", "EMPTY", "READY"}
    latest = mcp_server.market_latest()
    assert latest["items"] == []
    assert latest["state"] == "PROVIDER_UNAVAILABLE"
