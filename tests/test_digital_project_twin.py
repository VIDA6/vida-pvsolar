from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.commercial_lifecycle import ProjectActivation
from app.platform.crm import ProjectReference
from app.platform.digital_twin import (
    CanonicalTwinReference,
    DigitalProjectTwin,
    TwinLayerReference,
    TwinLifecycleReference,
)
from app.platform.evidence import Project
from app.platform.integrations import IntegrationCustomer, IntegrationSite, ProjectIntakeDraft
from app.platform.graph import KnowledgeGraph, Node
from app.services import digital_twin, project_delivery_storage


NOW = datetime(2026, 10, 5, 18, 0, tzinfo=timezone.utc)


def _activation(state: str = "ACTIVE") -> ProjectActivation:
    return ProjectActivation(
        activation_id="project-activation.1",
        project_id="project.1",
        proposal_id="proposal.1",
        revision=2 if state == "ACTIVE" else 1,
        state=state,
        acceptance_evidence_ids=["acceptance.1"] if state == "ACTIVE" else [],
        activated_at=NOW if state == "ACTIVE" else None,
        created_at=NOW,
        updated_at=NOW,
    )


def _project() -> Project:
    return Project(
        project_id="project.1",
        requirements_reference="requirements.project.1",
    )


def _crm_project() -> ProjectReference:
    return ProjectReference(
        project_id="project.1",
        correlation_id="corr.1",
        study_ids=["study.1"],
    )


def _intake() -> ProjectIntakeDraft:
    return ProjectIntakeDraft(
        project_id="project.1",
        request_id="request.1",
        source="PARS_ENERGY",
        source_request_id="external.1",
        revision=1,
        customer=IntegrationCustomer(customer_id="customer.1"),
        site=IntegrationSite(site_id="site.1"),
        engineering_readiness="READY_FOR_ENGINEERING",
        created_at=NOW,
    )


def _reference(
    reference_id: str,
    kind: str,
    *,
    tenant_id: str = "tenant.a",
    revision: int | None = None,
) -> CanonicalTwinReference:
    return CanonicalTwinReference(
        reference_id=reference_id,
        kind=kind,
        tenant_id=tenant_id,
        project_id="project.1",
        site_id="site.1",
        study_id="study.1",
        revision=revision,
    )


def _extra_references() -> list[CanonicalTwinReference]:
    return [
        _reference("design.r1", "DESIGN_REVISION", revision=1),
        _reference("approved.r2", "APPROVED_DESIGN_REVISION", revision=2),
        _reference("ifc.r3", "IFC_REVISION", revision=3),
        _reference("asbuilt.r4", "AS_BUILT_REVISION", revision=4),
        _reference("operational.r5", "OPERATIONAL_REVISION", revision=5),
        _reference("asset.inv.1", "ASSET"),
        _reference("document.sld.1", "DOCUMENT"),
        _reference("evidence.approval", "EVIDENCE"),
        _reference("evidence.ifc", "EVIDENCE"),
        _reference("evidence.asbuilt", "EVIDENCE"),
        _reference("evidence.operational", "EVIDENCE"),
    ]


def _index(*, extra=None):
    return digital_twin.build_canonical_twin_index(
        tenant_id="tenant.a",
        project=_project(),
        crm_project=_crm_project(),
        intake=_intake(),
        activation=_activation(),
        study_id="study.1",
        extra_references=_extra_references() if extra is None else extra,
    )


def _design_twin():
    return digital_twin.create_design_twin(
        index=_index(),
        activation=_activation(),
        design_revision_reference="design.r1",
        layers=[
            TwinLayerReference(
                layer="ASSETS",
                reference_ids=["asset.inv.1"],
            ),
            TwinLayerReference(
                layer="DOCUMENTS",
                reference_ids=["document.sld.1"],
            ),
        ],
        now=NOW,
    )


