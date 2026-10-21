"""Cloud MCP regression guards: no Windows agent is required for core tools."""
from pathlib import Path
from app.platform.capabilities import ORIGINAL_TOOLS, ADDED_TOOLS, FEATURES

ROOT = Path(__file__).resolve().parents[1]


def test_mcp_entrypoint_has_no_desktop_agent_imports():
    source = (ROOT / "app" / "mcp_server.py").read_text(encoding="utf-8")
    for forbidden in ("import pyautogui", "from pyautogui", "import win32com",
                      "from win32com", "import vida_windows_mcp",
                      "from vida_windows_mcp", "mcp.desktopcommander.app"):
        assert forbidden not in source


def test_desktop_integrations_are_optional():
    features = {feature.feature: feature for feature in FEATURES}
    for name in ("pvsyst_desktop_execution", "sketchup_desktop_execution",
                 "sam_desktop_execution"):
        assert features[name].status == "HOST_REQUIRED"
    assert {"pv_system_sizing", "pv_string_sizing", "bess_sizing"} <= set(ORIGINAL_TOOLS)
    assert "engineering_pipeline_run" in ADDED_TOOLS


def test_mcp_entrypoint_does_not_reference_tunnel_failure():
    source = (ROOT / "app" / "mcp_server.py").read_text(encoding="utf-8")
    assert "Tunnel-client has not been seen" not in source
