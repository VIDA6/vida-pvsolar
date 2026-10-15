
from datetime import datetime, timezone

import pytest

from app.platform.installation_standards import (
    ComplianceStatus,
    InstallationEvidence,
    InstallationRule,
    InstallationStandard,
    RuleApproval,
    RuleType,
)
from app.services.installation_compliance import (
    evaluate_installation,
    evaluate_installation_rule,
)


def make_standard(**overrides):
    data = dict(
        standard_id="TEST-001",
        identifier="TEST-001",
        title="Synthetic Test Standard",
        publisher="Test Publisher",
        edition="1",
        official_url="https://example.com/test",
        jurisdictions=["TEST-JURISDICTION"],
        source_verified=True,
        authorized_text_access=True,
    )
    data.update(overrides)
    return InstallationStandard(**data)


def make_rule(**overrides):
    data = dict(
        rule_id="RULE-001",
        standard_id="TEST-001",
        standard_clause="TEST-CLAUSE",
        description="Synthetic test rule",
        rule_type=RuleType.BOOLEAN,
        approval=RuleApproval.APPROVED,
        jurisdictions=["TEST-JURISDICTION"],
        system_types=["ON_GRID"],
        required_inputs=["check_ok"],
        required_evidence_ids=[],
    )
    data.update(overrides)
    return InstallationRule(**data)


def evaluate(rule=None, standard=None, inputs=None, evidence=None):
    return evaluate_installation_rule(
        rule=rule if rule is not None else make_rule(),
        standard=standard if standard is not None else make_standard(),
        jurisdiction="TEST-JURISDICTION",
        system_type="ON_GRID",
        inputs=inputs if inputs is not None else {"check_ok": True},
        evidence=evidence if evidence is not None else {},
    )


def test_unverified_standard_is_blocked():
    result = evaluate(standard=make_standard(source_verified=False))
    assert result.status == ComplianceStatus.BLOCKED


def test_unapproved_rule_is_blocked():
    result = evaluate(rule=make_rule(approval=RuleApproval.DRAFT))
    assert result.status == ComplianceStatus.BLOCKED


def test_missing_input_is_blocked():
    result = evaluate(inputs={})
    assert result.status == ComplianceStatus.BLOCKED


def test_boolean_false_fails():
    result = evaluate(inputs={"check_ok": False})
    assert result.status == ComplianceStatus.FAIL


def test_boolean_true_passes_synthetic_check():
    result = evaluate()
    assert result.status == ComplianceStatus.PASS


def test_numeric_rule_is_blocked_until_evaluator_connected():
    result = evaluate(rule=make_rule(rule_type=RuleType.NUMERIC))
    assert result.status == ComplianceStatus.BLOCKED


def test_inspection_without_approved_verdict_is_blocked():
    evidence = {
        "EV-001": InstallationEvidence(
            evidence_id="EV-001",
            evidence_type="inspection",
            description="Synthetic inspection",
            verified=True,
        )
    }
    result = evaluate(
        rule=make_rule(
            rule_type=RuleType.INSPECTION,
            required_inputs=[],
            required_evidence_ids=["EV-001"],
        ),
        evidence=evidence,
    )
    assert result.status == ComplianceStatus.BLOCKED


def test_unknown_applicability_is_blocked():
    result = evaluate(rule=make_rule(jurisdictions=[]))
    assert result.status == ComplianceStatus.BLOCKED


def test_missing_standard_is_blocked():
    result = evaluate_installation_rule(
        rule=make_rule(),
        standard=None,
        jurisdiction="TEST-JURISDICTION",
        system_type="ON_GRID",
        inputs={"check_ok": True},
        evidence={},
    )
    assert result.status == ComplianceStatus.BLOCKED


