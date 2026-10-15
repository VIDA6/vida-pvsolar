"""Whop API reconciliation fail-closed unit tests, no external requests."""
import sqlite3
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from io import BytesIO

import pytest

from app.services.whop_api_reconciliation import (
    WhopReconciliationError, membership_id_from_verified_event,
    fetch_membership, reconcile_membership,
)


def fixture(*, status="active", plan="plan_good", company="biz_good", expired=False,
            paused=False, cancel=False):
    end = datetime.now(timezone.utc) + timedelta(days=-1 if expired else 15)
    return {
        "id": "mem_test1", "plan": {"id": plan}, "company": {"id": company},
        "user": {"id": "user_test1"}, "status": status,
        "renewal_period_end": end.isoformat(),
        "payment_collection_paused": paused, "cancel_at_period_end": cancel,
    }


def reconcile(tmp_path, data):
    return reconcile_membership(tmp_path / "db.sqlite", membership_id="mem_test1",
                                membership=data, expected_plan_id="plan_good",
                                expected_company_id="biz_good")


def test_extract_official_event_shape():
    assert membership_id_from_verified_event({
        "api_version": "v1", "type": "membership.activated",
        "data": {"id": "mem_test1"},
    }) == "mem_test1"


def test_unrecognized_event_rejected():
    with pytest.raises(WhopReconciliationError):
        membership_id_from_verified_event({"type": "membership.went_valid", "data": {"id": "mem_test1"}})


def test_authoritative_api_fetch(monkeypatch):
    class FakeResponse:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size): return b'{"id":"mem_test1"}'
    def fake_open(req, timeout):
        assert req.full_url == "https://api.whop.com/api/v1/memberships/mem_test1"
        assert req.get_header("Authorization") == "Bearer test_api_key"
        return FakeResponse()
    with patch("app.services.whop_api_reconciliation.urlopen", side_effect=fake_open):
        assert fetch_membership("mem_test1", "test_api_key")["id"] == "mem_test1"


def test_active_snapshot_is_not_an_entitlement(tmp_path):
    assert reconcile(tmp_path, fixture()) == "eligible_snapshot"
    with sqlite3.connect(tmp_path / "db.sqlite") as db:
        assert db.execute("SELECT eligible FROM whop_api_membership_snapshot").fetchone() == (1,)
        assert db.execute("SELECT name FROM sqlite_master WHERE name='whop_membership_dev'").fetchone() is None


@pytest.mark.parametrize("changes", [
    {"expired": True}, {"status": "expired"}, {"status": "past_due"},
    {"paused": True}, {"status": "trialing"},
])
def test_ineligible_states(tmp_path, changes):
    assert reconcile(tmp_path, fixture(**changes)) == "ineligible_snapshot"


def test_cancel_at_period_end_preserves_paid_period(tmp_path):
    assert reconcile(tmp_path, fixture(cancel=True)) == "eligible_snapshot"


@pytest.mark.parametrize("changes", [{"plan": "plan_wrong"}, {"company": "biz_wrong"},
                                     {"status": "unknown"}])
def test_bad_authoritative_fields_rejected(tmp_path, changes):
    with pytest.raises(WhopReconciliationError):
        reconcile(tmp_path, fixture(**changes))
