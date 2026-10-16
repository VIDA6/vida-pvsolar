from __future__ import annotations

from datetime import datetime, timezone

from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.lifecycle_records import ConstructionChangeRecord
from app.services.change_control import assess_construction_change


NOW = datetime(2026, 10, 6, 10, 30, tzinfo=timezone.utc)


def _graph() -> KnowledgeGraph:
    return KnowledgeGraph(
        nodes=[
            Node(node_id="module.spec.A", type="MODULE", revision=1, input_hash="a" * 64),
            Node(node_id="topology.pv", type="TOPOLOGY", revision=1, input_hash="b" * 64),
            Node(node_id="layout.pv", type="RESULT", revision=1, input_hash="c" * 64),
            Node(node_id="calc.dc_capacity", type="CALCULATION", revision=1, input_hash="d" * 64),
            Node(node_id="calc.stringing", type="CALCULATION", revision=1, input_hash="e" * 64),
            Node(node_id="calc.string_voltage", type="CALCULATION", revision=1, input_hash="f" * 64),
            Node(node_id="result.yield", type="SIMULATION", revision=1, input_hash="1" * 64),
            Node(node_id="boq.pv", type="RESULT", revision=1, input_hash="2" * 64),
            Node(node_id="cad.layout", type="CAD_DOCUMENT", revision=1, input_hash="3" * 64),
            Node(node_id="finance.project", type="FINANCIAL_MODEL", revision=1, input_hash="4" * 64),
            Node(node_id="report.engineering", type="REPORT", revision=1, input_hash="5" * 64),
            Node(node_id="civil.drainage", type="RESULT", revision=1, input_hash="6" * 64),
        ],
        edges=[
            Edge(source="topology.pv", target="module.spec.A", relation="DEPENDS_ON"),
            Edge(source="layout.pv", target="module.spec.A", relation="DEPENDS_ON"),
            Edge(source="calc.dc_capacity", target="module.spec.A", relation="DEPENDS_ON"),
            Edge(source="calc.stringing", target="topology.pv", relation="DEPENDS_ON"),
            Edge(source="calc.string_voltage", target="topology.pv", relation="DEPENDS_ON"),
            Edge(source="result.yield", target="topology.pv", relation="DEPENDS_ON"),
            Edge(source="boq.pv", target="topology.pv", relation="DEPENDS_ON"),
            Edge(source="cad.layout", target="layout.pv", relation="DEPENDS_ON"),
            Edge(source="cad.layout", target="topology.pv", relation="DEPENDS_ON"),
            Edge(source="finance.project", target="result.yield", relation="DEPENDS_ON"),
            Edge(source="finance.project", target="boq.pv", relation="DEPENDS_ON"),
            Edge(source="report.engineering", target="calc.dc_capacity", relation="DEPENDS_ON"),
            Edge(source="report.engineering", target="calc.stringing", relation="DEPENDS_ON"),
            Edge(source="report.engineering", target="calc.string_voltage", relation="DEPENDS_ON"),
            Edge(source="report.engineering", target="cad.layout", relation="DEPENDS_ON"),
            Edge(source="report.engineering", target="finance.project", relation="DEPENDS_ON"),
        ],
    )


def test_module_a_to_b_change_marks_only_real_downstream_artifacts_stale():
    graph = _graph()
    change = ConstructionChangeRecord(
        change_id="change.module.A-to-B",
        tenant_id="tenant.enterprise",
        project_id="project.enterprise",
        site_id="site.enterprise",
        description="Replace selected PV module model A with explicit model B.",
        from_revision_ids=["module.spec.A"],
        proposed_revision_ids=["module.spec.B"],
        reason="Approved design alternative under review.",
        affected_systems=["PV", "ELECTRICAL", "LAYOUT", "FINANCE", "REPORTING"],
        changed_artifact_ids=["module.spec.A"],
        status="PROPOSED",
    )

    reviewed, assessment = assess_construction_change(
        change,
        graph=graph,
        evidence_ids=["evidence.module.B.datasheet"],
        created_at=NOW,
    )

    assert reviewed.status == "IMPACT_REVIEWED"
    affected = {item.affected_id: item for item in assessment.affected}

    expected = {
        "topology.pv",
        "layout.pv",
        "calc.dc_capacity",
        "calc.stringing",
        "calc.string_voltage",
        "result.yield",
        "boq.pv",
        "cad.layout",
        "finance.project",
        "report.engineering",
    }
    assert set(affected) == expected
    assert "civil.drainage" not in affected

    assert affected["topology.pv"].required_action == "REGENERATE"
    assert affected["cad.layout"].required_action == "REGENERATE"
    assert affected["layout.pv"].required_action == "RECALCULATE"
    assert affected["calc.dc_capacity"].required_action == "RECALCULATE"
    assert affected["calc.stringing"].required_action == "RECALCULATE"
    assert affected["calc.string_voltage"].required_action == "RECALCULATE"
    assert affected["result.yield"].required_action == "RECALCULATE"
    assert affected["boq.pv"].required_action == "RECALCULATE"
    assert affected["finance.project"].required_action == "RECALCULATE"
    assert affected["report.engineering"].required_action == "REISSUE"

    impact = graph.impact(["module.spec.A"])
    assert impact["changed_inputs"] == ["module.spec.A"]
    assert set(impact["stale_results"]) == expected

    impacted = {row["node_id"]: row for row in impact["graph"]["nodes"]}
    assert impacted["module.spec.A"]["stale"] is True
    assert impacted["civil.drainage"]["stale"] is False
    assert all(impacted[node_id]["stale"] is True for node_id in expected)
