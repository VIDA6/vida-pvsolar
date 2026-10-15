from datetime import datetime, timedelta, timezone
import pytest
from app.services.whop_membership_dev import (
    VerifiedWhopEvent, MembershipRejected, initialize, apply_verified_event, membership_access
)

BASE = datetime(2026, 10, 14, tzinfo=timezone.utc)
PLAN = "plan_KZXSlLkt2x9xq"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "membership.sqlite3"
    initialize(path)
    return path


def ev(id, kind, *, when=BASE, until=None, user="whop-user-1", plan=PLAN, verified=True, membership="mem-1"):
    return VerifiedWhopEvent(id, membership, plan, user, kind, when, until, verified)


def apply(db, event):
    return apply_verified_event(db, event, expected_plan_id=PLAN)


def access(db, at=BASE, user="whop-user-1"):
    return membership_access(db, whop_user_id=user, expected_plan_id=PLAN, at=at)


def test_purchase_and_expiration(db):
    assert apply(db, ev("a", "purchase", until=BASE+timedelta(days=30))) == "applied"
    assert access(db)
    assert access(db, BASE+timedelta(days=29))
    assert not access(db, BASE+timedelta(days=30))


def test_renewal_extends_access(db):
    apply(db, ev("a", "purchase", until=BASE+timedelta(days=30)))
    apply(db, ev("b", "renewal", when=BASE+timedelta(days=29), until=BASE+timedelta(days=60)))
    assert access(db, BASE+timedelta(days=50))


def test_cancel_at_period_end(db):
    apply(db, ev("a", "purchase", until=BASE+timedelta(days=30)))
    apply(db, ev("b", "cancel_at_period_end", when=BASE+timedelta(days=10)))
    assert access(db, BASE+timedelta(days=20))
    assert not access(db, BASE+timedelta(days=30))


def test_revoke_immediate(db):
    apply(db, ev("a", "purchase", until=BASE+timedelta(days=30)))
    apply(db, ev("b", "revoke", when=BASE+timedelta(days=2)))
    assert not access(db, BASE+timedelta(days=3))


def test_expire_event(db):
    apply(db, ev("a", "purchase", until=BASE+timedelta(days=30)))
    apply(db, ev("b", "expire", when=BASE+timedelta(days=30)))
    assert not access(db, BASE+timedelta(days=30))


def test_idempotent_event(db):
    item=ev("a", "purchase", until=BASE+timedelta(days=30))
    assert apply(db,item)=="applied"
    assert apply(db,item)=="duplicate"


def test_delayed_cancel_cannot_override_renewal(db):
    apply(db, ev("a","purchase",until=BASE+timedelta(days=30)))
    apply(db, ev("b","renewal",when=BASE+timedelta(days=29),until=BASE+timedelta(days=60)))
    assert apply(db, ev("c","cancel_at_period_end",when=BASE+timedelta(days=10)))=="stale"
    assert access(db, BASE+timedelta(days=50))


@pytest.mark.parametrize("event", [
    ev("a","purchase",until=BASE+timedelta(days=30),verified=False),
    ev("a","purchase",until=BASE+timedelta(days=30),plan="other"),
    ev("a","purchase",until=None),
    ev("a","purchase",until=BASE),
    ev("a","fake",until=BASE+timedelta(days=30)),
    ev("","purchase",until=BASE+timedelta(days=30)),
])
def test_bad_event_rejected(db,event):
    with pytest.raises(MembershipRejected):
        apply(db,event)
    assert not access(db)


def test_membership_identity_conflict(db):
    apply(db,ev("a","purchase",until=BASE+timedelta(days=30)))
    with pytest.raises(MembershipRejected):
        apply(db,ev("b","renewal",user="attacker",when=BASE+timedelta(days=10),
                    until=BASE+timedelta(days=60)))
    assert not access(db,user="attacker")


def test_no_cross_user_access(db):
    apply(db,ev("a","purchase",until=BASE+timedelta(days=30)))
    assert not access(db,user="other")


def test_renewal_period_regression_rejected(db):
    apply(db,ev("a","purchase",until=BASE+timedelta(days=30)))
    with pytest.raises(MembershipRejected):
        apply(db,ev("b","renewal",when=BASE+timedelta(days=10),until=BASE+timedelta(days=20)))
