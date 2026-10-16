from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from app.plugin_compatibility import (
    PLUGIN_BASELINE,
    REQUIRED_BACKEND_TOOLS,
    compatibility_payload,
)
from scripts.verify_plugin_backend_sync import (
    inspect_plugin_zip,
    validate_backend_context,
    validate_plugin_zip,
)


def _build_fixture_zip(path: Path) -> dict[str, object]:
    prefix = "vida-pvsolar-plugin-1.0.4-websites/"
    plugin = {
        "name": PLUGIN_BASELINE["package"].split("-plugin-")[0]  # overwritten below
    }
    plugin = {
        "name": "dev-6abeed03067c819186d53bd026262cac",
        "version": PLUGIN_BASELINE["version"],
        "author": {"name": "Vida", "url": PLUGIN_BASELINE["author_url"]},
        "homepage": PLUGIN_BASELINE["homepage"],
    }
    app = {
        "apps": {
            "dev-6abeed03067c819186d53bd026262cac": {
                "id": PLUGIN_BASELINE["app_id"]
            }
        }
    }
    mcp = {
        "mcpServers": {
            "vida-pvsolar": {
                "type": "streamable-http",
                "url": PLUGIN_BASELINE["mcp_url"],
            }
        }
    }

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(prefix + "plugin.json", json.dumps(plugin))
        archive.writestr(prefix + ".app.json", json.dumps(app))
        archive.writestr(prefix + ".mcp.json", json.dumps(mcp))
        for index in range(159):
            archive.writestr(
                prefix + f"skills/s{index:03d}/SKILL.md",
                f"---\nname: s{index:03d}\n---\n",
            )
        current = 3 + 159
        for index in range(230 - current):
            archive.writestr(
                prefix + f"references/filler-{index:03d}.txt",
                f"fixture {index}\n",
            )

    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    baseline = dict(PLUGIN_BASELINE)
    baseline["sha256"] = sha
    return baseline


def test_plugin_zip_contract_is_self_contained_and_exact(tmp_path):
    package = tmp_path / "plugin.zip"
    baseline = _build_fixture_zip(package)

    inspected = inspect_plugin_zip(package)
    assert inspected["file_count"] == 230
    assert inspected["skill_count"] == 159
    assert inspected["author_url"] == PLUGIN_BASELINE["author_url"]
    assert inspected["homepage"] == PLUGIN_BASELINE["homepage"]
    assert inspected["mcp_urls"] == [PLUGIN_BASELINE["mcp_url"]]

    result = validate_plugin_zip(package, baseline=baseline)
    assert result["status"] == "PASS"
    assert all(result["checks"].values())


def test_plugin_zip_mismatch_is_fail_closed(tmp_path):
    package = tmp_path / "plugin.zip"
    baseline = _build_fixture_zip(package)
    baseline["author_url"] = "https://wrong.example"
    with pytest.raises(ValueError, match="PLUGIN_BASELINE_MISMATCH:author_url"):
        validate_plugin_zip(package, baseline=baseline)


def test_runtime_plugin_context_does_not_claim_package_bytes_verified(monkeypatch):
    monkeypatch.setenv("VIDA_GIT_SHA", "abc123")
    payload = compatibility_payload()
    assert payload["compatibility"]["baseline_identity_declared"] is True
    assert payload["compatibility"]["plugin_package_bytes_verified_in_runtime"] is False
    assert payload["compatibility"]["state"] == "SOURCE_COMPATIBLE"
    assert payload["backend"]["mcp_tool_count"] == len(REQUIRED_BACKEND_TOOLS)
    assert payload["backend"]["mcp_tool_names"] == list(REQUIRED_BACKEND_TOOLS)


def test_backend_context_requires_exact_runtime_tool_surface(monkeypatch):
    monkeypatch.setenv("VIDA_GIT_SHA", "commit-1")
    payload = compatibility_payload()
    result = validate_backend_context(payload, expected_commit="commit-1")
    assert result["status"] == "PASS"
    assert result["mcp_tool_count"] == len(REQUIRED_BACKEND_TOOLS)

    changed = json.loads(json.dumps(payload))
    changed["backend"]["mcp_tool_names"] = changed["backend"]["mcp_tool_names"][:-1]
    with pytest.raises(ValueError, match="PLUGIN_BACKEND_TOOL_SURFACE_MISMATCH"):
        validate_backend_context(changed)
