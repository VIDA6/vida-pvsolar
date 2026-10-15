import json
from dataclasses import replace
from unittest.mock import patch, MagicMock
import pytest
from app.services.whop_live_access import check_product_access, WhopAccessUnavailable
from app.services.whop_premium_gate import PremiumGateConfig, PremiumRequired, require_premium
from app.services.whop_identity_link_dev import initialize, link_verified_accounts, AuthenticatedVidaUser, VerifiedWhopUser

def response(payload, status=200):
    value=MagicMock()
    value.__enter__.return_value=value
    value.status=status
    value.read.return_value=json.dumps(payload).encode()
    return value

@pytest.mark.parametrize('payload,status,allowed', [({'has_access':True},200,True),({'has_access':False},200,False)])
def test_provider_response(payload,status,allowed):
    with patch('app.services.whop_live_access.urlopen',return_value=response(payload,status)):
        assert check_product_access('user_buyer','prod_main','secret') is allowed

def test_provider_failure_denies():
    with patch('app.services.whop_live_access.urlopen',side_effect=OSError):
        with pytest.raises(WhopAccessUnavailable):
            check_product_access('user_buyer','prod_main','secret')

@pytest.mark.parametrize('payload,status', [({'has_access':'true'},200),({},200),({'has_access':True},403),([],200)])
def test_malformed_or_failed_provider_does_not_request_another_payment(payload,status):
    with patch('app.services.whop_live_access.urlopen',return_value=response(payload,status)):
        with pytest.raises(WhopAccessUnavailable):
            check_product_access('user_buyer','prod_main','secret')

def test_link_and_revocation(tmp_path):
    path=tmp_path/'links.db'; initialize(path)
    config=PremiumGateConfig(path,'issuer','owner','',True,'prod_main','secret')
    with patch('app.services.whop_live_access.check_product_access',return_value=True) as check:
        with pytest.raises(PremiumRequired): require_premium('issuer','buyer',True,config)
        check.assert_not_called()
    link_verified_accounts(path,AuthenticatedVidaUser('issuer','buyer',True),VerifiedWhopUser('user_buyer',True))
    with patch('app.services.whop_live_access.check_product_access',return_value=True) as check:
        require_premium('issuer','buyer',True,config)
        check.assert_called_once_with('user_buyer','prod_main','secret')
    with patch('app.services.whop_live_access.check_product_access',return_value=False):
        with pytest.raises(PremiumRequired): require_premium('issuer','buyer',True,config)
    with pytest.raises(PremiumRequired): require_premium('other-issuer','buyer',True,config)

def test_missing_key_or_invalid_ids_never_call_provider():
    with patch('app.services.whop_live_access.urlopen') as call:
        assert not check_product_access('user_buyer','prod_main','')
        assert not check_product_access('auth0|buyer','prod_main','secret')
        assert not check_product_access('user_buyer','biz_company','secret')
        call.assert_not_called()

def test_product_company_is_authoritative(monkeypatch):
    from app.services.whop_live_access import configured_product_company
    monkeypatch.setenv('VIDA_WHOP_PRODUCT_ID','prod_main')
    monkeypatch.setenv('VIDA_WHOP_API_KEY','secret')
    monkeypatch.delenv('VIDA_WHOP_COMPANY_ID',raising=False)
    with patch('app.services.whop_live_access.urlopen',return_value=response({'id':'prod_main','company':{'id':'biz_main'}})):
        assert configured_product_company() == 'biz_main'
        monkeypatch.setenv('VIDA_WHOP_COMPANY_ID','biz_other')
        with pytest.raises(ValueError,match='WHOP_COMPANY_MISMATCH'):
            configured_product_company()

def test_current_product_account_schema(monkeypatch):
    from app.services.whop_live_access import configured_product_company
    monkeypatch.setenv('VIDA_WHOP_PRODUCT_ID','prod_main')
    monkeypatch.setenv('VIDA_WHOP_API_KEY','secret')
    monkeypatch.delenv('VIDA_WHOP_COMPANY_ID',raising=False)
    with patch('app.services.whop_live_access.urlopen',return_value=response({'id':'prod_main','account':{'id':'biz_main'}})):
        assert configured_product_company() == 'biz_main'

