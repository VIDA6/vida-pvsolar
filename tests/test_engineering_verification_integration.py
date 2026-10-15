from __future__ import annotations

from datetime import datetime, timezone

from app.platform.engineering_verification import (
    EngineeringVerificationRequest,
    EngineeringVerificationRule,
    VerificationTarget,
)
from app.platform.graph import KnowledgeGraph, Node
from app.platform.reproducibility import (
    StudyManifest,
    ValidationEvidenceReference,
    sha256_structured,
)
from app.services.engineering_verification import (
    integrate_verification_with_knowledge_graph,
    to_professional_verification_records,
    verification_validation_evidence,
    verify_engineering_result,
)


NOW = datetime(2026, 10, 7, 7, 0, tzinfo=timezone.utc)


def _record():
    payload = {"annual_energy_kwh": 1000.0}
    target = VerificationTarget(
        tenant_id="tenant.a",
        project_id="project.1",
        study_id="study.1",
        result_id="result.energy.1",
        revision=2,
        payload=payload,
        payload_hash=sha256_structured(payload),
        source_engine_id="vida.pv-yield",
        evidence_ids=["evidence.weather.1"],
    )
    request = EngineeringVerificationRequest(
        target=target,
        rules=[
            EngineeringVerificationRule(
                rule_id="verify.energy",
                calculation_id="annual_energy_aggregation",
                value_path=["annual_energy_kwh"],
                independent_value=1000.0001,
                tolerance=0.001,
                required_evidence_ids=["evidence.weather.1"],
                critical=True,
            )
        ],
        verifier_id="vida.independent-verifier",
        verifier_version="1.0",
        current_source_revision=2,
        verified_at=NOW,
    )
    return verify_engineering_result(request)


def test_professional_verification_projection_reuses_existing_contract():
    record = _record()

    rows = to_professional_verification_records(record)

    assert len(rows) == 1
    row = rows[0]
    assert row.calculation_id == "annual_energy_aggregation"
    assert row.status == "VERIFIED"
    assert row.primary_value == 1000.0
    assert row.independent_value == 1000.0001
    assert row.tolerance == 0.001
    assert row.evidence_ids == ["evidence.weather.1"]
    assert row.critical is True


def test_independent_verification_is_explicit_study_validation_evidence():
    record = _record()

    reference = verification_validation_evidence(record)

    assert isinstance(reference, ValidationEvidenceReference)
    assert reference.evidence_id == record.verification_id
    assert reference.kind == "INDEPENDENT_VERIFICATION"
    assert record.verification_id in reference.reference


def test_knowledge_graph_reuses_qa_check_and_stales_verification_when_result_changes():
    record = _record()
    graph = KnowledgeGraph(
        nodes=[
            Node(
                node_id=record.result_id,
                type="RESULT",
                revision=record.source_revision,
                input_hash=record.source_hash,
            )
        ],
        edges=[],
    )

    integrated = integrate_verification_with_knowledge_graph(
        graph,
        verification=record,
    )

    nodes = {node.node_id: node for node in integrated.nodes}
    assert nodes[record.verification_id].type == "QA_CHECK"
    assert nodes[record.verification_id].revision == record.source_revision
    assert nodes[record.verification_id].input_hash == record.semantic_hash()

    edges = {
        (edge.source, edge.target, edge.relation)
        for edge in integrated.edges
    }
    assert (
        record.verification_id,
        record.result_id,
        "DEPENDS_ON",
    ) in edges
    assert (
        record.result_id,
        record.verification_id,
        "VALIDATED_BY",
    ) in edges

    impact = integrated.impact([record.result_id])
    assert record.verification_id in impact["stale_results"]


def test_graph_integration_rejects_source_revision_or_hash_drift():
    record = _record()

    wrong_revision = KnowledgeGraph(
        nodes=[
            Node(
                node_id=record.result_id,
                type="RESULT",
                revision=record.source_revision + 1,
                input_hash=record.source_hash,
            )
        ],
        edges=[],
    )
    try:
        integrate_verification_with_knowledge_graph(
            wrong_revision,
            verification=record,
        )
    except ValueError as exc:
        assert str(exc) == "VERIFICATION_SOURCE_GRAPH_MISMATCH"
    else:
        raise AssertionError("source revision drift must fail closed")

    wrong_hash = KnowledgeGraph(
        nodes=[
            Node(
                node_id=record.result_id,
                type="RESULT",
                revision=record.source_revision,
                input_hash="0" * 64,
            )
        ],
        edges=[],
    )
    try:
        integrate_verification_with_knowledge_graph(
            wrong_hash,
            verification=record,
        )
    except ValueError as exc:
        assert str(exc) == "VERIFICATION_SOURCE_GRAPH_MISMATCH"
    else:
        raise AssertionError("source hash drift must fail closed")


def test_study_manifest_accepts_independent_verification_validation_evidence():
    record = _record()
    reference = verification_validation_evidence(record)

    manifest = StudyManifest(
        study_id=record.study_id,
        project_id=record.project_id,
        revision=1,
        study_type="PV_YIELD",
        study_fidelity="PRELIMINARY",
        created_at=NOW,
        validation_status="VALIDATED",
        validation_evidence=[reference],
    )

    assert manifest.validation_evidence[0].kind == "INDEPENDENT_VERIFICATION"


def test_graph_integration_reuses_existing_simulation_node_without_duplicate_result():
    payload = {"interval_count": 8760}
    target = VerificationTarget(
        tenant_id="tenant.a",
        project_id="project.1",
        study_id="study.1",
        result_id="candidate.1:simulation",
        subject_type="SIMULATION",
        revision=4,
        payload=payload,
        payload_hash=sha256_structured(payload),
        source_engine_id="vida.simulation",
        evidence_ids=["evidence.profile.1"],
    )
    request = EngineeringVerificationRequest(
        target=target,
        rules=[
            EngineeringVerificationRule(
                rule_id="verify.interval-count",
                calculation_id="candidate.1:simulation",
                value_path=["interval_count"],
                independent_value=8760.0,
                tolerance=0.0,
                required_evidence_ids=["evidence.profile.1"],
            )
        ],
        verifier_id="vida.independent-verifier",
        verifier_version="1.0",
        current_source_revision=4,
        verified_at=NOW,
    )
    record = verify_engineering_result(request)

    graph = KnowledgeGraph(
        nodes=[
            Node(
                node_id=record.result_id,
                type="SIMULATION",
                revision=record.source_revision,
                input_hash=None,
            )
        ],
        edges=[],
    )

    integrated = integrate_verification_with_knowledge_graph(
        graph,
        verification=record,
    )

    assert len([node for node in integrated.nodes if node.node_id == record.result_id]) == 1
    assert next(node for node in integrated.nodes if node.node_id == record.result_id).type == "SIMULATION"
    assert next(node for node in integrated.nodes if node.node_id == record.verification_id).type == "QA_CHECK"
    assert record.verification_id in integrated.impact([record.result_id])["stale_results"]
