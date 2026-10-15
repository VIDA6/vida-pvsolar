"""Independent engineering-result verification over canonical Vida result payloads."""
from __future__ import annotations

import hashlib
from numbers import Real
from typing import Any

from ..auth import Principal

from ..platform.engineering_verification import (
    EngineeringVerificationRecord,
    EngineeringVerificationRequest,
    EngineeringVerificationRule,
    EngineeringVerificationRuleResult,
    VerificationCoverage,
)
from ..platform.graph import Edge, KnowledgeGraph, Node
from ..platform.professional import VerificationRecord
from .enterprise_security import authorize_enterprise_record

from ..platform.reproducibility import (
    ValidationEvidenceReference,
    sha256_structured,
)


_CHECKED_STATUSES = {"PASS", "FAIL", "WARNING"}


def _stable_verification_id(request: EngineeringVerificationRequest) -> str:
    raw = "|".join(
        (
            request.target.tenant_id,
            request.target.project_id,
            request.target.study_id,
            request.target.result_id,
            str(request.target.revision),
            request.target.payload_hash,
            request.verifier_id,
            request.verifier_version,
        )
    ).encode("utf-8")
    return f"engineering-verification.{hashlib.sha256(raw).hexdigest()[:24]}"


def _resolve_value(payload: dict[str, Any], path: list[str]) -> Any:
    current: Any = payload
    for part in path:
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _base_rule_fields(rule: EngineeringVerificationRule) -> dict[str, Any]:
    return {
        "rule_id": rule.rule_id,
        "calculation_id": rule.calculation_id,
        "independent_value": rule.independent_value,
        "tolerance": rule.tolerance,
        "warning_tolerance": rule.warning_tolerance,
        "critical": rule.critical,
        "required": rule.required,
        "applicable": rule.applicable,
    }


def _blocked_rule(
    rule: EngineeringVerificationRule,
    *,
    reason_code: str,
) -> EngineeringVerificationRuleResult:
    return EngineeringVerificationRuleResult(
        **_base_rule_fields(rule),
        status="BLOCKED",
        evidence_ids=[],
        reason_code=reason_code,
    )


def _not_applicable_rule(
    rule: EngineeringVerificationRule,
) -> EngineeringVerificationRuleResult:
    return EngineeringVerificationRuleResult(
        **_base_rule_fields(rule),
        status="NOT_APPLICABLE",
        evidence_ids=[],
        reason_code="RULE_NOT_APPLICABLE",
    )


def _verify_rule(
    request: EngineeringVerificationRequest,
    rule: EngineeringVerificationRule,
) -> EngineeringVerificationRuleResult:
    if not rule.applicable:
        return _not_applicable_rule(rule)

    available_evidence = set(request.target.evidence_ids)
    missing_evidence = [
        evidence_id
        for evidence_id in rule.required_evidence_ids
        if evidence_id not in available_evidence
    ]
    if missing_evidence:
        return _blocked_rule(
            rule,
            reason_code="MISSING_REQUIRED_EVIDENCE",
        )

    value = _resolve_value(request.target.payload, rule.value_path)
    if value is None or isinstance(value, bool) or not isinstance(value, Real):
        return EngineeringVerificationRuleResult(
            **_base_rule_fields(rule),
            status="NOT_CHECKED",
            evidence_ids=sorted(rule.required_evidence_ids),
            reason_code="VALUE_NOT_AVAILABLE",
        )

    primary = float(value)
    absolute_error = abs(primary - rule.independent_value)
    if absolute_error <= rule.tolerance:
        status = "PASS"
    elif (
        rule.warning_tolerance is not None
        and absolute_error <= rule.warning_tolerance
    ):
        status = "WARNING"
    else:
        status = "FAIL"

    return EngineeringVerificationRuleResult(
        **_base_rule_fields(rule),
        status=status,
        primary_value=primary,
        absolute_error=absolute_error,
        evidence_ids=sorted(rule.required_evidence_ids),
    )


