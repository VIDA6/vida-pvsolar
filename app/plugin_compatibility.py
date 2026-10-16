"""Canonical plugin/backend compatibility contract.

The user-declared plugin 1.0.4 ZIP remains immutable. This module publishes
backend truth for runtime discovery and records the exact baseline identity
without claiming that the plugin package itself has been republished.
"""
from __future__ import annotations

from collections import Counter

from . import __version__
from .build_info import current_build_info
from .platform.capabilities import ADDED_TOOLS, CAPABILITY_STATUSES, ORIGINAL_TOOLS, registry


CONTRACT_VERSION = "plugin-backend-compat-v1"

PLUGIN_BASELINE = {
    "package": "vida-pvsolar-plugin-1.0.4-websites(4).zip",
    "version": "1.0.4",
    "skill_count": 159,
    "file_count": 230,
    "sha256": "a38375ea2a31ea14f1765e9709e2931bfb9084656f981546ff729494992039a4",
    "app_id": "asdk_app_6abeed03067c819186d53bd026262cac",
    "mcp_url": "https://vida-pvsolar.onrender.com/mcp",
    "homepage": "https://solarsanj.ir",
    "author_url": "https://solarsanj.ir",
}

REQUIRED_BACKEND_TOOLS = tuple(ORIGINAL_TOOLS + ADDED_TOOLS)


def compatibility_payload() -> dict[str, object]:
    features = registry()
    counts = Counter(item["status"] for item in features)
    tool_names = list(REQUIRED_BACKEND_TOOLS)
    tool_unique = len(tool_names) == len(set(tool_names))

    build = current_build_info().as_dict()
    source_commit = str(build.get("source_commit") or "UNVERIFIED")
    provenance_verified = source_commit != "UNVERIFIED"

    return {
        "contract_version": CONTRACT_VERSION,
        "plugin_baseline": dict(PLUGIN_BASELINE),
        "backend": {
            "version": __version__,
            "build": build,
            "mcp_tool_count": len(tool_names),
            "mcp_tool_names": tool_names,
            "capability_status_vocabulary": list(CAPABILITY_STATUSES),
            "feature_counts": {
                status: counts.get(status, 0)
                for status in CAPABILITY_STATUSES
            },
        },
        "compatibility": {
            "baseline_identity_declared": True,
            "plugin_package_bytes_verified_in_runtime": False,
            "tool_registry_unique": tool_unique,
            "required_mcp_tools_present": tool_unique and bool(tool_names),
            "backend_source_provenance_available": provenance_verified,
            "state": (
                "SOURCE_COMPATIBLE"
                if tool_unique and bool(tool_names)
                else "INCOMPATIBLE_TOOL_SURFACE"
            ),
            "production_deployment_verified": False,
            "production_note": (
                "This response reports backend source compatibility only. It does "
                "not verify the bytes of an installed plugin package. Production "
                "compatibility requires both an independently verified plugin ZIP "
                "matching PLUGIN_BASELINE and a live backend commit matching the "
                "intended release through the provenance gate."
            ),
        },
        "runtime_truth_rules": [
            "A skill or plugin file does not make a backend capability IMPLEMENTED.",
            "Provider access is LIVE only after a current successful authorized request.",
            "FOUNDATION_ONLY, HOST_REQUIRED, EXTERNAL_CREDENTIAL_REQUIRED and NOT_IMPLEMENTED features must not be advertised as locally operational.",
            "Provider readiness is transient and remains separate from static capability maturity.",
            "Native PVsyst, SketchUp and SAM execution remains host-capability gated.",
            "Plugin publication/version changes are separate from backend deployment.",
        ],
    }
