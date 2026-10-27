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
    conn=MagicMock();conn.execute.return_value.fetchone.return_value={'provider_id':'pay_test'}
    context=MagicMock();context.__enter__.return_value=conn
    monkeypatch.setattr(store,'_connect',lambda:context)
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
