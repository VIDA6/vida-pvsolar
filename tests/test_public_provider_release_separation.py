from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PRIVATE_MARKERS = (
    "PARS" + "_TIDA",
    "Pars" + "Tida",
    "Pars " + "Tida",
    "pars" + "_tida",
    "pars" + "-tida.ir",
    "Solar" + "Ops",
)

PUBLIC_RELEASE_SOURCE_FILES = (
    ROOT / "app" / "config.py",
    ROOT / ".env.example",
    ROOT / "app" / "platform" / "capabilities.py",
    ROOT / "app" / "plugin_compatibility.py",
    ROOT / "docs" / "MCP.md",
)


def test_public_release_sources_do_not_advertise_private_provider():
    for path in PUBLIC_RELEASE_SOURCE_FILES:
        source = path.read_text(encoding="utf-8")
        for forbidden in PRIVATE_MARKERS:
            assert forbidden not in source, (path, forbidden)


def test_public_registry_does_not_publish_private_provider_capability():
    from app.platform.capabilities import FEATURES

    private_feature = "pars" + "_tida_live_api"
    names = {feature.feature for feature in FEATURES}
    assert private_feature not in names


def test_public_release_manifest_excludes_private_and_historical_files():
    from scripts.verify_public_release_separation import public_files

    files = {path.relative_to(ROOT).as_posix() for path in public_files(ROOT)}
    forbidden = {
        "app/adapters/pars_tida.py",
        "app/services/pars_tida_provider.py",
        "app/pars_tida_api.py",
        "app/pars_tida_live_api.py",
        "tests/test_pars_tida_live_api.py",
        "tests/test_pars_tida_integration.py",
        "docs/integrations/PARS_TIDA_API_INTEGRATION.md",
        "CONTINUE_FROM_HERE.md",
        "CONTINUE_FROM_HERE.json",
    }
    assert not (files & forbidden)


def test_public_release_manifest_has_no_private_provider_markers():
    from scripts.verify_public_release_separation import public_files, scan_files

    findings = scan_files(ROOT, public_files(ROOT))
    assert findings == []
