from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.engineering_explanation import EngineeringExplanationRequest
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.models import Evidence
from app.platform.package import EngineeringPackage
from app.platform.reproducibility import (
    EngineSnapshot,
    StudyManifest,
    ValidationEvidenceReference,
)
from app.services.engineering_explanation import explain_engineering_result


NOW = datetime(2026, 10, 7, 9, 0, tzinfo=timezone.utc)


def _package() -> EngineeringPackage:
    graph = KnowledgeGraph(
        nodes=[
            Node(node_id="requirements", type="PROJECT", revision=2),
            Node(node_id="evidence:datasheet.1", type="SOURCE", revision=1),
            Node(node_id="calc.energy", type="CALCULATION", revision=2),
            Node(node_id="report.1", type="REPORT", revision=1),
        ],
        edges=[
            Edge(source="calc.energy", target="requirements", relation="DEPENDS_ON"),
            Edge(source="calc.energy", target="evidence:datasheet.1", relation="SOURCED_FROM"),
            Edge(source="report.1", target="calc.energy", relation="DEPENDS_ON"),
        ],
    )
    return EngineeringPackage(
        project_id="project.1",
        revision=2,
        software_version="1.2.3",
        generated_at=NOW,
        input_hash="a" * 64,
        normalized_inputs={"project_id": "project.1"},
        status="PARTIAL",
        sections={
            "03_assumptions": ["Ambient temperature is caller supplied."],
        },
        calculation_register=[
            {
                "calculation_id": "calc.energy",
                "domain": "yield",
                "method": "yield_adapter_v1",
                "method_version": "1.0",
                "input_hash": "a" * 64,
                "input_references": ["requirements"],
                "result": {"annual_energy_kwh": 12345.0},
                "status": "PASS",
                "normalized_inputs": None,
                "equations": [],
                "assumptions": ["Ambient temperature is caller supplied."],
                "checks": [
                    {
                        "category": "energy_balance",
                        "status": "PASS",
                        "limit": 0.001,
                        "calculated_value": 0.0,
                        "reason": "Residual is within the supplied tolerance.",
                        "source": "deterministic solver",
                    }
                ],
                "warnings": [],
                "limitations": [],
            }
        ],
        evidence=[
            Evidence(
                evidence_id="datasheet.1",
                type="MANUFACTURER_DATASHEET",
                source="synthetic datasheet",
                quality="VERIFIED",
            )
        ],
        graph=graph,
        topology={"components": [], "connections": []},
        qa=[],
        blockers=[],
        limitations=["Foundation check not performed."],
    )


def _manifest(*, include_engine: bool = True) -> StudyManifest:
    engines = (
        [
            EngineSnapshot(
                engine_id="vida.yield",
                distribution="vida-pvsolar",
                version="1.2.3",
                role="SOLVER",
                source="synthetic test fixture",
            )
        ]
        if include_engine
        else []
    )
    return StudyManifest(
        study_id="study.1",
        project_id="project.1",
        revision=2,
        study_type="PV_YIELD",
        study_fidelity="PRELIMINARY",
        created_at=NOW,
        engines=engines,
        validation_status="EXECUTED",
        validation_evidence=[
            ValidationEvidenceReference(
                evidence_id="verify.energy.1",
                kind="INDEPENDENT_VERIFICATION",
                reference="verification:verify.energy.1;result:calc.energy",
            )
        ],
    )


def test_structured_explanation_uses_only_canonical_trace():
    explanation = explain_engineering_result(
        EngineeringExplanationRequest(
            package=_package(),
            calculation_id="calc.energy",
            study_manifest=_manifest(),
            engine_id="vida.yield",
        )
    )

    assert explanation.project_id == "project.1"
    assert explanation.study_id == "study.1"
    assert explanation.subject_id == "calc.energy"
    assert explanation.subject_type == "CALCULATION"
    assert explanation.revision == 2
    assert explanation.method_reference.method == "yield_adapter_v1"
    assert explanation.method_reference.version == "1.0"
    assert explanation.engine_reference is not None
    assert explanation.engine_reference.engine_id == "vida.yield"
    assert explanation.result_reference.result_hash
    assert explanation.result_reference.status == "PASS"
    assert explanation.input_references == ["requirements"]
    assert explanation.evidence_references == ["datasheet.1"]
    assert explanation.validation_references == ["verify.energy.1"]
    assert explanation.dependency_references == ["report.1"]
    assert len(explanation.check_references) == 1
    assert explanation.check_references[0].reason == "Residual is within the supplied tolerance."


def test_assumptions_remain_explicitly_assumed_not_measured():
    explanation = explain_engineering_result(
        EngineeringExplanationRequest(
            package=_package(),
            calculation_id="calc.energy",
            study_manifest=_manifest(),
            engine_id="vida.yield",
        )
    )

    assert explanation.assumptions
    assert explanation.assumptions[0].status == "ASSUMED"
    assert "Ambient temperature" in explanation.assumptions[0].statement


def test_missing_engine_metadata_is_exposed_not_invented():
    explanation = explain_engineering_result(
        EngineeringExplanationRequest(
            package=_package(),
            calculation_id="calc.energy",
            study_manifest=_manifest(include_engine=False),
        )
    )

    assert explanation.engine_reference is None
    assert "ENGINE_REFERENCE_NOT_AVAILABLE" in explanation.limitations


def test_unknown_engine_id_fails_closed():
    with pytest.raises(ValueError, match="EXPLANATION_ENGINE_REFERENCE_NOT_FOUND"):
        explain_engineering_result(
            EngineeringExplanationRequest(
                package=_package(),
                calculation_id="calc.energy",
                study_manifest=_manifest(),
                engine_id="missing.engine",
            )
        )


def test_unknown_calculation_fails_closed():
    with pytest.raises(ValueError, match="EXPLANATION_CALCULATION_NOT_FOUND"):
        explain_engineering_result(
            EngineeringExplanationRequest(
                package=_package(),
                calculation_id="calc.missing",
                study_manifest=_manifest(),
            )
        )


def test_statement_is_deterministic_and_contains_no_generated_causality():
    request = EngineeringExplanationRequest(
        package=_package(),
        calculation_id="calc.energy",
        study_manifest=_manifest(),
        engine_id="vida.yield",
    )
    left = explain_engineering_result(request)
    right = explain_engineering_result(request)

    assert left.statement == right.statement
    assert left.semantic_hash() == right.semantic_hash()
    assert left.statement == (
        "calc.energy records a PASS result produced by method "
        "yield_adapter_v1 version 1.0."
    )
