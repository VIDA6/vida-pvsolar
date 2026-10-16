from __future__ import annotations

from datetime import datetime, timezone

from app.platform.engineering_trace import EngineeringTraceRequest
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.models import Evidence
from app.platform.package import EngineeringPackage
from app.platform.reproducibility import (
    EngineSnapshot,
    StudyManifest,
    ValidationEvidenceReference,
)
from app.services.engineering_trace import build_engineering_trace


NOW = datetime(2026, 10, 7, 9, 30, tzinfo=timezone.utc)


def _package() -> EngineeringPackage:
    return EngineeringPackage(
        project_id="project.1",
        revision=2,
        software_version="1.2.3",
        generated_at=NOW,
        input_hash="a" * 64,
        normalized_inputs={"project_id": "project.1"},
        status="PARTIAL",
        sections={},
        calculation_register=[
            {
                "calculation_id": "calc.energy",
                "domain": "yield",
                "method": "yield_adapter_v1",
                "method_version": "1.0",
                "input_hash": "a" * 64,
                "input_references": ["requirements", "inverter.1"],
                "result": {"annual_energy_kwh": 12345.0},
                "status": "PASS",
                "normalized_inputs": None,
                "equations": [],
                "assumptions": ["Weather profile is caller supplied."],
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
                "warnings": ["Synthetic warning retained for trace."],
                "limitations": ["Synthetic calculation limitation retained for trace."],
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
        graph=KnowledgeGraph(
            nodes=[
                Node(node_id="requirements", type="PROJECT", revision=2),
                Node(node_id="inverter.1", type="INVERTER", revision=1),
                Node(node_id="evidence:datasheet.1", type="SOURCE", revision=1),
                Node(node_id="calc.energy", type="CALCULATION", revision=2),
                Node(node_id="report.1", type="REPORT", revision=1),
            ],
            edges=[
                Edge(source="calc.energy", target="requirements", relation="DEPENDS_ON"),
                Edge(source="calc.energy", target="inverter.1", relation="DEPENDS_ON"),
                Edge(source="inverter.1", target="evidence:datasheet.1", relation="SOURCED_FROM"),
                Edge(source="report.1", target="calc.energy", relation="DEPENDS_ON"),
            ],
        ),
        topology={"components": [], "connections": []},
        qa=[],
        blockers=[],
        limitations=["Foundation check not performed."],
    )


def _manifest() -> StudyManifest:
    return StudyManifest(
        study_id="study.1",
        project_id="project.1",
        revision=2,
        study_type="PV_YIELD",
        study_fidelity="PRELIMINARY",
        created_at=NOW,
        engines=[
            EngineSnapshot(
                engine_id="vida.yield",
                distribution="vida-pvsolar",
                version="1.2.3",
                role="SOLVER",
                source="synthetic fixture",
            )
        ],
        validation_status="EXECUTED",
        validation_evidence=[
            ValidationEvidenceReference(
                evidence_id="verify.energy.1",
                kind="INDEPENDENT_VERIFICATION",
                reference="verification:verify.energy.1;result:calc.energy",
            )
        ],
    )


def test_structured_trace_collects_canonical_lineage_without_generated_statement():
    trace = build_engineering_trace(
        EngineeringTraceRequest(
            package=_package(),
            calculation_id="calc.energy",
            study_manifest=_manifest(),
            engine_id="vida.yield",
        )
    )

    assert trace.project_id == "project.1"
    assert trace.study_id == "study.1"
    assert trace.subject_id == "calc.energy"
    assert trace.subject_type == "CALCULATION"
    assert trace.revision == 2
    assert trace.input_references == ["inverter.1", "requirements"]
    assert trace.method_reference.method == "yield_adapter_v1"
    assert trace.engine_reference is not None
    assert trace.result_reference.status == "PASS"
    assert trace.evidence_references == ["datasheet.1"]
    assert trace.validation_references == ["verify.energy.1"]
    assert trace.dependency_references == ["report.1"]
    assert len(trace.check_references) == 1
    assert trace.check_references[0].category == "energy_balance"
    assert trace.check_references[0].status == "PASS"
    assert trace.check_references[0].reason == "Residual is within the supplied tolerance."
    assert trace.check_references[0].source == "deterministic solver"
    assert trace.assumptions[0].status == "ASSUMED"
    assert "Synthetic warning retained for trace." in trace.warnings
    assert "Synthetic calculation limitation retained for trace." in trace.limitations
    assert not hasattr(trace, "statement")


def test_trace_hash_is_deterministic():
    request = EngineeringTraceRequest(
        package=_package(),
        calculation_id="calc.energy",
        study_manifest=_manifest(),
        engine_id="vida.yield",
    )

    first = build_engineering_trace(request)
    second = build_engineering_trace(request)

    assert first.semantic_hash() == second.semantic_hash()


def test_transitive_evidence_comes_from_graph_not_guessing():
    trace = build_engineering_trace(
        EngineeringTraceRequest(
            package=_package(),
            calculation_id="calc.energy",
            study_manifest=_manifest(),
        )
    )

    assert trace.evidence_references == ["datasheet.1"]
    assert "ENGINE_REFERENCE_NOT_AVAILABLE" in trace.limitations


def test_trace_infers_engine_from_calculation_metadata():
    package = _package()
    calculations = [dict(item) for item in package.calculation_register]
    calculations[0]["engine_id"] = "vida.yield"
    package = package.model_copy(update={"calculation_register": calculations})

    trace = build_engineering_trace(
        EngineeringTraceRequest(
            package=package,
            calculation_id="calc.energy",
            study_manifest=_manifest(),
        )
    )

    assert trace.engine_reference is not None
    assert trace.engine_reference.engine_id == "vida.yield"


def test_declared_calculation_engine_missing_from_manifest_fails_closed():
    package = _package()
    calculations = [dict(item) for item in package.calculation_register]
    calculations[0]["engine_id"] = "vida.missing"
    package = package.model_copy(update={"calculation_register": calculations})

    try:
        build_engineering_trace(
            EngineeringTraceRequest(
                package=package,
                calculation_id="calc.energy",
                study_manifest=_manifest(),
            )
        )
    except ValueError as exc:
        assert str(exc) == "TRACE_ENGINE_REFERENCE_NOT_FOUND"
    else:
        raise AssertionError("declared engine provenance must exist in StudyManifest")
