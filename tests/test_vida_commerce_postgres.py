"""Real PostgreSQL transaction tests. Dedicated disposable CI database only."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path
import psycopg
import pytest
from app.services import vida_commerce_store as s
from app.services.vida_commerce import CommerceError, plans
from test_vida_commerce import membership

URL = os.getenv('VIDA_COMMERCE_TEST_DATABASE_URL', '')
pytestmark = pytest.mark.skipif(not URL, reason='Dedicated commerce PostgreSQL test database required')


@pytest.fixture(autouse=True)
def db(monkeypatch):
    if not URL:
        return
    # Test connection never uses, changes, or prints the production DATABASE_URL.
    monkeypatch.setattr(s, '_connect', lambda: psycopg.connect(URL,connect_timeout=5))
    with psycopg.connect(URL) as conn:
        conn.execute(Path('migrations/20261027_vida_commerce.sql').read_text())
        conn.execute('TRUNCATE vida_commerce.reports,vida_commerce.entitlements,vida_commerce.orders,vida_commerce.identities,vida_commerce.deliveries,vida_commerce.sessions')


class Provider:
    company='biz_test'
    resources={}
    def retrieve(self,kind,id):
        return deepcopy(self.resources[(kind,id)])
    def membership_payments(self,id):
        return []


def order(key='one_time'):
    with s._connect() as conn:
        conn.execute('INSERT INTO vida_commerce.orders(id,issuer,subject,plan_key,product_id,checkout_id) VALUES(%s,%s,%s,%s,%s,%s)',
                     ('order_test','https://issuer/','auth0|buyer',key,'prod_test','ch_test'))


def payment():
    return dict(id='pay_test',company={'id':'biz_test'}, product={'id':'prod_test'}, plan={'id':plans()['one_time'].id},
                user={'id':'user_test'},metadata={'vida_order':'order_test'},status='paid',subtotal=79,currency='usd',refunded_amount=0,checkout_configuration_id='ch_test')


def delivery(kind='payment.succeeded',id='pay_test',event_id='evt_test'):
    event={'type':kind,'data':{'id':id}}
    return s.process_delivery(event,event_id,json.dumps(event).encode())


def setup_single(monkeypatch):
    order(); Provider.resources={('payments','pay_test'):payment()};monkeypatch.setattr(s,'Whop',Provider)
    assert delivery()=='reconciled'


def test_purchase_and_quota_concurrent_exactly_one_report(monkeypatch):
    setup_single(monkeypatch)
    calls=[]
    def run(data): calls.append(data);return {'state':'REPORT_READY','report_reference':{'id':'report'},'value':42}
    def evaluate(_): return s.evaluate('https://issuer/','auth0|buyer','pay_test',{'project_id':'project_a'},run)
    with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(evaluate,range(4)))
    assert len(calls)==1
    assert len({r['report_id'] for r in results})==1
    with pytest.raises(CommerceError,match='QUOTA_EXHAUSTED'):
        s.evaluate('https://issuer/','auth0|buyer','pay_test',{'project_id':'project_b'},run)
    assert s.report('https://issuer/','auth0|buyer',results[0]['report_id'])['value']==42
    with pytest.raises(CommerceError,match='REPORT_NOT_FOUND'):
        s.report('https://issuer/','auth0|other',results[0]['report_id'])


def test_failed_and_incomplete_evaluation_do_not_consume_credit(monkeypatch):
    setup_single(monkeypatch)
    def fail(_): raise RuntimeError('evaluation unavailable')
    with pytest.raises(RuntimeError): s.evaluate('https://issuer/','auth0|buyer','pay_test',{'project_id':'a'},fail)
    result=s.evaluate('https://issuer/','auth0|buyer','pay_test',{'project_id':'a'},lambda _:{'state':'BLOCKED'})
    assert result['quota_consumed'] is False
    result=s.evaluate('https://issuer/','auth0|buyer','pay_test',{'project_id':'b'},lambda _:{'state':'REPORT_READY','report_reference':{'id':'r'}})
    assert result['report_id']


def test_delivery_replay_conflict_and_refund_sticky(monkeypatch):
    setup_single(monkeypatch)
    assert delivery()=='duplicate'
    with pytest.raises(CommerceError,match='DELIVERY_CONFLICT'):
        delivery(kind='payment.updated')
    Provider.resources[('payments','pay_test')]['refunded_amount']=79
    delivery(kind='payment.updated',event_id='evt_refund')
    with pytest.raises(CommerceError,match='PAYMENT_NOT_ACTIVE'):
        s.evaluate('https://issuer/','auth0|buyer','pay_test',{'project_id':'a'},lambda _:pytest.fail())
    Provider.resources[('payments','pay_test')]['refunded_amount']=0
    delivery(event_id='evt_late_old')
    with s._connect() as conn:
        assert conn.execute('SELECT revoked FROM vida_commerce.entitlements').fetchone()[0] is True


@pytest.mark.parametrize('key',['monthly','annual'])
def test_subscription_trial_activation_expiry_and_cancel(monkeypatch,key):
    order(key);data=membership(key);data['status']='trialing'
    Provider.resources={('memberships','mem_test'):data};monkeypatch.setattr(s,'Whop',Provider)
    delivery('membership.went_valid','mem_test')
    assert s.has_subscription('https://issuer/','auth0|buyer')
    assert not s.has_subscription('https://issuer/','auth0|other')
    data['status']='active';data['cancel_at_period_end']=True
    Provider.resources[('memberships','mem_test')]=data
    assert s.has_subscription('https://issuer/','auth0|buyer')
    data['status']='expired'
    assert not s.has_subscription('https://issuer/','auth0|buyer')


def test_provider_outage_rolls_back_delivery_for_retry(monkeypatch):
    order('monthly');monkeypatch.setattr(s,'Whop',Provider);Provider.resources={}
    with pytest.raises(KeyError): delivery('membership.went_valid','mem_test')
    with s._connect() as conn:
        assert conn.execute('SELECT count(*) FROM vida_commerce.deliveries').fetchone()[0]==0


def test_identity_link_never_uses_email_or_changes_other_account(monkeypatch):
    setup_single(monkeypatch)
    with s._connect() as conn:
        conn.execute("INSERT INTO vida_commerce.orders(id,issuer,subject,plan_key,product_id,checkout_id) VALUES('order_other','https://issuer/','auth0|other','one_time','prod_test','ch_other')")
    data=payment();data['id']='pay_other';data['metadata']={'vida_order':'order_other'};data['checkout_configuration_id']='ch_other'
    Provider.resources[('payments','pay_other')]=data
    with pytest.raises(CommerceError,match='IDENTITY_CONFLICT'):
        delivery(id='pay_other',event_id='evt_other')


def test_ticket_single_use_and_billing_session(monkeypatch):
    token=s.session('https://issuer/','auth0|buyer');cookie=s.exchange(token)
    assert s.browser_identity(cookie)==('https://issuer/','auth0|buyer')
    with pytest.raises(CommerceError): s.exchange(token)
    with pytest.raises(CommerceError): s.browser_identity(token)
    with s._connect() as conn: conn.execute("UPDATE vida_commerce.sessions SET expires_at=now()-interval '1 second'")
    with pytest.raises(CommerceError): s.browser_identity(cookie)


def test_separate_successful_payments_each_get_one_credit(monkeypatch):
    setup_single(monkeypatch)
    second=payment();second['id']='pay_second'
    Provider.resources[('payments','pay_second')]=second
    delivery(id='pay_second',event_id='evt_second')
    with s._connect() as conn:
        assert conn.execute('SELECT count(*) FROM vida_commerce.entitlements').fetchone()[0]==2


def test_changed_project_input_can_select_new_purchased_credit(monkeypatch):
    setup_single(monkeypatch)
    original={'project_id':'project_a','study_id':'s1'}
    s.evaluate('https://issuer/','auth0|buyer','pay_test',original,
               lambda _:{'state':'REPORT_READY','report_reference':{'id':'r'}})
    second=payment();second['id']='pay_second'
    Provider.resources[('payments','pay_second')]=second
    delivery(id='pay_second',event_id='evt_second')
    assert s.candidates('https://issuer/','auth0|buyer',original)[0]=='pay_test'
    revised={**original,'study_id':'s2'}
    assert s.candidates('https://issuer/','auth0|buyer',revised)==['pay_second']
    assert s.candidates('https://issuer/','auth0|other',revised)==[]