def test_duplicate_rule_ids_are_rejected():
    rule = make_rule()
    with pytest.raises(ValueError, match="DUPLICATE_INSTALLATION_RULE_ID"):
        evaluate_installation(
            project_id="PROJECT-001",
            jurisdiction="TEST-JURISDICTION",
            system_type="ON_GRID",
            rules=[rule, rule],
            standards={"TEST-001": make_standard()},
            inputs={"check_ok": True},
            evidence={},
        )


def test_empty_report_is_not_checked():
    report = evaluate_installation(
        project_id="PROJECT-001",
        jurisdiction="TEST-JURISDICTION",
        system_type="ON_GRID",
        rules=[],
        standards={},
        inputs={},
        evidence={},
    )
    assert report.overall_status == ComplianceStatus.NOT_CHECKED
    assert report.formal_certification is False


def test_formal_certification_cannot_be_claimed():
    from app.platform.installation_standards import InstallationComplianceReport

    with pytest.raises(ValueError, match="FORMAL_CERTIFICATION_NOT_SUPPORTED"):
        InstallationComplianceReport(
            project_id="PROJECT-001",
            jurisdiction="TEST-JURISDICTION",
            system_type="ON_GRID",
            overall_status=ComplianceStatus.PASS,
            formal_certification=True,
        )


@pytest.mark.parametrize("standard", [
    make_standard(source_verified=False),
    make_standard(authorized_text_access=False),
    make_standard(jurisdictions=[]),
])
def test_standard_without_complete_source_authority_is_blocked(standard):
    result = evaluate(standard=standard)
    assert result.status == ComplianceStatus.BLOCKED


@pytest.mark.parametrize("approval", [
    RuleApproval.DRAFT, RuleApproval.UNDER_REVIEW, RuleApproval.RETIRED,
])
def test_nonapproved_rules_never_pass(approval):
    result = evaluate(rule=make_rule(approval=approval))
    assert result.status == ComplianceStatus.BLOCKED


@pytest.mark.parametrize("value", [1, 0, "true", "false", [], {}])
def test_boolean_check_rejects_nonboolean_inputs(value):
    result = evaluate(inputs={"check_ok": value})
    assert result.status == ComplianceStatus.BLOCKED
    assert result.reason_code == "BOOLEAN_INPUT_INVALID"


def test_document_requires_verified_evidence():
    rule = make_rule(
        rule_type=RuleType.DOCUMENT, required_inputs=[],
        required_evidence_ids=["EV-001"],
    )
    unverified = InstallationEvidence(
        evidence_id="EV-001", evidence_type="document",
        description="Synthetic document", verified=False,
    )
    assert evaluate(rule=rule, evidence={"EV-001": unverified}).status == ComplianceStatus.BLOCKED
    verified = unverified.model_copy(update={"verified": True})
    result = evaluate(rule=rule, evidence={"EV-001": verified})
    assert result.status == ComplianceStatus.PASS
    assert result.reason_code == "DOCUMENT_EVIDENCE_VERIFIED"


def test_numeric_threshold_in_parameters_never_becomes_unverified_pass():
    rule = make_rule(
        rule_type=RuleType.NUMERIC,
        parameters={"minimum": 0, "maximum": 100},
    )
    result = evaluate(rule=rule, inputs={"check_ok": True})
    assert result.status == ComplianceStatus.BLOCKED
    assert result.reason_code == "NUMERIC_EVALUATOR_NOT_CONNECTED"


def test_blocked_rule_blocks_entire_report_even_if_other_rule_passes():
    passing = make_rule(rule_id="PASSING")
    blocked = make_rule(rule_id="BLOCKED", rule_type=RuleType.NUMERIC)
    report = evaluate_installation(
        project_id="PROJECT-001", jurisdiction="TEST-JURISDICTION",
        system_type="ON_GRID", rules=[passing, blocked],
        standards={"TEST-001": make_standard()},
        inputs={"check_ok": True}, evidence={},
    )
    assert report.overall_status == ComplianceStatus.BLOCKED
    assert report.formal_certification is False
