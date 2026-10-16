from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.asset_registry import (
    AssetHierarchyReference,
    AssetRegistrySnapshot,
    CanonicalAssetIndex,
)
from app.platform.digital_twin import DigitalProjectTwin
from app.platform.lifecycle_records import AssetRegisterItem
from app.platform.graph import Edge, KnowledgeGraph, Node
from app.services import asset_registry, project_delivery_storage


NOW = datetime(2026, 10, 5, 19, 0, tzinfo=timezone.utc)


def _twin(**updates) -> DigitalProjectTwin:
    data = {
        "twin_id": "digital-twin.1",
        "tenant_id": "tenant.a",
        "project_id": "project.1",
        "site_id": "site.1",
        "study_id": "study.1",
        "activation_id": "project-activation.1",
        "revision": 1,
        "lifecycle_state": "DESIGN",
        "created_at": NOW,
        "updated_at": NOW,
    }
    data.update(updates)
    return DigitalProjectTwin(**data)


def _canonical_asset(
    asset_id: str,
    tag: str,
    asset_type: str,
    *,
    status: str = "DESIGN",
    serial_number: str | None = None,
    equipment_model_id: str | None = None,
    evidence_ids: list[str] | None = None,
) -> AssetRegisterItem:
    return AssetRegisterItem(
        asset_id=asset_id,
        tag=tag,
        asset_type=asset_type,
        equipment_model_id=equipment_model_id,
        serial_number=serial_number,
        baseline_id="baseline.1",
        status=status,
        evidence_ids=evidence_ids or [],
    )


def _canonical_index(*, assets=None, tenant_id="tenant.a") -> CanonicalAssetIndex:
    values = assets or [
        _canonical_asset("asset.pv", "PV-01", "PV_SYSTEM"),
        _canonical_asset("asset.dc", "DC-01", "DC_SYSTEM"),
        _canonical_asset(
            "asset.inv.1",
            "INV-01",
            "INVERTER",
            equipment_model_id="equipment-model.inv-a",
        ),
        _canonical_asset("asset.fan.1", "FAN-01", "COOLING_FAN"),
    ]
    return CanonicalAssetIndex(
        tenant_id=tenant_id,
        project_id="project.1",
        site_id="site.1",
        assets=values,
    )


def _hierarchy() -> list[AssetHierarchyReference]:
    return [
        AssetHierarchyReference(
            asset_id="asset.pv",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            hierarchy_level="SYSTEM",
            drawing_reference="drawing.pv-layout.1",
        ),
        AssetHierarchyReference(
            asset_id="asset.dc",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            hierarchy_level="SUBSYSTEM",
            parent_asset_id="asset.pv",
        ),
        AssetHierarchyReference(
            asset_id="asset.inv.1",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            hierarchy_level="EQUIPMENT",
            parent_asset_id="asset.dc",
            document_references=["document.inv.manual"],
        ),
        AssetHierarchyReference(
            asset_id="asset.fan.1",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            hierarchy_level="COMPONENT",
            parent_asset_id="asset.inv.1",
        ),
    ]


def _registry() -> AssetRegistrySnapshot:
    return asset_registry.create_asset_registry(
        twin=_twin(),
        canonical_assets=_canonical_index(),
        assets=_hierarchy(),
        now=NOW,
    )


def test_registry_uses_canonical_context_and_hierarchy():
    registry = _registry()
    assert registry.tenant_id == "tenant.a"
    assert registry.project_id == "project.1"
    assert registry.site_id == "site.1"
    assert registry.twin_id == "digital-twin.1"
    assert registry.revision == 1
    by_id = {item.asset_id: item for item in registry.assets}
    assert by_id["asset.pv"].parent_asset_id is None
    assert by_id["asset.dc"].parent_asset_id == "asset.pv"
    assert by_id["asset.inv.1"].parent_asset_id == "asset.dc"
    assert by_id["asset.fan.1"].parent_asset_id == "asset.inv.1"


def test_unknown_canonical_asset_fails_closed():
    refs = _hierarchy()
    refs.append(
        AssetHierarchyReference(
            asset_id="asset.unknown",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            hierarchy_level="COMPONENT",
            parent_asset_id="asset.inv.1",
        )
    )
    with pytest.raises(ValueError, match="UNKNOWN_CANONICAL_ASSET"):
        asset_registry.create_asset_registry(
            twin=_twin(),
            canonical_assets=_canonical_index(),
            assets=refs,
            now=NOW,
        )