def _advance_to_operational():
    index = _index()
    twin = _design_twin()
    twin = digital_twin.transition_twin(
        twin,
        target_state="APPROVED_DESIGN",
        lifecycle_reference=TwinLifecycleReference(
            reference_id="approved.r2",
            revision=2,
            evidence_ids=["evidence.approval"],
        ),
        index=index,
        now=NOW,
    )
    twin = digital_twin.transition_twin(
        twin,
        target_state="ISSUED_FOR_CONSTRUCTION",
        lifecycle_reference=TwinLifecycleReference(
            reference_id="ifc.r3",
            revision=3,
            evidence_ids=["evidence.ifc"],
        ),
        index=index,
        now=NOW,
    )
    twin = digital_twin.transition_twin(
        twin,
        target_state="AS_BUILT",
        lifecycle_reference=TwinLifecycleReference(
            reference_id="asbuilt.r4",
            revision=4,
            evidence_ids=["evidence.asbuilt"],
        ),
        index=index,
        now=NOW,
    )
    twin = digital_twin.transition_twin(
        twin,
        target_state="CURRENT_OPERATIONAL_STATE",
        lifecycle_reference=TwinLifecycleReference(
            reference_id="operational.r5",
            revision=5,
            evidence_ids=["evidence.operational"],
        ),
        index=index,
        now=NOW,
    )
    return twin


def test_twin_creation_from_canonical_project_and_reference_preservation():
    twin = _design_twin()
    assert twin.lifecycle_state == "DESIGN"
    assert twin.tenant_id == "tenant.a"
    assert twin.project_id == "project.1"
    assert twin.site_id == "site.1"
    assert twin.study_id == "study.1"
    assert twin.activation_id == "project-activation.1"
    assert twin.design_revision_reference == "design.r1"


def test_project_activation_compatibility_requires_active_project():
    with pytest.raises(ValueError, match="ACTIVE_PROJECT_ACTIVATION_REQUIRED"):
        digital_twin.build_canonical_twin_index(
            tenant_id="tenant.a",
            project=_project(),
            crm_project=_crm_project(),
            intake=_intake(),
            activation=_activation("PENDING"),
            study_id="study.1",
        )


def test_invalid_cross_tenant_reference_is_rejected():
    refs = _extra_references()
    refs.append(_reference("asset.foreign", "ASSET", tenant_id="tenant.b"))
    with pytest.raises(ValidationError, match="CROSS_TENANT_TWIN_REFERENCE"):
        _index(extra=refs)


def test_missing_reference_is_rejected():
    with pytest.raises(ValueError, match="UNKNOWN_CANONICAL_TWIN_REFERENCE"):
        digital_twin.create_design_twin(
            index=_index(),
            activation=_activation(),
            layers=[
                TwinLayerReference(
                    layer="DOCUMENTS",
                    reference_ids=["document.missing"],
                )
            ],
            now=NOW,
        )


def test_design_lifecycle_requires_no_inferred_approval():
    twin = digital_twin.create_design_twin(
        index=_index(),
        activation=_activation(),
        now=NOW,
    )
    assert twin.lifecycle_state == "DESIGN"
    assert twin.approved_design is None
    assert twin.issued_for_construction is None
    assert twin.as_built is None
    assert twin.operational is None


def test_approved_design_requires_explicit_reference_and_evidence():
    twin = _design_twin()
    with pytest.raises(ValidationError):
        TwinLifecycleReference(
            reference_id="approved.r2",
            revision=2,
            evidence_ids=[],
        )
    with pytest.raises(ValueError, match="CANONICAL_TWIN_REFERENCE_KIND_MISMATCH"):
        digital_twin.transition_twin(
            twin,
            target_state="APPROVED_DESIGN",
            lifecycle_reference=TwinLifecycleReference(
                reference_id="ifc.r3",
                revision=3,
                evidence_ids=["evidence.approval"],
            ),
            index=_index(),
            now=NOW,
        )


def test_ifc_requires_explicit_ifc_reference_and_evidence():
    with pytest.raises(ValidationError):
        TwinLifecycleReference(
            reference_id="ifc.r3",
            revision=3,
            evidence_ids=[],
        )

    twin = digital_twin.transition_twin(
        _design_twin(),
        target_state="APPROVED_DESIGN",
        lifecycle_reference=TwinLifecycleReference(
            reference_id="approved.r2",
            revision=2,
            evidence_ids=["evidence.approval"],
        ),
        index=_index(),
        now=NOW,
    )
    with pytest.raises(ValueError, match="CANONICAL_TWIN_REFERENCE_KIND_MISMATCH"):
        digital_twin.transition_twin(
            twin,
            target_state="ISSUED_FOR_CONSTRUCTION",
            lifecycle_reference=TwinLifecycleReference(
                reference_id="approved.r2",
                revision=2,
                evidence_ids=["evidence.ifc"],
            ),
            index=_index(),
            now=NOW,
        )


