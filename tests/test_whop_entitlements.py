from datetime import datetime, timedelta, timezone
import pytest
from app.services.whop_entitlements import (
    VerifiedIdentity, VerifiedMembership, has_premium_access,
    require_premium_access, PremiumAccessDenied,
)

NOW = datetime(2026, 10, 14, tzinfo=timezone.utc)
OWNER = VerifiedIdentity("https://issuer.example", "owner-opaque-sub", True)
USER = VerifiedIdentity("https://issuer.example", "user-sub", True)
CFG = dict(configured_owner_issuer=OWNER.issuer,
           configured_owner_subject=OWNER.subject,
           expected_whop_product_id="prod_test")


def member(**overrides):
    params = dict(issuer=USER.issuer, subject=USER.subject, provider="whop",
                  product_id="prod_test", status="active",
                  expires_at=NOW + timedelta(days=2), server_verified=True)
    params.update(overrides)
    return VerifiedMembership(**params)


def test_owner_only_exemption():
    assert has_premium_access(OWNER, membership=None, now=NOW, **CFG)
    assert not has_premium_access(USER, membership=None, now=NOW, **CFG)


@pytest.mark.parametrize("identity", [
    VerifiedIdentity(OWNER.issuer, OWNER.subject, False),
    VerifiedIdentity("https://evil.example", OWNER.subject, True),
    VerifiedIdentity(OWNER.issuer, "owner-other", True),
])
def test_owner_spoofing_denied(identity):
    assert not has_premium_access(identity, membership=None, now=NOW, **CFG)


@pytest.mark.parametrize("changes", [
    {"server_verified": False},
    {"provider": "stripe"},
    {"status": "canceled"},
    {"status": "past_due"},
    {"product_id": "prod_other"},
    {"subject": "other"},
    {"issuer": "https://other.example"},
    {"expires_at": NOW},
    {"expires_at": NOW - timedelta(seconds=1)},
    {"expires_at": datetime(2026, 10, 15)},
])
def test_invalid_membership_denied(changes):
    assert not has_premium_access(USER, membership=member(**changes), now=NOW, **CFG)


def test_verified_active_membership_allowed():
    assert has_premium_access(USER, membership=member(), now=NOW, **CFG)


def test_missing_configuration_denied():
    assert not has_premium_access(USER, membership=member(), now=NOW,
                                 **{**CFG, "expected_whop_product_id": ""})
    assert not has_premium_access(USER, membership=None, now=NOW,
                                 **{**CFG, "configured_owner_subject": ""})


def test_require_access_denies_without_payment():
    with pytest.raises(PremiumAccessDenied):
        require_premium_access(USER, membership=None, now=NOW, **CFG)
