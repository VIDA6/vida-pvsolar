from pathlib import Path


def test_mcp_server_is_wired_into_fastapi():
    main = Path("app/main.py").read_text(encoding="utf-8")
    assert "from .mcp_server import mcp, mcp_http_app" in main
    assert 'app.mount("/", mcp_http_app)' in main
    assert "mcp.session_manager.run()" in main


def test_mcp_dependencies_and_host_allowlist_present():
    req = Path("requirements.txt").read_text(encoding="utf-8")
    cfg = Path("app/config.py").read_text(encoding="utf-8")
    server = Path("app/mcp_server.py").read_text(encoding="utf-8")
    assert "mcp==2.2.0" in req
    assert "vida-pvsolar.vida.blitz.cloud" in cfg
    assert "TransportSecuritySettings" in server
    assert "streamable_http_app" in server


def test_required_mcp_tools_are_declared():
    server = Path("app/mcp_server.py").read_text(encoding="utf-8")
    for name in [
        "get_backend_status",
        "get_capabilities",
        "parse_pvsyst",
        "fit_roof_plane",
        "pack_pv_modules",
        "export_kml",
        "forecast_pv_ridge",
        "normalize_telemetry",
        "earth_engine_status",
        "google_solar_status",
    ]:
        assert f"def {name}" in server