def test_as_built_and_operational_states_fail_closed_without_references():
    base = _design_twin().model_dump(mode="python")
    with pytest.raises(ValidationError, match="AS_BUILT_REQUIRES"):
        DigitalProjectTwin(
            **{
                **base,
                "revision": 4,
                "supersedes_revision": 3,
                "lifecycle_state": "AS_BUILT",
                "as_built": None,
            }
        )
    with pytest.raises(ValidationError, match="CURRENT_OPERATIONAL_STATE_REQUIRES"):
        DigitalProjectTwin(
            **{
                **base,
                "revision": 5,
                "supersedes_revision": 4,
                "lifecycle_state": "CURRENT_OPERATIONAL_STATE",
                "operational": None,
            }
        )


def test_lifecycle_transition_is_explicit_and_sequential():
    twin = _design_twin()
    with pytest.raises(ValueError, match="EXPLICIT_AND_SEQUENTIAL"):
        digital_twin.transition_twin(
            twin,
            target_state="AS_BUILT",
            lifecycle_reference=TwinLifecycleReference(
                reference_id="asbuilt.r4",
                revision=4,
                evidence_ids=["evidence.asbuilt"],
            ),
            index=_index(),
            now=NOW,
        )


def test_no_engineering_payload_can_be_duplicated_inside_twin():
    data = _design_twin().model_dump(mode="python")
    data["pv_capacity_kwp"] = 100.0
    with pytest.raises(ValidationError):
        DigitalProjectTwin(**data)


def test_deterministic_serialization_and_hash():
    left = _design_twin()
    right = DigitalProjectTwin(
        **{
            **left.model_dump(mode="python"),
            "layers": list(reversed(left.layers)),
        }
    )
    assert left.semantic_payload() == right.semantic_payload()
    assert left.semantic_hash() == right.semantic_hash()


def test_round_trip_persistence_revision_immutability_and_audit(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    index = _index()
    design = _design_twin()
    saved = project_delivery_storage.save_twin_revision(
        db,
        design,
        actor_id="engineer.1",
    )
    assert saved == design
    assert project_delivery_storage.save_twin_revision(
        db,
        design,
        actor_id="engineer.1",
    ) == design

    approved = digital_twin.transition_twin(
        design,
        target_state="APPROVED_DESIGN",
        lifecycle_reference=TwinLifecycleReference(
            reference_id="approved.r2",
            revision=2,
            evidence_ids=["evidence.approval"],
        ),
        index=index,
        now=NOW,
    )
    project_delivery_storage.save_twin_revision(
        db,
        approved,
        actor_id="reviewer.1",
    )

    history = project_delivery_storage.list_twin_revisions(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        twin_id=design.twin_id,
    )
    assert [item.revision for item in history] == [1, 2]
    assert history[0].lifecycle_state == "DESIGN"
    assert history[1].lifecycle_state == "APPROVED_DESIGN"

    events = project_delivery_storage.list_twin_audit_events(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        twin_id=design.twin_id,
    )
    assert [item.action for item in events] == ["CREATE", "TRANSITION"]
    assert events[1].from_state == "DESIGN"
    assert events[1].to_state == "APPROVED_DESIGN"

    conflicting = design.model_copy(
        update={"design_revision_reference": None}
    )
    with pytest.raises(ValueError, match="DIGITAL_TWIN_REVISION_CONFLICT"):
        project_delivery_storage.save_twin_revision(
            db,
            conflicting,
            actor_id="engineer.1",
        )


def test_persistence_is_tenant_scoped_below_api_layer(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    twin = _design_twin()
    project_delivery_storage.save_twin_revision(
        db,
        twin,
        actor_id="engineer.1",
    )

    assert project_delivery_storage.get_twin_revision(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        twin_id=twin.twin_id,
        revision=1,
    ) == twin
    assert project_delivery_storage.get_twin_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        twin_id=twin.twin_id,
        revision=1,
    ) is None


def test_full_explicit_lifecycle_reaches_operational_state():
    twin = _advance_to_operational()
    assert twin.revision == 5
    assert twin.lifecycle_state == "CURRENT_OPERATIONAL_STATE"
    assert twin.approved_design is not None
    assert twin.issued_for_construction is not None
    assert twin.as_built is not None
    assert twin.operational is not None


def test_twin_integrates_with_existing_knowledge_graph():
    twin = _design_twin()
    graph = KnowledgeGraph(nodes=[], edges=[])
    integrated = digital_twin.integrate_twin_with_knowledge_graph(
        graph,
        twin=twin,
        index=_index(),
    )

    node_by_id = {node.node_id: node for node in integrated.nodes}
    assert node_by_id[twin.twin_id].type == "DIGITAL_TWIN"
    assert node_by_id[twin.twin_id].revision == 1
    assert node_by_id[twin.twin_id].input_hash == twin.semantic_hash()
    assert node_by_id["project.1"].type == "PROJECT"
    assert node_by_id["site.1"].type == "SITE"
    assert node_by_id["study.1"].type == "STUDY"
    assert node_by_id["asset.inv.1"].type == "ASSET"
    assert node_by_id["document.sld.1"].type == "DOCUMENT"

    dependencies = {
        (edge.source, edge.target, edge.relation)
        for edge in integrated.edges
        if edge.source == twin.twin_id
    }
    assert (twin.twin_id, "project.1", "DEPENDS_ON") in dependencies
    assert (twin.twin_id, "site.1", "DEPENDS_ON") in dependencies
    assert (twin.twin_id, "document.sld.1", "DEPENDS_ON") in dependencies


def test_canonical_change_marks_twin_stale_in_existing_graph():
    twin = _design_twin()
    integrated = digital_twin.integrate_twin_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        twin=twin,
        index=_index(),
    )
    impact = integrated.impact(["document.sld.1"])
    assert twin.twin_id in impact["stale_results"]
    assert twin.twin_id in impact["required_recalculation"]
    assert next(node for node in integrated.nodes if node.node_id == twin.twin_id).stale is False
    impacted_twin = next(
        node for node in impact["graph"]["nodes"]
        if node["node_id"] == twin.twin_id
    )
    assert impacted_twin["stale"] is True


