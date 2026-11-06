import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_assistant_resume import api, offline


@pytest.mark.parametrize("concurrent", [False, True])
def test_initial_chat_without_conversation_id_runs_once_on_retry(api, concurrent):
    client, headers, root = api
    payload = {"content": "محاسبه تولید", "tool": "yield_estimate", "language": "fa",
        "inputs": {"installed_dc_kwp": 30, "annual_specific_yield_kwh_per_kwp": 1600},
        "client_turn_id": "initial-idempotent-turn"}
    def send():
        return client.post("/panel/api/chat", headers=headers, json=payload)
    if concurrent:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: send(), range(2)))
    else:
        results = [send(), send()]
    assert all(result.status_code in {200, 409} for result in results)
    successful = [result.json() for result in results if result.status_code == 200]
    assert successful
    replay = send()
    assert replay.status_code == 200 and replay.json() == successful[0]
    with sqlite3.connect(root/"panel.sqlite3") as connection:
        assert connection.execute("SELECT COUNT(*) FROM conversations").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0] == 1


def test_initial_turn_identifier_is_owner_scoped(api, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    client, headers, root = api
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com,second@example.com")
    payload = {"content": "محاسبه تولید", "tool": "yield_estimate", "language": "fa",
        "inputs": {"installed_dc_kwp": 30, "annual_specific_yield_kwh_per_kwp": 1600},
        "client_turn_id": "shared-client-turn-01"}
    first = client.post("/panel/api/chat", headers=headers, json=payload)
    second_client = TestClient(app)
    second_headers = {"X-VIDA-Panel": "1"}
    request = second_client.post("/panel/api/auth/email/request", headers=second_headers, json={"email": "second@example.com"})
    assert request.status_code == 202
    code = (root/"outbox/second@example.com.txt").read_text().strip()
    login = second_client.post("/panel/api/auth/email/verify", headers=second_headers,
        json={"email": "second@example.com", "code": code})
    assert login.status_code == 200
    second_headers["X-CSRF-Token"] = login.json()["csrf_token"]
    second = second_client.post("/panel/api/chat", headers=second_headers, json=payload)
    assert first.status_code == second.status_code == 200
    assert first.json()["conversation"]["id"] != second.json()["conversation"]["id"]
