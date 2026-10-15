"""Security tests for the VIDA OAuth callback state boundary."""
import sqlite3
import time
import pytest
from app.services.whop_oauth_state import issue_state, consume_state, OAuthStateRejected

def test_valid_state_consumed_once(tmp_path):
    p = tmp_path / "oauth.sqlite"
    state = issue_state(p, issuer="https://vida.example", subject="u1")
    consume_state(p, state=state, issuer="https://vida.example", subject="u1")
    with pytest.raises(OAuthStateRejected):
        consume_state(p, state=state, issuer="https://vida.example", subject="u1")

def test_wrong_vida_user_rejected(tmp_path):
    p = tmp_path / "oauth.sqlite"
    state = issue_state(p, issuer="https://vida.example", subject="u1")
    with pytest.raises(OAuthStateRejected):
        consume_state(p, state=state, issuer="https://vida.example", subject="u2")

def test_wrong_issuer_rejected(tmp_path):
    p = tmp_path / "oauth.sqlite"
    state = issue_state(p, issuer="https://vida.example", subject="u1")
    with pytest.raises(OAuthStateRejected):
        consume_state(p, state=state, issuer="https://other.example", subject="u1")

def test_expired_state_rejected(tmp_path):
    p = tmp_path / "oauth.sqlite"
    state = issue_state(p, issuer="https://vida.example", subject="u1", ttl=1)
    with sqlite3.connect(p) as db:
        db.execute("UPDATE whop_oauth_state SET expires_at=?", (int(time.time())-1,))
    with pytest.raises(OAuthStateRejected):
        consume_state(p, state=state, issuer="https://vida.example", subject="u1")

def test_forged_state_rejected(tmp_path):
    p = tmp_path / "oauth.sqlite"
    issue_state(p, issuer="https://vida.example", subject="u1")
    with pytest.raises(OAuthStateRejected):
        consume_state(p, state="attacker", issuer="https://vida.example", subject="u1")

def test_unverified_identity_cannot_issue_state(tmp_path):
    with pytest.raises(OAuthStateRejected):
        issue_state(tmp_path / "oauth.sqlite", issuer="", subject="u1")
