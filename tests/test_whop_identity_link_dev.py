import pytest
from app.services.whop_identity_link_dev import (
    AuthenticatedVidaUser, VerifiedWhopUser, IdentityLinkRejected,
    initialize, link_verified_accounts, get_linked_whop_user
)

@pytest.fixture
def db(tmp_path):
    p=tmp_path/"link.db"
    initialize(p)
    return p

def vida(sub="alice",verified=True):
    return AuthenticatedVidaUser("https://issuer.example",sub,verified)

def whop(user="user_123",verified=True):
    return VerifiedWhopUser(user,verified)

def test_verified_link(db):
    link_verified_accounts(db,vida(),whop())
    assert get_linked_whop_user(db,vida())=="user_123"

def test_repeat_same_link(db):
    link_verified_accounts(db,vida(),whop())
    link_verified_accounts(db,vida(),whop())

def test_no_self_declared_vida(db):
    with pytest.raises(IdentityLinkRejected):
        link_verified_accounts(db,vida(verified=False),whop())

def test_no_self_declared_whop(db):
    with pytest.raises(IdentityLinkRejected):
        link_verified_accounts(db,vida(),whop(verified=False))

def test_whop_account_cannot_link_two_vida_accounts(db):
    link_verified_accounts(db,vida(),whop())
    with pytest.raises(IdentityLinkRejected):
        link_verified_accounts(db,vida("bob"),whop())

def test_vida_account_cannot_switch_whop_account(db):
    link_verified_accounts(db,vida(),whop())
    with pytest.raises(IdentityLinkRejected):
        link_verified_accounts(db,vida(),whop("user_456"))

def test_unauthenticated_lookup_denied(db):
    link_verified_accounts(db,vida(),whop())
    assert get_linked_whop_user(db,vida(verified=False)) is None

def test_unknown_user_denied(db):
    assert get_linked_whop_user(db,vida()) is None

def test_invalid_whop_identifier(db):
    with pytest.raises(IdentityLinkRejected):
        link_verified_accounts(db,vida(),whop("arbitrary"))

def test_failed_link_does_not_corrupt_mapping(db):
    link_verified_accounts(db,vida(),whop())
    with pytest.raises(IdentityLinkRejected):
        link_verified_accounts(db,vida("bob"),whop())
    assert get_linked_whop_user(db,vida())=="user_123"
