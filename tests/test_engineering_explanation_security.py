from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone

import pytest

from app.auth import Principal
from app.platform.engineering_explanation import (
    EngineeringExplanationAccessContext,
    EngineeringExplanationRequest,
)
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.models import Evidence
from app.platform.package import EngineeringPackage
from app.platform.reproducibility import EngineSnapshot, StudyManifest
from app.services.engineering_explanation import (
    explain_engineering_result_authorized,
)


NOW = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)
TENANT = "tenant.a"
PROJECT = "project.secure"


def _principal(*resources: str) -> Principal:
    return Principal(
        subject="engineer.1",
        client_id="client.1",
        issuer="test",
        scopes=frozenset({"vida:read", "vida:engineering"}),
        roles=frozenset({"engineer"}),
        resources=frozenset(resources),
        auth_type="test",
    )


def _package() -> EngineeringPackage:
    return EngineeringPackage(
        project_id=PROJECT,
        revision=3,
        software_version="1.1.0-rc2",
        generated_at=NOW,
        input_hash="a" * 64,
        normalized_inputs={"project_id": PROJECT},
        status="PARTIAL",
        sections={},
        calculation_register=[
            {
                "calculation_id": "calc.secure",
                "domain": "yield",
                "engine_id": "vida.yield",
                "method": "yield_adapter_v1",
                "method_version": "1.0",
                "input_hash": "a" * 64,
                "input_references": ["requirements"],
                "result": {"annual_energy_kwh": 1234.0},
                "status": "PASS",
                "normalized_inputs": None,
                "equations": [],
                "assumptions": ["Weather input is caller supplied."],
                "checks": [],
                "warnings": [],
                "limitations": [],
                "chain_of_thought": "must never appear in explanation output",
                "raw_reasoning": "must never appear in explanation output",
            }
        ],
        evidence=[
            Evidence(
                evidence_id="evidence.secure",
                type="USER_INPUT",
                source="synthetic secure fixture",
            )
        ],
        graph=KnowledgeGraph(
            nodes=[
                Node(node_id="requirements", type="PROJECT", revision=3),
                Node(node_id="calc.secure", type="CALCULATION", revision=3),
                Node(node_id="report.secure", type="REPORT", revision=1),
            ],
            edges=[
                Edge(source="calc.secure", target="requirements", relation="DEPENDS_ON"),
                Edge(source="report.secure", target="calc.secure", relation="DEPENDS_ON"),
            ],
        ),
        topology={"components": [], "connections": []},
        qa=[],
        blockers=[],
        limitations=[],
    )


def _manifest() -> StudyManifest:
    return StudyManifest(
        study_id="study.secure",
        project_id=PROJECT,
        revision=1,
        study_type="PV_YIELD",
        study_fidelity="PRELIMINARY",
        created_at=NOW,
        engines=[
            EngineSnapshot(
                engine_id="vida.yield",
                distribution="vida-pvsolar",
                version="1.1.0-rc2",
                role="SOLVER",
                source="Vida native engineering pipeline",
            )
        ],
        validation_status="EXECUTED",
    )


def _request(package: EngineeringPackage | None = None) -> EngineeringExplanationRequest:
    return EngineeringExplanationRequest(
        package=package or _package(),
        calculation_id="calc.secure",
        study_manifest=_manifest(),
    )


def _context(**updates) -> EngineeringExplanationAccessContext:
    values = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "revision": 3,
    }
    values.update(updates)
    return EngineeringExplanationAccessContext(**values)


def test_authorized_explanation_requires_matching_tenant_and_project_grants():
    result = explain_engineering_result_authorized(
        _principal(f"tenant:{TENANT}", f"project:{PROJECT}"),
        context=_context(),
        request=_request(),
    )

    assert result.project_id == PROJECT
    assert result.subject_id == "calc.secure"


def test_cross_tenant_explanation_fails_closed_before_execution():
    with pytest.raises(PermissionError, match="TENANT_ACCESS_DENIED"):
        explain_engineering_result_authorized(
            _principal("tenant:tenant.other", f"project:{PROJECT}"),
            context=_context(),
            request=_request(),
        )


def test_cross_project_explanation_fails_closed_before_execution():
    with pytest.raises(PermissionError, match="PROJECT_ACCESS_DENIED"):
        explain_engineering_result_authorized(
            _principal(f"tenant:{TENANT}", "project:project.other"),
            context=_context(),
            request=_request(),
        )


def test_authorized_context_must_match_package_project_and_revision():
    principal = _principal(f"tenant:{TENANT}", f"project:{PROJECT}", "project:project.other")

    with pytest.raises(PermissionError, match="PROJECT_RESOURCE_MISMATCH"):
        explain_engineering_result_authorized(
            principal,
            context=_context(project_id="project.other"),
            request=_request(),
        )

    with pytest.raises(PermissionError, match="REVISION_RESOURCE_MISMATCH"):
        explain_engineering_result_authorized(
            principal,
            context=_context(revision=2),
            request=_request(),
        )


def test_secret_shaped_calculation_payload_is_rejected_before_explanation():
    package = _package()
    calculations = deepcopy(package.calculation_register)
    calculations[0]["result"] = {
        "annual_energy_kwh": 1234.0,
        "api_key": "DO_NOT_LEAK",
    }
    unsafe = package.model_copy(update={"calculation_register": calculations})

    with pytest.raises(ValueError, match="Credential fields are forbidden"):
        explain_engineering_result_authorized(
            _principal(f"tenant:{TENANT}", f"project:{PROJECT}"),
            context=_context(),
            request=_request(unsafe),
        )


def test_explanation_never_exposes_hidden_reasoning_fields_and_is_deterministic():
    principal = _principal(f"tenant:{TENANT}", f"project:{PROJECT}")
    request = _request()
    context = _context()

    first = explain_engineering_result_authorized(
        principal,
        context=context,
        request=request,
    )
    second = explain_engineering_result_authorized(
        principal,
        context=context,
        request=request,
    )

    payload = first.model_dump(mode="json")
    serialized = str(payload).lower()

    assert "chain_of_thought" not in payload
    assert "raw_reasoning" not in payload
    assert "must never appear in explanation output" not in serialized
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.semantic_hash() == second.semantic_hash()