def test_registry_rejects_cross_tenant_project_site_context():
    with pytest.raises(ValidationError, match="ASSET_REGISTRY_TENANT_CONTEXT_MISMATCH"):
        AssetRegistrySnapshot(
            registry_id="asset-registry.1",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            twin_id="digital-twin.1",
            revision=1,
            assets=[
                AssetHierarchyReference(
                    asset_id="asset.pv",
                    tenant_id="tenant.b",
                    project_id="project.1",
                    site_id="site.1",
                    hierarchy_level="SYSTEM",
                )
            ],
            created_at=NOW,
            updated_at=NOW,
        )

    with pytest.raises(ValueError, match="ASSET_REGISTRY_TWIN_PROJECT_MISMATCH"):
        asset_registry.validate_registry_twin_context(
            _registry(),
            _twin(project_id="project.other"),
        )


def test_invalid_hierarchy_and_cycle_fail_closed():
    with pytest.raises(ValidationError, match="NON_SYSTEM_ASSET_REQUIRES_PARENT"):
        AssetRegistrySnapshot(
            registry_id="asset-registry.1",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            twin_id="digital-twin.1",
            revision=1,
            assets=[
                AssetHierarchyReference(
                    asset_id="asset.inv.1",
                    tenant_id="tenant.a",
                    project_id="project.1",
                    site_id="site.1",
                    hierarchy_level="EQUIPMENT",
                )
            ],
            created_at=NOW,
            updated_at=NOW,
        )

    with pytest.raises(ValidationError, match="INVALID_ASSET_HIERARCHY_LEVEL_TRANSITION"):
        AssetRegistrySnapshot(
            registry_id="asset-registry.2",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            twin_id="digital-twin.1",
            revision=1,
            assets=[
                AssetHierarchyReference(
                    asset_id="asset.inv.1",
                    tenant_id="tenant.a",
                    project_id="project.1",
                    site_id="site.1",
                    hierarchy_level="EQUIPMENT",
                    parent_asset_id="asset.fan.1",
                ),
                AssetHierarchyReference(
                    asset_id="asset.fan.1",
                    tenant_id="tenant.a",
                    project_id="project.1",
                    site_id="site.1",
                    hierarchy_level="COMPONENT",
                    parent_asset_id="asset.inv.1",
                ),
            ],
            created_at=NOW,
            updated_at=NOW,
        )



def test_component_cycle_fails_closed():
    with pytest.raises(ValidationError, match="ASSET_HIERARCHY_CYCLE"):
        AssetRegistrySnapshot(
            registry_id="asset-registry.cycle",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            twin_id="digital-twin.1",
            revision=1,
            assets=[
                AssetHierarchyReference(
                    asset_id="asset.component.a",
                    tenant_id="tenant.a",
                    project_id="project.1",
                    site_id="site.1",
                    hierarchy_level="COMPONENT",
                    parent_asset_id="asset.component.b",
                ),
                AssetHierarchyReference(
                    asset_id="asset.component.b",
                    tenant_id="tenant.a",
                    project_id="project.1",
                    site_id="site.1",
                    hierarchy_level="COMPONENT",
                    parent_asset_id="asset.component.a",
                ),
            ],
            created_at=NOW,
            updated_at=NOW,
        )


def test_registry_does_not_duplicate_canonical_asset_payload():
    with pytest.raises(ValidationError):
        AssetHierarchyReference(
            asset_id="asset.inv.1",
            tenant_id="tenant.a",
            project_id="project.1",
            site_id="site.1",
            hierarchy_level="EQUIPMENT",
            parent_asset_id="asset.dc",
            status="INSTALLED",
            serial_number="SERIAL-1",
            equipment_model_id="equipment-model.fake",
        )


def test_materialized_view_reads_current_canonical_asset_truth():
    registry = _registry()
    original = asset_registry.materialize_registry_view(
        registry,
        _canonical_index(),
    )
    original_inv = next(row for row in original if row["asset_id"] == "asset.inv.1")
    assert original_inv["status"] == "DESIGN"
    assert original_inv["serial_number"] is None

    updated_assets = [
        _canonical_asset("asset.pv", "PV-01", "PV_SYSTEM"),
        _canonical_asset("asset.dc", "DC-01", "DC_SYSTEM"),
        _canonical_asset(
            "asset.inv.1",
            "INV-01",
            "INVERTER",
            status="INSTALLED",
            serial_number="INV-SN-001",
            equipment_model_id="equipment-model.inv-b",
            evidence_ids=["photo.inv.1"],
        ),
        _canonical_asset("asset.fan.1", "FAN-01", "COOLING_FAN"),
    ]
    refreshed = asset_registry.materialize_registry_view(
        registry,
        _canonical_index(assets=updated_assets),
    )
    refreshed_inv = next(row for row in refreshed if row["asset_id"] == "asset.inv.1")
    assert refreshed_inv["status"] == "INSTALLED"
    assert refreshed_inv["serial_number"] == "INV-SN-001"
    assert refreshed_inv["equipment_model_id"] == "equipment-model.inv-b"
    assert registry.revision == 1