def test_twin_graph_trace_reaches_canonical_references():
    twin = _design_twin()
    integrated = digital_twin.integrate_twin_with_knowledge_graph(
        KnowledgeGraph(nodes=[], edges=[]),
        twin=twin,
        index=_index(),
    )
    traced = integrated.trace(twin.twin_id)
    assert twin.twin_id in traced
    assert "project.1" in traced
    assert "site.1" in traced
    assert "study.1" in traced
    assert "asset.inv.1" in traced
    assert "document.sld.1" in traced
    assert "design.r1" in traced


def test_twin_graph_reuses_matching_existing_nodes_without_duplication():
    twin = _design_twin()
    graph = KnowledgeGraph(
        nodes=[
            Node(node_id="project.1", type="PROJECT", revision=7),
            Node(node_id="document.sld.1", type="DOCUMENT", revision=1),
        ],
        edges=[],
    )
    integrated = digital_twin.integrate_twin_with_knowledge_graph(
        graph,
        twin=twin,
        index=_index(),
    )
    assert [node.node_id for node in integrated.nodes].count("project.1") == 1
    assert [node.node_id for node in integrated.nodes].count("document.sld.1") == 1


def test_twin_graph_rejects_explicit_revision_conflict():
    twin = _design_twin()
    graph = KnowledgeGraph(
        nodes=[
            Node(node_id="design.r1", type="DESIGN_REVISION", revision=2),
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="TWIN_GRAPH_REFERENCE_REVISION_MISMATCH"):
        digital_twin.integrate_twin_with_knowledge_graph(
            graph,
            twin=twin,
            index=_index(),
        )


def test_twin_graph_rejects_existing_twin_semantic_conflict():
    twin = _design_twin()
    graph = KnowledgeGraph(
        nodes=[
            Node(
                node_id=twin.twin_id,
                type="DIGITAL_TWIN",
                revision=twin.revision,
                input_hash="0" * 64,
            ),
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="DIGITAL_TWIN_GRAPH_NODE_CONFLICT"):
        digital_twin.integrate_twin_with_knowledge_graph(
            graph,
            twin=twin,
            index=_index(),
        )
