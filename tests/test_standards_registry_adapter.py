from pathlib import Path

import pytest

from app.platform.standards_registry import load_standards_registry
from app.platform.installation_standards import (
    ComplianceStatus,
    InstallationRule,
    RuleApproval,
    RuleType,
)
from app.services.standards_registry_adapter import (
    registry_to_installation_standards,
    source_to_installation_standard,
)
from app.services.installation_compliance import evaluate_installation


SOURCE_PATH = (
    Path(__file__).resolve().parents[1]
    / "artifacts/installation_standards/source_discovery/source_register.json"
)


@pytest.fixture
def adapted_standards():
    registry = load_standards_registry(SOURCE_PATH)
    return registry_to_installation_standards(registry)


def test_all_nine_sources_adapted(adapted_standards):
    assert len(adapted_standards) == 9


def test_no_source_is_promoted_to_verified(adapted_standards):
    assert all(
        not standard.source_verified
        and not standard.authorized_text_access
        and not standard.jurisdictions
        and standard.edition == "UNVERIFIED"
        for standard in adapted_standards.values()
    )


@pytest.mark.parametrize("source_index", range(9))
def test_each_source_blocks_compliance(adapted_standards, source_index):
    standard = list(adapted_standards.values())[source_index]

    rule = InstallationRule(
        rule_id=f"ADAPTER-TEST-{source_index}",
        standard_id=standard.standard_id,
        standard_clause="SYNTHETIC",
        description="Synthetic adapter security test",
        rule_type=RuleType.BOOLEAN,
        approval=RuleApproval.APPROVED,
        jurisdictions=["TEST"],
        system_types=["ON_GRID"],
        required_inputs=["check_ok"],
    )

    report = evaluate_installation(
        project_id="ADAPTER-TEST-PROJECT",
        jurisdiction="TEST",
        system_type="ON_GRID",
        rules=[rule],
        standards=adapted_standards,
        inputs={"check_ok": True},
        evidence={},
    )

    assert report.overall_status == ComplianceStatus.BLOCKED
    assert report.results[0].status == ComplianceStatus.BLOCKED
    assert report.formal_certification is False


def test_unknown_standard_cannot_pass(adapted_standards):
    rule = InstallationRule(
        rule_id="UNKNOWN-STANDARD-TEST",
        standard_id="UNKNOWN-STANDARD",
        standard_clause="SYNTHETIC",
        description="Unknown standard rejection",
        rule_type=RuleType.BOOLEAN,
        approval=RuleApproval.APPROVED,
        jurisdictions=["TEST"],
        system_types=["ON_GRID"],
        required_inputs=["check_ok"],
    )

    report = evaluate_installation(
        project_id="ADAPTER-TEST-PROJECT",
        jurisdiction="TEST",
        system_type="ON_GRID",
        rules=[rule],
        standards=adapted_standards,
        inputs={"check_ok": True},
        evidence={},
    )

    assert report.overall_status == ComplianceStatus.BLOCKED
    assert report.results[0].reason_code == "STANDARD_NOT_FOUND"
