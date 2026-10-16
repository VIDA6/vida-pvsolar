from datetime import datetime, timedelta, timezone
import pytest
from app.services.whop_premium_gate import PremiumGateConfig, PremiumRequired, require_premium
from app.services.whop_identity_link_dev import initialize as init_links, link_verified_accounts, AuthenticatedVidaUser, VerifiedWhopUser
from app.services.whop_membership_dev import initialize as init_members, apply_verified_event, VerifiedWhopEvent

NOW=datetime(2026,10,14,tzinfo=timezone.utc)
PLAN="plan_KZXSlLkt2x9xq"

@pytest.fixture
def cfg(tmp_path):
    path=tmp_path/"premium.db"
    init_links(path)
    init_members(path)
    return PremiumGateConfig(path,"issuer","owner",PLAN,True)

def grant(cfg):
    link_verified_accounts(cfg.db_path,AuthenticatedVidaUser("issuer","buyer",True),VerifiedWhopUser("user_123",True))
    apply_verified_event(cfg.db_path,VerifiedWhopEvent("evt_1","mem_1",PLAN,"user_123","purchase",NOW,NOW+timedelta(days=30),True),expected_plan_id=PLAN)

def test_owner(cfg):
    require_premium("issuer","owner",True,cfg,now=NOW)

def test_owner_wrong_issuer(cfg):
    with pytest.raises(PremiumRequired):
        require_premium("other","owner",True,cfg,now=NOW)

def test_owner_not_authenticated(cfg):
    with pytest.raises(PremiumRequired):
        require_premium("issuer","owner",False,cfg,now=NOW)

def test_buyer_active(cfg):
    grant(cfg)
    require_premium("issuer","buyer",True,cfg,now=NOW)

def test_buyer_expired(cfg):
    grant(cfg)
    with pytest.raises(PremiumRequired):
        require_premium("issuer","buyer",True,cfg,now=NOW+timedelta(days=30))

def test_other_account_cannot_use_purchase(cfg):
    grant(cfg)
    with pytest.raises(PremiumRequired):
        require_premium("issuer","other",True,cfg,now=NOW)

def test_disabled_fails_closed(cfg):
    grant(cfg)
    disabled=PremiumGateConfig(cfg.db_path,cfg.owner_issuer,cfg.owner_subject,cfg.plan_id,False)
    with pytest.raises(PremiumRequired):
        require_premium("issuer","buyer",True,disabled,now=NOW)

def test_missing_db_fails_closed(cfg):
    broken=PremiumGateConfig(cfg.db_path.parent/"missing.db","issuer","owner",PLAN,True)
    with pytest.raises(PremiumRequired):
        require_premium("issuer","buyer",True,broken,now=NOW)
