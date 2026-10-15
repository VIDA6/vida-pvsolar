from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.platform.graph import Edge, KnowledgeGraph, Node
from app.platform.lifecycle_records import ConstructionChangeRecord
from app.platform.professional import RequirementRecord
from app.services.change_control import assess_construction_change


NOW = datetime(2026, 10, 6, 11, 30, tzinfo=timezone.utc)
REQ_ID = "REQ-GRID-01"


def _requirement(*, source_revision: str, statement: str) -> RequirementRecord:
    return RequirementRecord(
        requirement_id=REQ_ID,
        source="Owner Grid Interconnection Requirement",
        source_revision=source_revision,
        requirement=statement,
        discipline="ELECTRICAL",
        priority="CRITICAL",
        verification_method="Calculation + drawing + test evidence",
        status="NOT_CHECKED",
    )


def _hash(requirement: RequirementRecord) -> str:
    payload = json.dumps(
        requirement.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _graph() -> KnowledgeGraph:
    before = _requirement(
        source_revision="A",
        statement="Point of interconnection shall operate within the explicitly supplied voltage limits.",
    )
    return KnowledgeGraph(
        nodes=[
            Node(node_id=REQ_ID, type="REQUIREMENT", revision=1, input_hash=_hash(before)),
            Node(node_id="trace.requirements.enterprise", type="REQUIREMENT_TRACEABILITY", revision=1, input_hash="1" * 64),
            Node(node_id="calc.grid-voltage", type="CALCULATION", revision=1, input_hash="2" * 64),
            Node(node_id="result.grid-compliance", type="RESULT", revision=1, input_hash="3" * 64),
            Node(node_id="test.grid-verification", type="TEST", revision=1, input_hash="4" * 64),
            Node(node_id="cad.grid-sld", type="CAD_DOCUMENT", revision=1, input_hash="5" * 64),
            Node(node_id="visual.grid-sld", type="VISUAL_ASSET", revision=1, input_hash="6" * 64),
            Node(node_id="report.grid-compliance", type="REPORT", revision=1, input_hash="7" * 64),
            Node(node_id="finance.project", type="FINANCIAL_MODEL", revision=1, input_hash="8" * 64),
            Node(node_id="civil.drainage", type="RESULT", revision=1, input_hash="9" * 64),
        ],
        edges=[
            Edge(source="trace.requirements.enterprise", target=REQ_ID, relation="DEPENDS_ON"),
            Edge(source="calc.grid-voltage", target=REQ_ID, relation="DEPENDS_ON"),
            Edge(source="test.grid-verification", target=REQ_ID, relation="DEPENDS_ON"),
            Edge(source="result.grid-compliance", target="calc.grid-voltage", relation="DEPENDS_ON"),
            Edge(source="result.grid-compliance", target="test.grid-verification", relation="DEPENDS_ON"),
            Edge(source="cad.grid-sld", target="result.grid-compliance", relation="DEPENDS_ON"),
            Edge(source="cad.grid-sld", target=REQ_ID, relation="DEPENDS_ON"),
            Edge(source="visual.grid-sld", target="cad.grid-sld", relation="DEPENDS_ON"),
            Edge(source="report.grid-compliance", target="trace.requirements.enterprise", relation="DEPENDS_ON"),
            Edge(source="report.grid-compliance", target="result.grid-compliance", relation="DEPENDS_ON"),
            Edge(source="report.grid-compliance", target="visual.grid-sld", relation="DEPENDS_ON"),
        ],
    )


def test_requirement_revision_marks_only_requirement_dependants_stale():
    before = _requirement(
        source_revision="A",
        statement="Point of interconnection shall operate within the explicitly supplied voltage limits.",
    )
    after = _requirement(
        source_revision="B",
        statement="Point of interconnection shall operate within the revised explicitly supplied voltage limits.",
    )

    assert before.requirement_id == after.requirement_id == REQ_ID
    assert before.source_revision == "A"
    assert after.source_revision == "B"
    assert _hash(before) != _hash(after)

    graph = _graph()
    change = ConstructionChangeRecord(
        change_id="change.req-grid-01.A-to-B",
        tenant_id="tenant.enterprise",
        project_id="project.enterprise",
        site_id="site.enterprise",
        description="Revise explicit grid interconnection requirement REQ-GRID-01.",
        from_revision_ids=["REQ-GRID-01:A"],
        proposed_revision_ids=["REQ-GRID-01:B"],
        reason="Owner-issued requirement revision.",
        affected_systems=["REQUIREMENTS", "ELECTRICAL", "CAD", "TESTING", "REPORTING"],
        changed_artifact_ids=[REQ_ID],
        status="PROPOSED",
    )

    reviewed, assessment = assess_construction_change(
        change,
        graph=graph,
        evidence_ids=["evidence.requirement.req-grid-01.rev-b"],
        created_at=NOW,
    )

    assert reviewed.status == "IMPACT_REVIEWED"
    affected = {item.affected_id: item for item in assessment.affected}

    expected = {
        "trace.requirements.enterprise",
        "calc.grid-voltage",
        "result.grid-compliance",
        "test.grid-verification",
        "cad.grid-sld",
        "visual.grid-sld",
        "report.grid-compliance",
    }
    assert set(affected) == expected

    assert "finance.project" not in affected
    assert "civil.drainage" not in affected

    assert affected["trace.requirements.enterprise"].required_action == "REVERIFY"
    assert affected["calc.grid-voltage"].required_action == "RECALCULATE"
    assert affected["result.grid-compliance"].required_action == "RECALCULATE"
    assert affected["test.grid-verification"].required_action == "REVERIFY"
    assert affected["cad.grid-sld"].required_action == "REGENERATE"
    assert affected["visual.grid-sld"].required_action == "REGENERATE"
    assert affected["report.grid-compliance"].required_action == "REISSUE"

    impact = graph.impact([REQ_ID])
    assert impact["changed_inputs"] == [REQ_ID]
    assert set(impact["stale_results"]) == expected

    impacted = {row["node_id"]: row for row in impact["graph"]["nodes"]}
    assert impacted[REQ_ID]["stale"] is True
    assert impacted["finance.project"]["stale"] is False
    assert impacted["civil.drainage"]["stale"] is False
    assert all(impacted[node_id]["stale"] is True for node_id in expected)
