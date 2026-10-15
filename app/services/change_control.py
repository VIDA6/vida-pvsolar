"""Controlled construction-change workflow over canonical lifecycle records and KnowledgeGraph."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from ..platform.change_control import ChangeImpactAssessment, ChangeImpactItem, RequiredAction
from ..platform.graph import KnowledgeGraph
from ..platform.lifecycle_records import ConstructionChangeRecord


_ACTION_BY_NODE_TYPE = {
    "CALCULATION": "RECALCULATE",
    "RESULT": "RECALCULATE",
    "SIMULATION": "RECALCULATE",
    "FINANCIAL_MODEL": "RECALCULATE",
    "TOPOLOGY": "REGENERATE",
    "CAD_DOCUMENT": "REGENERATE",
    "VISUAL_ASSET": "REGENERATE",
    "DRAWING": "REGENERATE",
    "REPORT": "REISSUE",
    "COMMISSIONING": "RECOMMISSION",
    "TEST": "REVERIFY",
    "REQUIREMENT": "REVERIFY",
    "REQUIREMENT_TRACEABILITY": "REVERIFY",
    "DIGITAL_TWIN": "REVERIFY",
    "ASSET_REGISTRY": "REVERIFY",
}


def required_action_for_node_type(node_type: str) -> RequiredAction:
    """Return the existing canonical change-control action for a node type."""
    return _ACTION_BY_NODE_TYPE.get(node_type, "REVIEW")


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def _require_enterprise_context(change: ConstructionChangeRecord) -> None:
    if not change.tenant_id:
        raise ValueError("CHANGE_TENANT_CONTEXT_REQUIRED")
    if not change.project_id:
        raise ValueError("CHANGE_PROJECT_CONTEXT_REQUIRED")
    if not change.site_id:
        raise ValueError("CHANGE_SITE_CONTEXT_REQUIRED")
    if not change.changed_artifact_ids:
        raise ValueError("CHANGE_CHANGED_ARTIFACTS_REQUIRED")


def assess_construction_change(
    change: ConstructionChangeRecord,
    *,
    graph: KnowledgeGraph,
    evidence_ids: list[str],
    created_at: datetime | None = None,
) -> tuple[ConstructionChangeRecord, ChangeImpactAssessment]:
    """Assess a proposed change using the existing KnowledgeGraph.

    The graph is not mutated. Human approval is not inferred.
    """
    _require_enterprise_context(change)
    if change.status != "PROPOSED":
        raise ValueError("ONLY_PROPOSED_CHANGE_CAN_BE_IMPACT_REVIEWED")
    if not evidence_ids:
        raise ValueError("CHANGE_IMPACT_EVIDENCE_REQUIRED")

    node_by_id = {node.node_id: node for node in graph.nodes}
    unknown = sorted(set(change.changed_artifact_ids) - set(node_by_id))
    if unknown:
        raise ValueError(f"UNKNOWN_CHANGED_ARTIFACTS:{unknown}")

    impact = graph.impact(change.changed_artifact_ids)
    direct = set(impact["direct_dependencies"])
    transitive = set(impact["transitive_dependencies"])
    affected_ids = sorted(direct | transitive)

    affected = []
    for affected_id in affected_ids:
        node = node_by_id[affected_id]
        affected.append(
            ChangeImpactItem(
                affected_id=affected_id,
                node_type=node.type,
                impact="DIRECT" if affected_id in direct else "TRANSITIVE",
                required_action=required_action_for_node_type(node.type),
                previous_hash=node.input_hash,
            )
        )

    timestamp = created_at or datetime.now(timezone.utc)
    assessment = ChangeImpactAssessment(
        assessment_id=_stable_id(
            "change-impact",
            change.tenant_id,
            change.project_id,
            change.change_id,
            *sorted(change.changed_artifact_ids),
            *affected_ids,
        ),
        tenant_id=change.tenant_id,
        project_id=change.project_id,
        site_id=change.site_id,
        change_id=change.change_id,
        changed_artifact_ids=sorted(change.changed_artifact_ids),
        affected=affected,
        evidence_ids=sorted(set(evidence_ids)),
        created_at=timestamp,
    )

    reviewed = ConstructionChangeRecord.model_validate(
        {
            **change.model_dump(mode="python"),
            "status": "IMPACT_REVIEWED",
            "impact_assessment_id": assessment.assessment_id,
            "impact_analysis_evidence_ids": assessment.evidence_ids,
        }
    )
    return reviewed, assessment


def approve_construction_change(
    change: ConstructionChangeRecord,
    *,
    approval_evidence_ids: list[str],
) -> ConstructionChangeRecord:
    if change.status != "IMPACT_REVIEWED":
        raise ValueError("ONLY_IMPACT_REVIEWED_CHANGE_CAN_BE_APPROVED")
    if not approval_evidence_ids:
        raise ValueError("CHANGE_HUMAN_APPROVAL_EVIDENCE_REQUIRED")
    return ConstructionChangeRecord.model_validate(
        {
            **change.model_dump(mode="python"),
            "status": "APPROVED",
            "approval_evidence_ids": sorted(set(approval_evidence_ids)),
        }
    )


def reject_construction_change(
    change: ConstructionChangeRecord,
) -> ConstructionChangeRecord:
    if change.status not in {"PROPOSED", "IMPACT_REVIEWED"}:
        raise ValueError("CHANGE_CANNOT_BE_REJECTED_FROM_CURRENT_STATE")
    return ConstructionChangeRecord.model_validate(
        {
            **change.model_dump(mode="python"),
            "status": "REJECTED",
        }
    )


def apply_construction_change(
    change: ConstructionChangeRecord,
    *,
    application_evidence_ids: list[str],
) -> ConstructionChangeRecord:
    if change.status != "APPROVED":
        raise ValueError("ONLY_APPROVED_CHANGE_CAN_BE_APPLIED")
    if not application_evidence_ids:
        raise ValueError("CHANGE_APPLICATION_EVIDENCE_REQUIRED")
    return ConstructionChangeRecord.model_validate(
        {
            **change.model_dump(mode="python"),
            "status": "APPLIED",
            "application_evidence_ids": sorted(set(application_evidence_ids)),
        }
    )
