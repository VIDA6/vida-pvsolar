from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.lifecycle_records import AssetRegisterItem, ConstructionChangeRecord
from app.services.change_control import assess_construction_change


NOW = datetime(2026, 10, 6, 11, 0, tzinfo=timezone.utc)


def _asset(model_id: str) -> AssetRegisterItem:
    return AssetRegisterItem(
        asset_id="INV-03",
        tag="INV-03",
        asset_type="INVERTER",
        equipment_model_id=model_id,
        datasheet_revision="A" if model_id == "INV-MODEL-A" else "B",
        baseline_id="baseline.enterprise.r1",
        location="PV Field A",
        status="DESIGN",
    )


def _hash(asset: AssetRegisterItem) -> str:
    payload = json.dumps(
        asset.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _graph() -> KnowledgeGraph:
    before = _asset("INV-MODEL-A")
    return KnowledgeGraph(
        nodes=[
            Node(node_id="INV-03", type="ASSET", revision=1, input_hash=_hash(before)),
            Node(node_id="asset-registry.enterprise", type="ASSET_REGISTRY", revision=1, input_hash="1" * 64),
            Node(node_id="digital-twin.enterprise", type="DIGITAL_TWIN", revision=1, input_hash="2" * 64),
            Node(node_id="topology.pv-bess", type="TOPOLOGY", revision=1, input_hash="3" * 64),
            Node(node_id="calc.inverter_loading", type="CALCULATION", revision=1, input_hash="4" * 64),
            Node(node_id="result.yield", type="SIMULATION", revision=1, input_hash="5" * 64),
            Node(node_id="boq.enterprise", type="RESULT", revision=1, input_hash="6" * 64),
            Node(node_id="cad.sld", type="CAD_DOCUMENT", revision=1, input_hash="7" * 64),
            Node(node_id="visual.sld", type="VISUAL_ASSET", revision=1, input_hash="8" * 64),
            Node(node_id="finance.enterprise", type="FINANCIAL_MODEL", revision=1, input_hash="9" * 64),
            Node(node_id="report.enterprise", type="REPORT", revision=1, input_hash="a" * 64),
            Node(node_id="civil.drainage", type="RESULT", revision=1, input_hash="b" * 64),
        ],
        edges=[
            Edge(source="asset-registry.enterprise", target="INV-03", relation="DEPENDS_ON"),
            Edge(source="digital-twin.enterprise", target="asset-registry.enterprise", relation="DEPENDS_ON"),
            Edge(source="topology.pv-bess", target="INV-03", relation="DEPENDS_ON"),
            Edge(source="calc.inverter_loading", target="topology.pv-bess", relation="DEPENDS_ON"),
            Edge(source="result.yield", target="topology.pv-bess", relation="DEPENDS_ON"),
            Edge(source="boq.enterprise", target="topology.pv-bess", relation="DEPENDS_ON"),
            Edge(source="cad.sld", target="INV-03", relation="DEPENDS_ON"),
            Edge(source="cad.sld", target="topology.pv-bess", relation="DEPENDS_ON"),
            Edge(source="visual.sld", target="cad.sld", relation="DEPENDS_ON"),
            Edge(source="finance.enterprise", target="result.yield", relation="DEPENDS_ON"),
            Edge(source="finance.enterprise", target="boq.enterprise", relation="DEPENDS_ON"),
            Edge(source="report.enterprise", target="digital-twin.enterprise", relation="DEPENDS_ON"),
            Edge(source="report.enterprise", target="calc.inverter_loading", relation="DEPENDS_ON"),
            Edge(source="report.enterprise", target="cad.sld", relation="DEPENDS_ON"),
            Edge(source="report.enterprise", target="visual.sld", relation="DEPENDS_ON"),
            Edge(source="report.enterprise", target="finance.enterprise", relation="DEPENDS_ON"),
        ],
    )


def test_inv03_model_change_preserves_asset_identity_and_stales_only_dependants():
    before = _asset("INV-MODEL-A")
    after = _asset("INV-MODEL-B")

    # Stable installed/logical asset identity, changed model revision/content.
    assert before.asset_id == after.asset_id == "INV-03"
    assert before.tag == after.tag == "INV-03"
    assert before.equipment_model_id == "INV-MODEL-A"
    assert after.equipment_model_id == "INV-MODEL-B"
    assert _hash(before) != _hash(after)

    graph = _graph()
    change = ConstructionChangeRecord(
        change_id="change.inv03.model-A-to-B",
        tenant_id="tenant.enterprise",
        project_id="project.enterprise",
        site_id="site.enterprise",
        description="Change inverter model for existing canonical asset INV-03.",
        from_revision_ids=["INV-MODEL-A"],
        proposed_revision_ids=["INV-MODEL-B"],
        reason="Approved alternative model under engineering review.",
        affected_systems=["ASSETS", "ELECTRICAL", "PV", "FINANCE", "CAD", "REPORTING"],
        changed_artifact_ids=["INV-03"],
        status="PROPOSED",
    )

    reviewed, assessment = assess_construction_change(
        change,
        graph=graph,
        evidence_ids=["evidence.inv-model-b.datasheet"],
        created_at=NOW,
    )

    assert reviewed.status == "IMPACT_REVIEWED"
    affected = {item.affected_id: item for item in assessment.affected}

    expected = {
        "asset-registry.enterprise",
        "digital-twin.enterprise",
        "topology.pv-bess",
        "calc.inverter_loading",
        "result.yield",
        "boq.enterprise",
        "cad.sld",
        "visual.sld",
        "finance.enterprise",
        "report.enterprise",
    }
    assert set(affected) == expected
    assert "civil.drainage" not in affected

    assert affected["asset-registry.enterprise"].required_action == "REVERIFY"
    assert affected["digital-twin.enterprise"].required_action == "REVERIFY"
    assert affected["topology.pv-bess"].required_action == "REGENERATE"
    assert affected["calc.inverter_loading"].required_action == "RECALCULATE"
    assert affected["result.yield"].required_action == "RECALCULATE"
    assert affected["boq.enterprise"].required_action == "RECALCULATE"
    assert affected["cad.sld"].required_action == "REGENERATE"
    assert affected["visual.sld"].required_action == "REGENERATE"
    assert affected["finance.enterprise"].required_action == "RECALCULATE"
    assert affected["report.enterprise"].required_action == "REISSUE"

    impact = graph.impact(["INV-03"])
    assert set(impact["stale_results"]) == expected
    impacted = {row["node_id"]: row for row in impact["graph"]["nodes"]}
    assert impacted["INV-03"]["stale"] is True
    assert impacted["civil.drainage"]["stale"] is False
    assert all(impacted[node_id]["stale"] is True for node_id in expected)
