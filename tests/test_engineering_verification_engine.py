from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.engineering_verification import (
    EngineeringVerificationRequest,
    EngineeringVerificationRule,
    VerificationTarget,
)
from app.platform.reproducibility import sha256_structured
from app.services.engineering_verification import verify_engineering_result


NOW = datetime(2026, 10, 7, 6, 30, tzinfo=timezone.utc)


def _target(**updates) -> VerificationTarget:
    payload = {
        "annual_energy_kwh": 12345.0,
        "loss_fraction": 0.081,
        "status": "CALCULATED",
    }
    data = {
        "tenant_id": "tenant.a",
        "project_id": "project.1",
        "study_id": "study.1",
        "result_id": "result.energy.1",
        "revision": 3,
        "payload": payload,
        "payload_hash": sha256_structured(payload),
        "source_engine_id": "vida.pv-yield",
        "evidence_ids": ["evidence.weather.1", "evidence.layout.1"],
    }
    data.update(updates)
    return VerificationTarget(**data)


def _rule(**updates) -> EngineeringVerificationRule:
    data = {
        "rule_id": "verify.annual-energy",
        "calculation_id": "annual_energy_aggregation",
        "value_path": ["annual_energy_kwh"],
        "independent_value": 12345.0004,
        "tolerance": 0.001,
        "required_evidence_ids": ["evidence.weather.1"],
        "critical": True,
    }
    data.update(updates)
    return EngineeringVerificationRule(**data)


def _request(**updates) -> EngineeringVerificationRequest:
    data = {
        "target": _target(),
        "rules": [_rule()],
        "verifier_id": "vida.independent-verifier",
        "verifier_version": "1.0",
        "current_source_revision": 3,
        "verified_at": NOW,
    }
    data.update(updates)
    return EngineeringVerificationRequest(**data)


def test_verified_result_is_bound_to_source_revision_hash_and_evidence():
    record = verify_engineering_result(_request())

    assert record.status == "PASS"
    assert record.tenant_id == "tenant.a"
    assert record.project_id == "project.1"
    assert record.study_id == "study.1"
    assert record.result_id == "result.energy.1"
    assert record.source_revision == 3
    assert record.source_hash == _target().payload_hash
    assert record.verifier_id == "vida.independent-verifier"
    assert record.rule_results[0].status == "PASS"
    assert record.rule_results[0].evidence_ids == ["evidence.weather.1"]


def test_source_hash_mismatch_fails_closed_before_verification():
    request = _request(
        target=_target(payload_hash="0" * 64),
    )

    with pytest.raises(
        ValueError,
        match="VERIFICATION_SOURCE_HASH_MISMATCH",
    ):
        verify_engineering_result(request)


def test_missing_required_evidence_blocks_verification():
    request = _request(
        target=_target(evidence_ids=["evidence.layout.1"]),
    )

    record = verify_engineering_result(request)

    assert record.status == "BLOCKED"
    assert record.rule_results[0].status == "BLOCKED"
    assert record.rule_results[0].reason_code == "MISSING_REQUIRED_EVIDENCE"


def test_stale_source_revision_is_blocked_not_verified():
    request = _request(current_source_revision=4)

    record = verify_engineering_result(request)

    assert record.status == "BLOCKED"
    assert record.reason_codes == ["STALE_SOURCE_REVISION"]
    assert all(item.status != "PASS" for item in record.rule_results)


def test_source_engine_cannot_verify_itself():
    request = _request(verifier_id="vida.pv-yield")

    with pytest.raises(
        ValueError,
        match="VERIFIER_MUST_BE_INDEPENDENT",
    ):
        verify_engineering_result(request)


def test_missing_numeric_value_path_stays_not_checked():
    request = _request(
        rules=[
            _rule(
                rule_id="verify.unknown",
                value_path=["not_present"],
            )
        ]
    )

    record = verify_engineering_result(request)

    assert record.status == "NOT_CHECKED"
    assert record.rule_results[0].status == "NOT_CHECKED"
    assert record.rule_results[0].reason_code == "VALUE_NOT_AVAILABLE"


