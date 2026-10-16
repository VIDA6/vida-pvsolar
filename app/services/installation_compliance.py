
"""Fail-closed installation compliance evaluation engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.platform.installation_standards import (
    ComplianceStatus,
    InstallationComplianceReport,
    InstallationComplianceResult,
    InstallationEvidence,
    InstallationRule,
    InstallationStandard,
    RuleApproval,
    RuleType,
)


def _result(
    rule: InstallationRule,
    status: ComplianceStatus,
    reason: str,
    evidence_ids: list[str] | None = None,
    observed_value: Any = None,
) -> InstallationComplianceResult:
    return InstallationComplianceResult(
        rule_id=rule.rule_id,
        status=status,
        reason_code=reason,
        evidence_ids=evidence_ids or [],
        observed_value=observed_value,
        evaluated_at=datetime.now(timezone.utc),
    )


def evaluate_installation_rule(
    rule: InstallationRule,
    standard: InstallationStandard | None,
    jurisdiction: str,
    system_type: str,
    inputs: dict[str, Any],
    evidence: dict[str, InstallationEvidence],
) -> InstallationComplianceResult:

    if standard is None or standard.standard_id != rule.standard_id:
        return _result(rule, ComplianceStatus.BLOCKED, "STANDARD_NOT_FOUND")

    if not standard.source_verified or not standard.authorized_text_access:
        return _result(rule, ComplianceStatus.BLOCKED, "STANDARD_SOURCE_UNVERIFIED")

    if rule.approval != RuleApproval.APPROVED:
        return _result(rule, ComplianceStatus.BLOCKED, "RULE_NOT_APPROVED")

    # Unknown applicability must never silently become NOT_APPLICABLE.
    if not standard.jurisdictions or not rule.jurisdictions or not rule.system_types:
        return _result(rule, ComplianceStatus.BLOCKED, "APPLICABILITY_UNVERIFIED")

    if jurisdiction not in standard.jurisdictions:
        return _result(rule, ComplianceStatus.BLOCKED, "STANDARD_JURISDICTION_UNSUPPORTED")

    if jurisdiction not in rule.jurisdictions or system_type not in rule.system_types:
        return _result(rule, ComplianceStatus.NOT_APPLICABLE, "RULE_OUTSIDE_SCOPE")

    missing_inputs = [
        key for key in rule.required_inputs
        if key not in inputs or inputs[key] is None
    ]
    if missing_inputs:
        return _result(rule, ComplianceStatus.BLOCKED, "REQUIRED_INPUT_MISSING")

    evidence_ids = []
    for evidence_id in rule.required_evidence_ids:
        item = evidence.get(evidence_id)
        if item is None or item.evidence_id != evidence_id or not item.verified:
            return _result(rule, ComplianceStatus.BLOCKED, "EVIDENCE_UNVERIFIED")
        evidence_ids.append(evidence_id)

    if rule.rule_type == RuleType.DOCUMENT:
        if not rule.required_evidence_ids:
            return _result(rule, ComplianceStatus.BLOCKED, "DOCUMENT_EVIDENCE_NOT_CONFIGURED")
        return _result(rule, ComplianceStatus.PASS, "DOCUMENT_EVIDENCE_VERIFIED", evidence_ids)

    if rule.rule_type == RuleType.INSPECTION:
        if not rule.required_evidence_ids:
            return _result(rule, ComplianceStatus.BLOCKED, "INSPECTION_EVIDENCE_NOT_CONFIGURED")
        return _result(rule, ComplianceStatus.BLOCKED, "INSPECTION_REQUIRES_APPROVED_VERDICT", evidence_ids)

    if rule.rule_type == RuleType.BOOLEAN:
        if len(rule.required_inputs) != 1:
            return _result(rule, ComplianceStatus.BLOCKED, "BOOLEAN_INPUT_CONFIGURATION_INVALID")
        value = inputs[rule.required_inputs[0]]
        if type(value) is not bool:
            return _result(rule, ComplianceStatus.BLOCKED, "BOOLEAN_INPUT_INVALID")
        return _result(
            rule,
            ComplianceStatus.PASS if value else ComplianceStatus.FAIL,
            "BOOLEAN_CHECK_COMPLETE",
            evidence_ids,
            value,
        )

    if rule.rule_type == RuleType.NUMERIC:
        # Numeric checks require an independently validated evaluator.
        # Do not invent thresholds from unverified standards.
        return _result(rule, ComplianceStatus.BLOCKED, "NUMERIC_EVALUATOR_NOT_CONNECTED")

    return _result(rule, ComplianceStatus.BLOCKED, "UNSUPPORTED_RULE_TYPE")


def evaluate_installation(
    project_id: str,
    jurisdiction: str,
    system_type: str,
    rules: list[InstallationRule],
    standards: dict[str, InstallationStandard],
    inputs: dict[str, Any],
    evidence: dict[str, InstallationEvidence],
) -> InstallationComplianceReport:

    seen = set()
    results = []

    for rule in rules:
        if rule.rule_id in seen:
            raise ValueError("DUPLICATE_INSTALLATION_RULE_ID")
        seen.add(rule.rule_id)

        results.append(
            evaluate_installation_rule(
                rule=rule,
                standard=standards.get(rule.standard_id),
                jurisdiction=jurisdiction,
                system_type=system_type,
                inputs=inputs,
                evidence=evidence,
            )
        )

    statuses = {result.status for result in results}

    if not results:
        overall = ComplianceStatus.NOT_CHECKED
    elif ComplianceStatus.BLOCKED in statuses:
        overall = ComplianceStatus.BLOCKED
    elif ComplianceStatus.FAIL in statuses:
        overall = ComplianceStatus.FAIL
    elif ComplianceStatus.WARNING in statuses:
        overall = ComplianceStatus.WARNING
    elif ComplianceStatus.NOT_CHECKED in statuses:
        overall = ComplianceStatus.NOT_CHECKED
    elif all(status == ComplianceStatus.NOT_APPLICABLE for status in statuses):
        overall = ComplianceStatus.NOT_APPLICABLE
    else:
        overall = ComplianceStatus.PASS

    return InstallationComplianceReport(
        project_id=project_id,
        jurisdiction=jurisdiction,
        system_type=system_type,
        results=results,
        overall_status=overall,
        formal_certification=False,
    )