def test_registry_hash_is_deterministic_across_asset_and_document_order():
    left = _registry()
    reversed_assets = []
    for item in reversed(left.assets):
        data = item.model_dump(mode="python")
        data["document_references"] = list(reversed(data["document_references"]))
        reversed_assets.append(AssetHierarchyReference(**data))
    right = AssetRegistrySnapshot(
        **{
            **left.model_dump(mode="python"),
            "assets": reversed_assets,
        }
    )
    assert left.semantic_payload() == right.semantic_payload()
    assert left.semantic_hash() == right.semantic_hash()


def test_registry_revision_round_trip_immutability_and_audit(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _registry()
    assert project_delivery_storage.save_asset_registry_revision(
        db, first, actor_id="engineer.1"
    ) == first
    assert project_delivery_storage.save_asset_registry_revision(
        db, first, actor_id="engineer.1"
    ) == first

    next_assets = _hierarchy()
    next_assets[2] = AssetHierarchyReference(
        **{
            **next_assets[2].model_dump(mode="python"),
            "monitoring_reference": "monitoring.inv.1",
        }
    )
    second = asset_registry.revise_asset_registry(
        first,
        twin=_twin(),
        canonical_assets=_canonical_index(),
        assets=next_assets,
        now=NOW,
    )
    project_delivery_storage.save_asset_registry_revision(
        db, second, actor_id="engineer.2"
    )

    history = project_delivery_storage.list_asset_registry_revisions(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        registry_id=first.registry_id,
    )
    assert [item.revision for item in history] == [1, 2]
    assert history[0].assets[2].monitoring_reference is None
    assert history[1].assets[2].monitoring_reference == "monitoring.inv.1"

    events = project_delivery_storage.list_asset_registry_audit_events(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        registry_id=first.registry_id,
    )
    assert [item.revision for item in events] == [1, 2]
    assert events[0].before_hash is None
    assert events[1].before_hash == first.semantic_hash()
    assert events[1].after_hash == second.semantic_hash()

    conflict = first.model_copy(
        update={
            "assets": [
                AssetHierarchyReference(
                    **{
                        **first.assets[0].model_dump(mode="python"),
                        "drawing_reference": "drawing.conflict",
                    }
                ),
                *first.assets[1:],
            ]
        }
    )
    with pytest.raises(ValueError, match="ASSET_REGISTRY_REVISION_CONFLICT"):
        project_delivery_storage.save_asset_registry_revision(
            db, conflict, actor_id="engineer.3"
        )


def test_asset_registry_persistence_is_tenant_scoped_below_api(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    registry = _registry()
    project_delivery_storage.save_asset_registry_revision(
        db, registry, actor_id="engineer.1"
    )
    assert project_delivery_storage.get_asset_registry_revision(
        db,
        tenant_id="tenant.a",
        project_id="project.1",
        registry_id=registry.registry_id,
        revision=1,
    ) == registry
    assert project_delivery_storage.get_asset_registry_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        registry_id=registry.registry_id,
        revision=1,
    ) is None


def test_registry_persisted_context_is_immutable(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    first = _registry()
    project_delivery_storage.save_asset_registry_revision(
        db, first, actor_id="engineer.1"
    )
    second = first.model_copy(
        update={
            "revision": 2,
            "supersedes_revision": 1,
            "site_id": "site.other",
        }
    )
    with pytest.raises(ValueError, match="ASSET_REGISTRY_CANONICAL_CONTEXT_IMMUTABLE"):
        project_delivery_storage.save_asset_registry_revision(
            db, second, actor_id="engineer.2"
        )


def _graph_with_twin_and_downstream() -> KnowledgeGraph:
    twin = _twin()
    return KnowledgeGraph(
        nodes=[
            Node(
                node_id=twin.twin_id,
                type="DIGITAL_TWIN",
                revision=twin.revision,
                input_hash=twin.semantic_hash(),
            ),
            Node(
                node_id="report.asset-summary",
                type="REPORT",
                revision=1,
            ),
        ],
        edges=[
            Edge(
                source="report.asset-summary",
                target=twin.twin_id,
                relation="DEPENDS_ON",
            )
        ],
    )


def test_asset_registry_integrates_with_existing_knowledge_graph():
    registry = _registry()
    graph = asset_registry.integrate_asset_registry_with_knowledge_graph(
        _graph_with_twin_and_downstream(),
        registry=registry,
        twin=_twin(),
        canonical_assets=_canonical_index(),
    )

    nodes = {node.node_id: node for node in graph.nodes}
    assert nodes[registry.registry_id].type == "ASSET_REGISTRY"
    assert nodes[registry.registry_id].revision == registry.revision
    assert nodes[registry.registry_id].input_hash == registry.semantic_hash()
    assert nodes["asset.pv"].type == "ASSET"
    assert nodes["asset.inv.1"].type == "ASSET"

    edges = {(edge.source, edge.target, edge.relation) for edge in graph.edges}
    assert (registry.registry_id, "asset.pv", "DEPENDS_ON") in edges
    assert (registry.registry_id, "asset.inv.1", "DEPENDS_ON") in edges
    assert (_twin().twin_id, registry.registry_id, "DEPENDS_ON") in edges


def test_canonical_asset_change_marks_registry_twin_and_downstream_stale():
    registry = _registry()
    graph = asset_registry.integrate_asset_registry_with_knowledge_graph(
        _graph_with_twin_and_downstream(),
        registry=registry,
        twin=_twin(),
        canonical_assets=_canonical_index(),
    )

    impact = graph.impact(["asset.inv.1"])
    assert registry.registry_id in impact["stale_results"]
    assert _twin().twin_id in impact["stale_results"]
    assert "report.asset-summary" in impact["stale_results"]

    original = {node.node_id: node for node in graph.nodes}
    assert original[registry.registry_id].stale is False
    assert original[_twin().twin_id].stale is False

    impacted = {node["node_id"]: node for node in impact["graph"]["nodes"]}
    assert impacted[registry.registry_id]["stale"] is True
    assert impacted[_twin().twin_id]["stale"] is True
    assert impacted["report.asset-summary"]["stale"] is True


def test_asset_registry_graph_trace_reaches_canonical_assets():
    registry = _registry()
    graph = asset_registry.integrate_asset_registry_with_knowledge_graph(
        _graph_with_twin_and_downstream(),
        registry=registry,
        twin=_twin(),
        canonical_assets=_canonical_index(),
    )

    registry_trace = graph.trace(registry.registry_id)
    assert registry.registry_id in registry_trace
    assert "asset.pv" in registry_trace
    assert "asset.dc" in registry_trace
    assert "asset.inv.1" in registry_trace
    assert "asset.fan.1" in registry_trace

    twin_trace = graph.trace(_twin().twin_id)
    assert registry.registry_id in twin_trace
    assert "asset.inv.1" in twin_trace


def test_asset_registry_graph_requires_existing_twin_node():
    with pytest.raises(ValueError, match="DIGITAL_TWIN_GRAPH_NODE_REQUIRED"):
        asset_registry.integrate_asset_registry_with_knowledge_graph(
            KnowledgeGraph(nodes=[], edges=[]),
            registry=_registry(),
            twin=_twin(),
            canonical_assets=_canonical_index(),
        )


def test_asset_registry_graph_rejects_registry_or_asset_conflicts():
    registry = _registry()
    twin = _twin()

    registry_conflict = KnowledgeGraph(
        nodes=[
            Node(
                node_id=twin.twin_id,
                type="DIGITAL_TWIN",
                revision=twin.revision,
                input_hash=twin.semantic_hash(),
            ),
            Node(
                node_id=registry.registry_id,
                type="ASSET_REGISTRY",
                revision=registry.revision,
                input_hash="0" * 64,
            ),
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="ASSET_REGISTRY_GRAPH_NODE_CONFLICT"):
        asset_registry.integrate_asset_registry_with_knowledge_graph(
            registry_conflict,
            registry=registry,
            twin=twin,
            canonical_assets=_canonical_index(),
        )

    asset_conflict = KnowledgeGraph(
        nodes=[
            Node(
                node_id=twin.twin_id,
                type="DIGITAL_TWIN",
                revision=twin.revision,
                input_hash=twin.semantic_hash(),
            ),
            Node(
                node_id="asset.inv.1",
                type="ASSET",
                revision=1,
                input_hash="0" * 64,
            ),
        ],
        edges=[],
    )
    with pytest.raises(ValueError, match="ASSET_REGISTRY_GRAPH_ASSET_HASH_MISMATCH"):
        asset_registry.integrate_asset_registry_with_knowledge_graph(
            asset_conflict,
            registry=registry,
            twin=twin,
            canonical_assets=_canonical_index(),
        )
