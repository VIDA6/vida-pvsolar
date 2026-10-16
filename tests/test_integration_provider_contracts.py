from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app.platform.integration_providers import (
    CoordinateQuality,
    ExternalIdentity,
    ProviderConnectionResult,
    ProviderId,
    ProviderProvenance,
)


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_CONTRACT_FILES = (
    ROOT / "app" / "platform" / "integration_providers.py",
    ROOT / "app" / "services" / "provider_import_storage.py",
)
PUBLIC_CORE_IMPORT_FILES = (
    ROOT / "app" / "main.py",
    ROOT / "app" / "mcp_server.py",
    ROOT / "app" / "integration_api.py",
)
FORBIDDEN_PUBLIC_PROVIDER_IDENTIFIERS = (
    "PARS_TIDA",
    "ParsTida",
    "Pars Tida",
    "pars_tida",
    "pars-tida.ir",
    "SolarOps",
)


@pytest.mark.parametrize(
    "provider_id",
    (
        "weather.pvgis",
        "equipment.internal",
        "monitoring.generic",
        "crm.external",
        "private.pars_tida",
        "PARS_TIDA",
    ),
)
def test_provider_id_accepts_extensible_safe_stable_values(provider_id: str):
    adapter = TypeAdapter(ProviderId)
    assert adapter.validate_python(provider_id) == provider_id


@pytest.mark.parametrize(
    "provider_id",
    (
        "",
        " ",
        "weather/pvgis",
        "weather pvgis",
        ".leading-dot",
        "trailing-dot.",
        "x" * 129,
    ),
)
def test_provider_id_rejects_blank_unsafe_or_unbounded_values(provider_id: str):
    adapter = TypeAdapter(ProviderId)
    with pytest.raises(ValidationError):
        adapter.validate_python(provider_id)


def test_provider_identity_accepts_provider_id_input_without_breaking_legacy_wire_key():
    identity = ExternalIdentity(
        provider_id="crm.external",
        resource_type="projects",
        external_id="project-17",
    )
    assert identity.provider == "crm.external"
    assert identity.provider_id == "crm.external"
    assert identity.model_dump(mode="json") == {
        "provider": "crm.external",
        "resource_type": "projects",
        "external_id": "project-17",
    }


def test_provider_provenance_is_provider_neutral_and_timezone_safe():
    provenance = ProviderProvenance(
        provider_id="monitoring.generic",
        external_id="measurement-9",
        source_endpoint="/measurements/9",
        retrieved_at=datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc),
        source_version="v1",
    )
    assert provenance.provider_id == "monitoring.generic"
    assert provenance.provider == "monitoring.generic"

    with pytest.raises(ValidationError):
        ProviderProvenance(
            provider_id="monitoring.generic",
            external_id="measurement-9",
            source_endpoint="/measurements/9",
            retrieved_at=datetime(2026, 10, 6, 12, 0),
        )


def test_coordinate_quality_is_generic_and_fail_closed():
    adapter = TypeAdapter(CoordinateQuality)
    assert adapter.validate_python("VALID") == "VALID"
    assert adapter.validate_python("NOT_PROVIDED") == "NOT_PROVIDED"
    assert (
        adapter.validate_python("INVALID_PROVIDER_COORDINATES")
        == "INVALID_PROVIDER_COORDINATES"
    )
    with pytest.raises(ValidationError):
        adapter.validate_python("FABRICATED")


def test_connection_state_uses_provider_neutral_unreachable_state():
    result = ProviderConnectionResult(
        state="PROVIDER_UNREACHABLE",
        endpoint="/health",
    )
    assert result.state == "PROVIDER_UNREACHABLE"

    with pytest.raises(ValidationError):
        ProviderConnectionResult(
            state="API_UNREACHABLE",
            endpoint="/health",
        )


def test_public_provider_contract_source_contains_no_private_provider_identity():
    source = (ROOT / "app" / "platform" / "integration_providers.py").read_text(
        encoding="utf-8"
    )
    for forbidden in FORBIDDEN_PUBLIC_PROVIDER_IDENTIFIERS:
        assert forbidden not in source


def test_public_contract_boundary_does_not_import_private_provider_modules():
    forbidden_tokens = ("pars_tida", "pars-tida", "pars tida")

    for path in PUBLIC_CONTRACT_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                imports.append(module)
                imports.extend(f"{module}.{alias.name}" for alias in node.names)

        lowered = "\n".join(imports).lower()
        for token in forbidden_tokens:
            assert token not in lowered, (path, token, imports)


def test_public_core_does_not_import_private_provider_implementation():
    forbidden_tokens = (
        "pars_tida_live_api",
        "services.pars_tida_provider",
        "adapters.pars_tida",
        "pars_tida_api",
    )

    for path in PUBLIC_CORE_IMPORT_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                imports.append(module)
                imports.extend(f"{module}.{alias.name}" for alias in node.names)

        lowered = "\n".join(imports).lower()
        for token in forbidden_tokens:
            assert token not in lowered, (path, token, imports)


def test_public_mcp_inventory_has_no_private_provider_tools():
    from app.auth import MCP_TOOL_POLICIES
    from app.platform.capabilities import ADDED_TOOLS, ORIGINAL_TOOLS

    exposed = set(ORIGINAL_TOOLS + ADDED_TOOLS)
    assert not {name for name in exposed if "pars_tida" in name.lower()}
    assert not {name for name in MCP_TOOL_POLICIES if "pars_tida" in name.lower()}