def test_numeric_tolerance_failure_is_fail_and_critical():
    request = _request(
        rules=[
            _rule(
                independent_value=12346.0,
                tolerance=0.001,
            )
        ]
    )

    record = verify_engineering_result(request)

    assert record.status == "FAIL"
    assert record.rule_results[0].status == "FAIL"
    assert record.rule_results[0].critical is True
    assert record.rule_results[0].absolute_error == pytest.approx(1.0)


def test_verification_record_hash_is_deterministic_across_rule_order():
    request = _request(
        rules=[
            _rule(rule_id="verify.energy"),
            _rule(
                rule_id="verify.loss",
                calculation_id="loss_fraction",
                value_path=["loss_fraction"],
                independent_value=0.081,
                tolerance=1e-9,
                required_evidence_ids=["evidence.layout.1"],
            ),
        ]
    )
    left = verify_engineering_result(request)
    right = verify_engineering_result(
        request.model_copy(update={"rules": list(reversed(request.rules))})
    )

    assert left.semantic_payload() == right.semantic_payload()
    assert left.semantic_hash() == right.semantic_hash()


def test_warning_band_is_preserved_and_parent_is_warning():
    request = _request(
        rules=[
            _rule(
                independent_value=12345.01,
                tolerance=0.001,
                warning_tolerance=0.02,
            )
        ]
    )

    record = verify_engineering_result(request)

    assert record.status == "WARNING"
    assert record.rule_results[0].status == "WARNING"


def test_not_applicable_rule_is_excluded_from_required_coverage():
    request = _request(
        rules=[
            _rule(
                rule_id="verify.not-applicable",
                applicable=False,
            )
        ]
    )

    record = verify_engineering_result(request)

    assert record.status == "NOT_APPLICABLE"
    assert record.rule_results[0].status == "NOT_APPLICABLE"
    assert record.coverage.applicable_rule_count == 0
    assert record.coverage.not_applicable_rule_count == 1
    assert record.coverage.coverage_fraction is None


def test_partial_coverage_does_not_become_pass():
    request = _request(
        rules=[
            _rule(rule_id="verify.checked"),
            _rule(
                rule_id="verify.unchecked",
                value_path=["missing"],
                required=True,
            ),
        ]
    )

    record = verify_engineering_result(request)

    assert record.status == "NOT_CHECKED"
    assert record.coverage.required_rule_count == 2
    assert record.coverage.checked_rule_count == 1
    assert record.coverage.not_checked_rule_count == 1
    assert record.coverage.coverage_fraction == pytest.approx(0.5)


def test_verification_retains_canonical_subject_type():
    payload = {"interval_count": 8760}
    target = VerificationTarget(
        tenant_id="tenant.a",
        project_id="project.1",
        study_id="study.1",
        result_id="candidate.1:simulation",
        subject_type="SIMULATION",
        revision=4,
        payload=payload,
        payload_hash=sha256_structured(payload),
        source_engine_id="vida.simulation",
        evidence_ids=["evidence.profile.1"],
    )
    request = EngineeringVerificationRequest(
        target=target,
        rules=[
            EngineeringVerificationRule(
                rule_id="verify.interval-count",
                calculation_id="candidate.1:simulation",
                value_path=["interval_count"],
                independent_value=8760.0,
                tolerance=0.0,
                required_evidence_ids=["evidence.profile.1"],
            )
        ],
        verifier_id="vida.independent-verifier",
        verifier_version="1.0",
        current_source_revision=4,
        verified_at=NOW,
    )

    record = verify_engineering_result(request)

    assert record.status == "PASS"
    assert record.subject_type == "SIMULATION"
    assert record.result_id == "candidate.1:simulation"
