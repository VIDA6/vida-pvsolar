import sqlite3
import time
import pytest
from app.services.whop_oauth_flow import issue_flow, consume_flow, OAuthFlowRejected


def test_valid_flow_consumed_once(tmp_path):
    path = tmp_path / "flow.db"
    flow = issue_flow(path, issuer="issuer", subject="user")
    result = consume_flow(path, state=flow.state, browser_binding=flow.browser_binding)
    assert (result.issuer, result.subject, result.code_verifier, result.nonce) == (
        "issuer", "user", flow.code_verifier, flow.nonce
    )
    with pytest.raises(OAuthFlowRejected):
        consume_flow(path, state=flow.state, browser_binding=flow.browser_binding)


def test_wrong_browser_binding_rejected_and_consumed(tmp_path):
    path = tmp_path / "flow.db"
    flow = issue_flow(path, issuer="issuer", subject="user")
    with pytest.raises(OAuthFlowRejected):
        consume_flow(path, state=flow.state, browser_binding="wrong")
    with pytest.raises(OAuthFlowRejected):
        consume_flow(path, state=flow.state, browser_binding=flow.browser_binding)


def test_forged_state_rejected(tmp_path):
    path = tmp_path / "flow.db"
    flow = issue_flow(path, issuer="issuer", subject="user")
    with pytest.raises(OAuthFlowRejected):
        consume_flow(path, state="forged", browser_binding=flow.browser_binding)


def test_expired_flow_rejected(tmp_path):
    path = tmp_path / "flow.db"
    flow = issue_flow(path, issuer="issuer", subject="user")
    with sqlite3.connect(path) as db:
        db.execute("UPDATE whop_oauth_flow SET expires_at=?", (int(time.time()) - 1,))
    with pytest.raises(OAuthFlowRejected):
        consume_flow(path, state=flow.state, browser_binding=flow.browser_binding)


def test_invalid_principal_rejected(tmp_path):
    with pytest.raises(OAuthFlowRejected):
        issue_flow(tmp_path / "flow.db", issuer="", subject="user")


def test_distinct_flows_and_bindings(tmp_path):
    path = tmp_path / "flow.db"
    a = issue_flow(path, issuer="issuer", subject="a")
    b = issue_flow(path, issuer="issuer", subject="b")
    assert a.state != b.state and a.browser_binding != b.browser_binding
    assert consume_flow(path, state=b.state, browser_binding=b.browser_binding).subject == "b"
