from datetime import datetime, timedelta, timezone
import pytest
from app.auth import Principal
from app.services.project_ownership_boundary import OwnershipEvidence, require_verified_owner

NOW = datetime(2026, 10, 13, tzinfo=timezone.utc)

def principal(auth_type="oidc", subject="owner", issuer="https://issuer.example"):
    return Principal(subject=subject, issuer=issuer, client_id="client",
                     scopes=frozenset(), roles=frozenset({"admin"}),
                     resources=frozenset({"*"}), auth_type=auth_type)

def evidence(**changes):
    values = dict(project_id="p1", tenant_id="t1",
                  owner_issuer="https://issuer.example", owner_subject="owner",
                  effective_from=NOW - timedelta(days=1), verified=True)
    values.update(changes)
    return OwnershipEvidence(**values)

def check(p=None, e=None, moment=NOW):
    require_verified_owner(p or principal(), tenant_id="t1", project_id="p1",
                           evidence=e, at_time=moment)

def test_verified_owner():
    check(e=evidence())

@pytest.mark.parametrize("record", [
    None, evidence(verified=False), evidence(revoked=True),
    evidence(conflicting=True), evidence(project_id="p2"),
    evidence(tenant_id="t2"), evidence(owner_subject="other"),
    evidence(owner_issuer="https://other.example"),
    evidence(effective_from=NOW + timedelta(seconds=1)),
    evidence(effective_until=NOW),
])
def test_untrusted_evidence_denied(record):
    with pytest.raises(PermissionError, match="OWNERSHIP_UNVERIFIED"):
        check(e=record)

@pytest.mark.parametrize("actor", [
    principal(auth_type="development-static"),
    principal(subject="other"), principal(issuer="https://other.example"),
])
def test_grants_and_admin_do_not_prove_owner(actor):
    with pytest.raises(PermissionError, match="OWNERSHIP_UNVERIFIED"):
        check(p=actor, e=evidence())

def test_naive_timestamp_denied():
    with pytest.raises(PermissionError, match="OWNERSHIP_UNVERIFIED"):
        check(e=evidence(), moment=datetime(2026, 10, 13))

def test_historical_window():
    check(e=evidence(effective_until=NOW + timedelta(seconds=1)))

@pytest.mark.parametrize("record", [
    evidence(owner_subject=""),
    evidence(owner_issuer=""),
    evidence(effective_from=datetime(2026, 10, 12)),
    evidence(effective_until=datetime(2026, 10, 14)),
    evidence(effective_from=NOW, effective_until=NOW),
])
def test_invalid_or_ambiguous_evidence_denied(record):
    with pytest.raises(PermissionError, match="OWNERSHIP_UNVERIFIED"):
        check(e=record)

def test_earlier_historical_record_denied():
    with pytest.raises(PermissionError, match="OWNERSHIP_UNVERIFIED"):
        check(e=evidence(), moment=NOW - timedelta(days=2))