def _coverage(
    rule_results: list[EngineeringVerificationRuleResult],
) -> VerificationCoverage:
    applicable = [item for item in rule_results if item.applicable]
    required = [item for item in applicable if item.required]
    checked = [item for item in required if item.status in _CHECKED_STATUSES]
    not_checked = [item for item in required if item.status == "NOT_CHECKED"]
    blocked = [item for item in required if item.status == "BLOCKED"]

    coverage_fraction = (
        len(checked) / len(required)
        if required
        else None
    )
    return VerificationCoverage(
        total_rule_count=len(rule_results),
        applicable_rule_count=len(applicable),
        not_applicable_rule_count=len(rule_results) - len(applicable),
        required_rule_count=len(required),
        checked_rule_count=len(checked),
        not_checked_rule_count=len(not_checked),
        blocked_rule_count=len(blocked),
        coverage_fraction=coverage_fraction,
    )


def _aggregate_status(
    rule_results: list[EngineeringVerificationRuleResult],
) -> str:
    applicable = [item for item in rule_results if item.applicable]
    if not applicable:
        return "NOT_APPLICABLE"

    statuses = {item.status for item in applicable}
    if "BLOCKED" in statuses:
        return "BLOCKED"
    if "FAIL" in statuses:
        return "FAIL"
    if any(item.required and item.status == "NOT_CHECKED" for item in applicable):
        return "NOT_CHECKED"
    if "WARNING" in statuses:
        return "WARNING"
    return "PASS"


def verify_engineering_result(
    request: EngineeringVerificationRequest,
) -> EngineeringVerificationRecord:
    target = request.target

    if sha256_structured(target.payload) != target.payload_hash:
        raise ValueError("VERIFICATION_SOURCE_HASH_MISMATCH")

    if request.verifier_id == target.source_engine_id:
        raise ValueError("VERIFIER_MUST_BE_INDEPENDENT")

    if request.current_source_revision != target.revision:
        rule_results = [
            (
                _blocked_rule(rule, reason_code="STALE_SOURCE_REVISION")
                if rule.applicable
                else _not_applicable_rule(rule)
            )
            for rule in request.rules
        ]
        return EngineeringVerificationRecord(
            verification_id=_stable_verification_id(request),
            tenant_id=target.tenant_id,
            project_id=target.project_id,
            study_id=target.study_id,
            result_id=target.result_id,
            subject_type=target.subject_type,
            source_revision=target.revision,
            source_hash=target.payload_hash,
            source_engine_id=target.source_engine_id,
            verifier_id=request.verifier_id,
            verifier_version=request.verifier_version,
            status="BLOCKED" if any(item.applicable for item in rule_results) else "NOT_APPLICABLE",
            reason_codes=["STALE_SOURCE_REVISION"],
            rule_results=rule_results,
            coverage=_coverage(rule_results),
            verified_at=request.verified_at,
        )

    rule_results = [_verify_rule(request, rule) for rule in request.rules]
    reason_codes = sorted(
        {
            item.reason_code
            for item in rule_results
            if item.reason_code is not None
        }
    )

    return EngineeringVerificationRecord(
        verification_id=_stable_verification_id(request),
        tenant_id=target.tenant_id,
        project_id=target.project_id,
        study_id=target.study_id,
        result_id=target.result_id,
        subject_type=target.subject_type,
        source_revision=target.revision,
        source_hash=target.payload_hash,
        source_engine_id=target.source_engine_id,
        verifier_id=request.verifier_id,
        verifier_version=request.verifier_version,
        status=_aggregate_status(rule_results),
        reason_codes=reason_codes,
        rule_results=rule_results,
        coverage=_coverage(rule_results),
        verified_at=request.verified_at,
    )


_PROFESSIONAL_STATUS_BY_WAVE2 = {
    "PASS": "VERIFIED",
    "FAIL": "VERIFICATION_FAILED",
    "WARNING": "VERIFICATION_WARNING",
    "NOT_CHECKED": "NOT_VERIFIED",
    "BLOCKED": "NOT_VERIFIED",
    "NOT_APPLICABLE": "NOT_VERIFIED",
}


