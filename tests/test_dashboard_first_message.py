"""First dashboard message must not reuse a conversation the account does not own."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.panel.db import reset_ready_cache

HEADER = {"X-VIDA-Panel": "1"}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "test-secret-value")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "owner@example.com")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("VIDA_AI_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("VIDA_AI_LLM_API_KEY", raising=False)
    reset_ready_cache()
    return tmp_path


@pytest.fixture()
def client(env):
    return TestClient(app)


def _code(env: Path, email: str) -> str:
    return (env / "outbox" / f"{email}.txt").read_text(encoding="utf-8").strip()


def login(client: TestClient, env: Path, email: str) -> str:
    assert client.post("/panel/api/auth/email/request", json={"email": email}, headers=HEADER).status_code == 202
    verified = client.post(
        "/panel/api/auth/email/verify",
        json={"email": email, "code": _code(env, email)},
        headers=HEADER,
    )
    assert verified.status_code == 200
    return verified.json()["csrf_token"]


def _headers(csrf: str) -> dict:
    return {**HEADER, "X-CSRF-Token": csrf}


def _usage(env: Path) -> int:
    import sqlite3

    connection = sqlite3.connect(env / "panel.sqlite3")
    try:
        return connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0]
    finally:
        connection.close()


def _count(client: TestClient, csrf: str) -> int:
    listed = client.get("/panel/api/conversations", headers=HEADER)
    assert listed.status_code == 200
    return len(listed.json()["conversations"])


def test_conversation_state_module_is_served(client):
    asset = client.get("/conversation-state.js")
    assert asset.status_code == 200
    assert "conversationIdForSend" in asset.text
    chat = client.get("/vida-chat.js")
    assert "conversationIdForSend" in chat.text
    assert "CONVERSATION_NOT_FOUND" in chat.text


def test_first_message_without_an_id_creates_one_conversation(client, env):
    csrf = login(client, env, "fresh@example.com")
    assert _count(client, csrf) == 0
    before = _usage(env)
    sent = client.post(
        "/panel/api/chat",
        json={"content": "بازده ویژه چیست؟", "language": "fa", "client_turn_id": "fresh-first-0001"},
        headers=_headers(csrf),
    )
    assert sent.status_code == 200
    body = sent.json()
    assert body["conversation"]["id"]
    assert _count(client, csrf) == 1
    assert _usage(env) == before
    again = client.post(
        "/panel/api/chat",
        json={
            "content": "بازده ویژه چیست؟",
            "language": "fa",
            "conversation_id": body["conversation"]["id"],
            "client_turn_id": "fresh-first-0001",
        },
        headers=_headers(csrf),
    )
    assert again.status_code == 200
    assert again.json()["conversation"]["id"] == body["conversation"]["id"]
    assert _count(client, csrf) == 1
    assert _usage(env) == before


def test_missing_and_foreign_ids_stay_not_found_and_do_not_charge(client, env):
    owner = TestClient(app)
    owner_csrf = login(owner, env, "owner@example.com")
    created = owner.post("/panel/api/conversations", json={"title": "private"}, headers=_headers(owner_csrf))
    assert created.status_code == 200
    private_id = created.json()["id"]
    seeded = owner.post(
        "/panel/api/chat",
        json={"content": "بازده ویژه چیست؟", "conversation_id": private_id, "language": "fa", "client_turn_id": "owner-seed-0001"},
        headers=_headers(owner_csrf),
    )
    assert seeded.status_code == 200
    owner_messages = len(seeded.json()["conversation"]["messages"])

    stranger = client
    csrf = login(stranger, env, "fresh@example.com")
    assert _count(stranger, csrf) == 0
    before = _usage(env)
    foreign = stranger.post(
        "/panel/api/chat",
        json={
            "content": "Design a 50 kW solar PV system",
            "conversation_id": private_id,
            "language": "en",
            "client_turn_id": "foreign-turn-0001",
        },
        headers=_headers(csrf),
    )
    assert foreign.status_code == 404
    assert foreign.json()["code"] == "CONVERSATION_NOT_FOUND"
    assert foreign.json()["message"] == "گفت‌وگو پیدا نشد."
    assert "messages" not in foreign.json()
    assert _count(stranger, csrf) == 0
    assert _usage(env) == before
    hidden = stranger.get(f"/panel/api/conversations/{private_id}", headers=HEADER)
    assert hidden.status_code == 404
    still = owner.get(f"/panel/api/conversations/{private_id}", headers=HEADER)
    assert still.status_code == 200
    assert len(still.json()["messages"]) == owner_messages

    unknown = stranger.post(
        "/panel/api/chat",
        json={
            "content": "Design a 50 kW solar PV system",
            "conversation_id": "deleted-conversation-id",
            "language": "en",
            "client_turn_id": "foreign-turn-0001",
        },
        headers=_headers(csrf),
    )
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "CONVERSATION_NOT_FOUND"
    assert _count(stranger, csrf) == 0
    assert _usage(env) == before

    recovered = stranger.post(
        "/panel/api/chat",
        json={"content": "بازده ویژه چیست؟", "language": "fa", "client_turn_id": "recovered-turn-001"},
        headers=_headers(csrf),
    )
    assert recovered.status_code == 200
    new_id = recovered.json()["conversation"]["id"]
    assert new_id != private_id
    assert _count(stranger, csrf) == 1
    assert _usage(env) == before
    replay = stranger.post(
        "/panel/api/chat",
        json={
            "content": "بازده ویژه چیست؟",
            "conversation_id": new_id,
            "language": "fa",
            "client_turn_id": "recovered-turn-001",
        },
        headers=_headers(csrf),
    )
    assert replay.status_code == 200
    assert replay.json()["conversation"]["id"] == new_id
    assert _usage(env) == before
    tool = owner.post(
        "/panel/api/chat",
        json={
            "content": "Design a 50 kW solar PV system",
            "conversation_id": private_id,
            "language": "en",
            "client_turn_id": "owner-tool-0001",
        },
        headers=_headers(owner_csrf),
    )
    assert tool.status_code == 200
    charged = _usage(env)
    assert charged == before + 1
    tool_again = owner.post(
        "/panel/api/chat",
        json={
            "content": "Design a 50 kW solar PV system",
            "conversation_id": private_id,
            "language": "en",
            "client_turn_id": "owner-tool-0001",
        },
        headers=_headers(owner_csrf),
    )
    assert tool_again.status_code == 200
    assert _usage(env) == charged
