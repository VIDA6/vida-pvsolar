
"""Integration tests for standards registry and installation compliance."""

from pathlib import Path

import pytest

from app.platform.installation_standards import (
    ComplianceStatus,
    InstallationRule,
    InstallationStandard,
    RuleApproval,
    RuleType,
)
from app.platform.standards_registry import load_standards_registry
from app.services.installation_compliance import evaluate_installation_rule


SOURCE_REGISTER = (
    Path(__file__).resolve().parents[1]
    / "artifacts"
    / "installation_standards"
    / "source_discovery"
    / "source_register.json"
)


@pytest.fixture
def registry():
    return load_standards_registry(SOURCE_REGISTER)


def test_all_discovered_sources_are_reference_only(registry):
    assert len(registry.sources) == 9
    assert all(
        source.registry_status == "REFERENCE_ONLY"
        and source.engineering_approved is False
        for source in registry.sources
    )


@pytest.mark.parametrize("source_index", range(9))
def test_reference_sources_cannot_pass_compliance(registry, source_index):
    source = registry.sources[source_index]

    standard = InstallationStandard(
        standard_id=source.identifier,
        identifier=source.identifier,
        title=source.title,
        publisher=source.publisher,
        edition="UNVERIFIED",
        official_url=str(source.official_url),
        jurisdictions=["TEST"],
        source_verified=False,
        authorized_text_access=False,
    )

    rule = InstallationRule(
        rule_id=f"TEST-RULE-{source_index}",
        standard_id=standard.standard_id,
        standard_clause="SYNTHETIC",
        description="Synthetic security-gate test",
        rule_type=RuleType.BOOLEAN,
        approval=RuleApproval.DRAFT,
        jurisdictions=["TEST"],
        system_types=["ON_GRID"],
        required_inputs=["check_ok"],
    )

    result = evaluate_installation_rule(
        rule=rule,
        standard=standard,
        jurisdiction="TEST",
        system_type="ON_GRID",
        inputs={"check_ok": True},
        evidence={},
    )

    assert result.status == ComplianceStatus.BLOCKED
    assert result.status != ComplianceStatus.PASS


def test_registry_does_not_claim_engineering_approval(registry):
    for source in registry.sources:
        assert source.engineering_approved is False