def to_professional_verification_records(
    verification: EngineeringVerificationRecord,
) -> list[VerificationRecord]:
    """Project Wave 2 normalized rule results into the existing leaf contract.

    The canonical Wave 2 envelope remains the owner of BLOCKED/NOT_APPLICABLE
    semantics and coverage. The professional leaf model is reused rather than
    duplicated.
    """
    rows: list[VerificationRecord] = []
    for item in sorted(verification.rule_results, key=lambda row: row.rule_id):
        rows.append(
            VerificationRecord(
                verification_id=(
                    f"{verification.verification_id}:{item.rule_id}"
                ),
                calculation_id=item.calculation_id,
                method=(
                    "wave2_independent_engineering_verification_v1;"
                    f"verifier={verification.verifier_id};"
                    f"verifier_version={verification.verifier_version};"
                    f"rule={item.rule_id}"
                ),
                primary_value=item.primary_value,
                independent_value=item.independent_value,
                tolerance=item.tolerance,
                status=_PROFESSIONAL_STATUS_BY_WAVE2[item.status],
                evidence_ids=sorted(item.evidence_ids),
                critical=item.critical,
            )
        )
    return rows


def verification_validation_evidence(
    verification: EngineeringVerificationRecord,
) -> ValidationEvidenceReference:
    """Reference an independent verification envelope from StudyManifest."""
    return ValidationEvidenceReference(
        evidence_id=verification.verification_id,
        kind="INDEPENDENT_VERIFICATION",
        reference=(
            f"verification:{verification.verification_id};"
            f"result:{verification.result_id};"
            f"revision:{verification.source_revision};"
            f"source_hash:{verification.source_hash};"
            f"verifier:{verification.verifier_id}@{verification.verifier_version}"
        ),
    )


def integrate_verification_with_knowledge_graph(
    graph: KnowledgeGraph,
    *,
    verification: EngineeringVerificationRecord,
) -> KnowledgeGraph:
    """Attach verification to the existing canonical KnowledgeGraph.

    Dependency direction is QA_CHECK -> RESULT so a changed result makes the
    verification stale through the existing graph impact mechanism.
    """
    existing_nodes = {node.node_id: node for node in graph.nodes}
    source = existing_nodes.get(verification.result_id)
    if source is None:
        raise ValueError("VERIFICATION_SOURCE_GRAPH_NODE_REQUIRED")
    if source.type != verification.subject_type:
        raise ValueError("VERIFICATION_SOURCE_GRAPH_NODE_TYPE_MISMATCH")
    if source.revision != verification.source_revision:
        raise ValueError("VERIFICATION_SOURCE_GRAPH_MISMATCH")
    if (
        source.input_hash is not None
        and source.input_hash != verification.source_hash
    ):
        raise ValueError("VERIFICATION_SOURCE_GRAPH_MISMATCH")

    verification_node = Node(
        node_id=verification.verification_id,
        type="QA_CHECK",
        revision=verification.source_revision,
        input_hash=verification.semantic_hash(),
    )

    existing_verification = existing_nodes.get(verification.verification_id)
    new_nodes = list(graph.nodes)
    if existing_verification is not None:
        if (
            existing_verification.type != "QA_CHECK"
            or existing_verification.revision != verification_node.revision
            or existing_verification.input_hash != verification_node.input_hash
        ):
            raise ValueError("VERIFICATION_GRAPH_NODE_CONFLICT")
    else:
        new_nodes.append(verification_node)

    edge_keys = {
        (edge.source, edge.target, edge.relation)
        for edge in graph.edges
    }
    new_edges = list(graph.edges)

    dependency_key = (
        verification.verification_id,
        verification.result_id,
        "DEPENDS_ON",
    )
    if dependency_key not in edge_keys:
        new_edges.append(
            Edge(
                source=verification.verification_id,
                target=verification.result_id,
                relation="DEPENDS_ON",
            )
        )
        edge_keys.add(dependency_key)

    validation_key = (
        verification.result_id,
        verification.verification_id,
        "VALIDATED_BY",
    )
    if validation_key not in edge_keys:
        new_edges.append(
            Edge(
                source=verification.result_id,
                target=verification.verification_id,
                relation="VALIDATED_BY",
            )
        )

    return KnowledgeGraph(nodes=new_nodes, edges=new_edges)


def authorize_verification_record(
    principal: Principal,
    verification: EngineeringVerificationRecord,
) -> None:
    """Authorize access to one verification record using the shared enterprise boundary."""
    authorize_enterprise_record(
        principal,
        record=verification,
    )


def verify_engineering_result_authorized(
    principal: Principal,
    request: EngineeringVerificationRequest,
) -> EngineeringVerificationRecord:
    """Authorize tenant/project scope before executing deterministic verification."""
    authorize_enterprise_record(
        principal,
        record=request.target,
    )
    return verify_engineering_result(request)
