from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.auth import Principal
from app.platform.engineering_verification import (
    EngineeringVerificationRequest,
    EngineeringVerificationRule,
    VerificationTarget,
)
from app.platform.reproducibility import sha256_structured
from app.services.engineering_verification import (
    authorize_verification_record,
    verify_engineering_result_authorized,
)


NOW = datetime(2026, 10, 7, 8, 0, tzinfo=timezone.utc)
TENANT = "tenant.a"
PROJECT = "project.1"


def _principal(*resources: str) -> Principal:
    return Principal(
        subject="engineer.1",
        client_id="client.1",
        issuer="test",
        scopes=frozenset({"vida:read", "vida:engineering"}),
        roles=frozenset({"engineer"}),
        resources=frozenset(resources),
        auth_type="test",
    )


def _request() -> EngineeringVerificationRequest:
    payload = {"annual_energy_kwh": 1000.0}
    return EngineeringVerificationRequest(
        target=VerificationTarget(
            tenant_id=TENANT,
            project_id=PROJECT,
            study_id="study.1",
            result_id="result.energy.1",
            revision=1,
            payload=payload,
            payload_hash=sha256_structured(payload),
            source_engine_id="vida.pv-yield",
            evidence_ids=["evidence.weather.1"],
        ),
        rules=[
            EngineeringVerificationRule(
                rule_id="verify.energy",
                calculation_id="annual_energy_aggregation",
                value_path=["annual_energy_kwh"],
                independent_value=1000.0,
                tolerance=0.0,
                required_evidence_ids=["evidence.weather.1"],
            )
        ],
        verifier_id="vida.independent-verifier",
        verifier_version="1.0",
        current_source_revision=1,
        verified_at=NOW,
    )


def test_authorized_verification_requires_matching_tenant_and_project_grants():
    record = verify_engineering_result_authorized(
        _principal(f"tenant:{TENANT}", f"project:{PROJECT}"),
        _request(),
    )

    assert record.status == "PASS"
    assert record.tenant_id == TENANT
    assert record.project_id == PROJECT


def test_cross_tenant_verification_access_fails_closed():
    with pytest.raises(PermissionError, match="TENANT_ACCESS_DENIED"):
        verify_engineering_result_authorized(
            _principal("tenant:tenant.other", f"project:{PROJECT}"),
            _request(),
        )


def test_cross_project_verification_access_fails_closed():
    with pytest.raises(PermissionError, match="PROJECT_ACCESS_DENIED"):
        verify_engineering_result_authorized(
            _principal(f"tenant:{TENANT}", "project:project.other"),
            _request(),
        )


def test_existing_verification_record_is_authorized_by_same_enterprise_boundary():
    record = verify_engineering_result_authorized(
        _principal(f"tenant:{TENANT}", f"project:{PROJECT}"),
        _request(),
    )

    authorize_verification_record(
        _principal(f"tenant:{TENANT}", f"project:{PROJECT}"),
        record,
    )

    with pytest.raises(PermissionError, match="TENANT_ACCESS_DENIED"):
        authorize_verification_record(
            _principal("tenant:tenant.other", f"project:{PROJECT}"),
            record,
        )

    with pytest.raises(PermissionError, match="PROJECT_ACCESS_DENIED"):
        authorize_verification_record(
            _principal(f"tenant:{TENANT}", "project:project.other"),
            record,
        )


def test_authorization_happens_before_verification_execution():
    request = _request()
    bad_target = request.target.model_copy(update={"payload_hash": "0" * 64})
    bad_request = request.model_copy(update={"target": bad_target})

    with pytest.raises(PermissionError, match="TENANT_ACCESS_DENIED"):
        verify_engineering_result_authorized(
            _principal("tenant:tenant.other", f"project:{PROJECT}"),
            bad_request,
        )
