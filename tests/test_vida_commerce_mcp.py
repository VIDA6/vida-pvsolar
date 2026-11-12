"""Single project purchases use the existing MCP contract with the same quota."""
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from app.services import vida_commerce_mcp as bridge
from app.services import vida_commerce_store as store
from app.auth import Principal, SCOPE_ENGINEERING


def buyer(scopes=None):
    return Principal(subject='auth0|buyer', issuer='https://issuer/', client_id='client',
                     scopes=frozenset(scopes if scopes is not None else [SCOPE_ENGINEERING]),
                     roles=frozenset(['engineer']),resources=frozenset(),auth_type='oidc')


def test_bridge_never_unlocks_other_tools_or_wrong_scope(monkeypatch):
    monkeypatch.setenv('VIDA_COMMERCE_ENABLED','true')
    monkeypatch.setattr(store,'_connect',lambda:pytest.fail('no database access allowed'))
    assert bridge.single_project_result(buyer(),'simulate_pv_bess_8760',{}) is None
    assert bridge.single_project_result(buyer([]),'engineering_pipeline_run',{}) is None


def test_existing_pipeline_contract_uses_quota_store(monkeypatch):
    monkeypatch.setenv('VIDA_COMMERCE_ENABLED','true')
    monkeypatch.setattr(store,'candidates',lambda *a:['pay_test'])
    def evaluate(issuer,subject,purchase,payload,runner):
        assert (issuer,subject,purchase)==('https://issuer/','auth0|buyer','pay_test')
        assert payload['project_id']=='p1'
        return {'report_id':'report_saved','result':{'state':'REPORT_READY'}}
    monkeypatch.setattr(store,'evaluate',evaluate)
    result=bridge.single_project_result(buyer(),'engineering_pipeline_run',{'data':{'project_id':'p1','study_id':'s1'}})
    assert result['isError'] is False
    assert result['structuredContent']['vida_purchase_report_id']=='report_saved'


def test_invalid_pipeline_input_cannot_consume_purchase(monkeypatch):
    monkeypatch.setenv('VIDA_COMMERCE_ENABLED','true')
    monkeypatch.setattr(store,'evaluate',lambda *a:pytest.fail('invalid input must not consume credit'))
    result=bridge.single_project_result(buyer(),'engineering_pipeline_run',{'data':{}})
    assert result['isError'] is True


def test_unusable_credit_does_not_block_another_paid_credit(monkeypatch):
    monkeypatch.setenv('VIDA_COMMERCE_ENABLED','true')
    monkeypatch.setattr(store,'candidates',lambda *a:['pay_old','pay_new'])
    def evaluate(issuer,subject,purchase,payload,runner):
        if purchase=='pay_old':
            raise bridge.policy.CommerceError('PAYMENT_NOT_ACTIVE')
        return {'report_id':'new_report','result':{'state':'REPORT_READY'}}
    monkeypatch.setattr(store,'evaluate',evaluate)
    result=bridge.single_project_result(buyer(),'engineering_pipeline_run',{'data':{'project_id':'p1','study_id':'s1'}})
    assert result['structuredContent']['vida_purchase_report_id']=='new_report'


def test_slow_subscription_check_does_not_block_free_mcp_request(monkeypatch):
    import asyncio
    import threading
    from test_whop_runtime_integration import _mcp_request
    entered=threading.Event();release=threading.Event()
    def slow_check(principal):
        entered.set()
        assert release.wait(2), 'subscription check blocked the event loop'
    monkeypatch.setattr('app.services.whop_access_policy.enforce_premium_for_principal',slow_check)
    async def run():
        started=asyncio.get_running_loop().time()
        paid=asyncio.create_task(_mcp_request(None))
        try:
            assert await asyncio.wait_for(paid,.5)==(200,['executed'])
            assert not entered.is_set()
            assert await asyncio.wait_for(_mcp_request(None,tool='get_capabilities'),.5)==(200,['executed'])
            assert asyncio.get_running_loop().time()-started<1
        finally:
            release.set()
            await paid
    asyncio.run(run())
