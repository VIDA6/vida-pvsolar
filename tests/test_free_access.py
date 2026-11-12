"""Free access policy with real local storage; no model/payment service calls."""
from types import SimpleNamespace
import pytest
from app.panel import db, subscriptions
from app.panel.errors import PanelError
from app.panel.payments import start_checkout, payment_status
from app.services.whop_access_policy import premium_enforced, is_premium_mcp, is_premium_rest


@pytest.fixture
def member(tmp_path, monkeypatch):
    monkeypatch.setenv('VIDA_PANEL_DB_PATH', str(tmp_path / 'panel.sqlite3'))
    monkeypatch.setenv('VIDA_PANEL_SECRET', 'free-access-test')
    db.reset_ready_cache()
    with db.transaction() as c:
        c.execute("INSERT INTO users (id,email,display_name,role,created_at,updated_at) VALUES ('u','u@example.com','User','user',?,?)", (db.iso(), db.iso()))
    return {'id': 'u', 'role': 'user'}


@pytest.mark.parametrize('legacy', ['none', 'expired', 'exhausted', 'cancelled'])
def test_free_even_with_legacy_subscription(member, legacy):
    with db.transaction() as c:
        if legacy != 'none':
            sid = subscriptions.activate(c, user_id='u', plan_key='monthly', source='trial', payment_id=None)
            c.execute('UPDATE subscriptions SET status=?, quota_used=999999, expires_at=? WHERE id=?',
                      ('cancelled' if legacy == 'cancelled' else 'expired' if legacy == 'expired' else 'active', '2000-01-01T00:00:00+00:00', sid))
        before = [dict(r) for r in c.execute('SELECT * FROM subscriptions')]
        view = subscriptions.require_paid_tool(member, c)
        assert view['active'] and view['unlimited'] and view['plan_key'] == 'free'
        assert view['quota_limit'] is None and not view['quota_exhausted']
        for _ in range(4):
            assert subscriptions.charge(c, member, 'system_sizing') is None
        assert [dict(r) for r in c.execute('SELECT * FROM subscriptions')] == before
        usage = c.execute('SELECT * FROM usage_events').fetchall()
        assert len(usage) == 4
        assert all(r['quota_charged'] == 0 and r['subscription_id'] is None for r in usage)


def test_free_reference_lookup(member):
    with db.transaction() as c:
        subscriptions.note_reference_use(c, member, 'equipment_search')
        assert c.execute('SELECT quota_charged FROM usage_events').fetchone()[0] == 0


def test_no_catalog_db_dependency(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError('Free access must not read billing storage')
    monkeypatch.setattr(subscriptions, 'transaction', fail)
    monkeypatch.setattr(subscriptions, 'read', fail)
    assert subscriptions.plans() == []
    assert subscriptions.subscription_view({'id':'u','role':'user'})['active']
    subscriptions.sync_user('u')


def test_payment_cannot_start_even_with_live_credentials(member, monkeypatch):
    monkeypatch.setenv('VIDA_PANEL_PAYMENT_MODE', 'live')
    monkeypatch.setenv('VIDA_ZARINPAL_MERCHANT_ID', 'configured-test-merchant')
    assert payment_status()['live_enabled'] is False
    with pytest.raises(PanelError) as exc:
        start_checkout(member, plan_key='monthly', gateway='zarinpal', idempotency_key='free-access-test-123', billing=None, callback_base='https://example.test')
    assert exc.value.status == 410 and exc.value.code == 'BILLING_RETIRED'
    with db.read() as c:
        assert c.execute('SELECT COUNT(*) FROM transactions').fetchone()[0] == 0


@pytest.mark.parametrize('environment', ['production', 'development', 'staging'])
def test_old_enforcement_settings_cannot_enable_payment_gate(environment, monkeypatch):
    monkeypatch.setenv('VIDA_PREMIUM_ENFORCE_DEV', 'true')
    monkeypatch.setenv('VIDA_COMMERCE_ENABLED', 'true')
    assert not premium_enforced(environment)
    assert not is_premium_mcp('engineering_pipeline_run')
    assert not is_premium_rest('POST', '/v1/engineering/design')
