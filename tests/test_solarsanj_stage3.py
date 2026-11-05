"""SolarSanj calculator stage 3 intake. Mapping uses the live calculator fields."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.panel.db import read, reset_ready_cache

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


def _usage() -> int:
    with read() as connection:
        return connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0]


def _payload(**overrides):
    body = {
        "data_version": "2025-STEP3-V2",
        "summary": {
            "totalWh": "۸۰۰۰۰",
            "peakW": 5000,
            "avgW": 80000 / 24,
            "peakHour": "18:00",
            "hourlyProfile": [0] * 96,
        },
        "items": [
            {"device": "پمپ", "watts": 1500, "count": 1, "start": "6:00", "end": "18:00", "phase": "L1"},
            {"device": "روشنایی", "watts": "", "qty": 2},
        ],
    }
    body.update(overrides)
    return body


def _conversation(client: TestClient, csrf: str) -> str:
    created = client.post(
        "/panel/api/conversations",
        json={"title": "stage3"},
        headers={**HEADER, "X-CSRF-Token": csrf},
    )
    assert created.status_code == 200
    return created.json()["id"]


def test_stage3_bridge_is_served(client):
    page = client.get("/stage3-bridge.js")
    assert page.status_code == 200
    assert "https://solarsanj.ir" in page.text
    assert "vida-stage3-transfer" in page.text


def test_stage3_maps_units_and_does_not_charge(client, env):
    csrf = login(client, env, "engineer@example.com")
    conversation_id = _conversation(client, csrf)
    before = _usage()
    response = client.post(
        "/panel/api/solarsanj/stage3",
        json={**_payload(), "conversation_id": conversation_id},
        headers={**HEADER, "X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["quota_charged"] is False
    assert body["tool_executed"] is False
    assert body["source"] == "solarsanj.calculator3.sessionStorage"
    assert body["schema"] == "2025-STEP3-V2"
    assert body["mapped_inputs"]["system_sizing"]["required_daily_energy_kwh"] == 80
    assert body["mapped_inputs"]["system_sizing"]["peak_load_kw"] == 5
    assert body["mapped_inputs"]["bess_sizing"]["peak_power_kw"] == 5
    assert "bess_sizing" not in body["mapped_inputs"] or "required_energy_kwh" not in body["mapped_inputs"]["bess_sizing"]
    assert "items[1].watts" in body["incomplete"]
    assert _usage() == before
    assert "totalWh" in body["summary_text"] or "80" in body["summary_text"]


def test_stage3_rejects_bad_units_and_unknown_schema(client, env):
    csrf = login(client, env, "engineer@example.com")
    conversation_id = _conversation(client, csrf)
    headers = {**HEADER, "X-CSRF-Token": csrf}
    invalid = client.post(
        "/panel/api/solarsanj/stage3",
        json={"conversation_id": conversation_id, "summary": {"totalWh": "زیاد", "peakW": 10}},
        headers=headers,
    )
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "STAGE3_VALUE_INVALID"
    missing = client.post(
        "/panel/api/solarsanj/stage3",
        json={"conversation_id": conversation_id, "summary": None},
        headers=headers,
    )
    assert missing.status_code == 422
    assert missing.json()["code"] == "STAGE3_PAYLOAD_INVALID"
    version = client.post(
        "/panel/api/solarsanj/stage3",
        json={"conversation_id": conversation_id, "data_version": "2099-guess", "summary": {"peakW": 10}},
        headers=headers,
    )
    assert version.status_code == 422
    assert version.json()["code"] == "STAGE3_SCHEMA_UNSUPPORTED"


def test_stage3_ownership_duplicate_and_conversation_isolation(client, env):
    owner_csrf = login(client, env, "engineer@example.com")
    owner_conversation = _conversation(client, owner_csrf)
    other_conversation = _conversation(client, owner_csrf)
    headers = {**HEADER, "X-CSRF-Token": owner_csrf}
    first = client.post(
        "/panel/api/solarsanj/stage3",
        json={**_payload(), "conversation_id": owner_conversation},
        headers=headers,
    )
    assert first.status_code == 200
    project_id = first.json()["project_id"]
    again = client.post(
        "/panel/api/solarsanj/stage3",
        json={**_payload(), "conversation_id": owner_conversation, "project_id": project_id},
        headers=headers,
    )
    assert again.status_code == 200
    assert again.json()["duplicate"] is True
    assert again.json()["received_at"] == first.json()["received_at"]
    stranger = TestClient(app)
    stranger_csrf = login(stranger, env, "stranger@example.com")
    denied = stranger.post(
        "/panel/api/solarsanj/stage3",
        json={**_payload(), "conversation_id": owner_conversation, "project_id": project_id},
        headers={**HEADER, "X-CSRF-Token": stranger_csrf},
    )
    assert denied.status_code == 404
    assert denied.json()["code"] == "CONVERSATION_NOT_FOUND"
    own_conversation = _conversation(stranger, stranger_csrf)
    foreign_project = stranger.post(
        "/panel/api/solarsanj/stage3",
        json={**_payload(), "conversation_id": own_conversation, "project_id": project_id},
        headers={**HEADER, "X-CSRF-Token": stranger_csrf},
    )
    assert foreign_project.status_code == 404
    assert foreign_project.json()["code"] == "PROJECT_NOT_FOUND"
    isolated = client.post(
        "/panel/api/chat",
        json={
            "content": "یک سامانه خورشیدی طراحی کن",
            "conversation_id": other_conversation,
            "language": "fa",
            "client_turn_id": "stage3-isolation-turn",
        },
        headers=headers,
    )
    assert isolated.status_code == 200
    assert isolated.json()["orchestration"]["mode"] == "clarification"
    assert "required_daily_energy_kwh" not in (isolated.json()["orchestration"].get("collected_inputs") or {})


def test_stage3_follow_up_uses_snapshot_and_marks_override(client, env):
    csrf = login(client, env, "owner@example.com")
    conversation_id = _conversation(client, csrf)
    headers = {**HEADER, "X-CSRF-Token": csrf}
    before = _usage()
    imported = client.post(
        "/panel/api/solarsanj/stage3",
        json={**_payload(), "conversation_id": conversation_id},
        headers=headers,
    )
    assert imported.status_code == 200
    assert _usage() == before
    project_id = imported.json()["project_id"]
    designed = client.post(
        "/panel/api/chat",
        json={
            "content": "طراحی سیستم خورشیدی را انجام بده",
            "conversation_id": conversation_id,
            "language": "fa",
            "client_turn_id": "stage3-design-turn",
        },
        headers=headers,
    )
    assert designed.status_code == 200
    body = designed.json()["orchestration"]
    assert body["mode"] == "engineering_result"
    assert body["collected_inputs"]["required_daily_energy_kwh"] == 80
    assert body["collected_inputs"]["peak_load_kw"] == 5
    assert body["input_origins"]["required_daily_energy_kwh"] == "solarsanj-stage3"
    assert "طراحی نهایی تأییدشده نیست" in body["assistant_message"]
    assert _usage() == before + 1
    analysis_id = body["analysis"]["id"]
    overridden = client.post(
        "/panel/api/chat",
        json={
            "content": "بار پیک ۲۰ کیلووات است. طراحی سیستم را تکرار کن",
            "conversation_id": conversation_id,
            "language": "fa",
            "client_turn_id": "stage3-override-turn",
        },
        headers=headers,
    )
    assert overridden.status_code == 200
    second = overridden.json()["orchestration"]
    assert second["collected_inputs"]["peak_load_kw"] == 20
    assert second["input_origins"]["peak_load_kw"] == "conversation-override"
    assert second["input_origins"]["required_daily_energy_kwh"] == "solarsanj-stage3"
    stored = client.get(f"/panel/api/projects/{project_id}", headers=HEADER)
    assert stored.status_code == 200
    assert stored.json()["external_snapshot"]["mapped_inputs"]["system_sizing"]["peak_load_kw"] == 5
    changed = client.post(
        "/panel/api/solarsanj/stage3",
        json={
            "conversation_id": conversation_id,
            "data_version": "2025-STEP3-V2",
            "summary": {"totalWh": 80000, "peakW": 7000, "hourlyProfile": [0] * 96},
        },
        headers=headers,
    )
    assert changed.status_code == 200
    assert changed.json()["changed"] is True
    assert any(item["field"] == "peak_load_kw" and item["previous"] == 5 and item["current"] == 7 for item in changed.json()["changes"])
    asked = client.post(
        "/panel/api/chat",
        json={
            "content": "تولید سالانه را حساب کن",
            "conversation_id": conversation_id,
            "language": "fa",
            "client_turn_id": "stage3-yield-question",
        },
        headers=headers,
    )
    assert asked.status_code == 200
    assert asked.json()["orchestration"]["mode"] == "clarification"
    assert asked.json()["orchestration"]["tool_id"] == "yield_estimate"
    assert "installed_dc_kwp" not in (asked.json()["orchestration"].get("collected_inputs") or {})
    assert _usage() == before + 2
    original = client.get(f"/panel/api/analyses/{analysis_id}", headers=HEADER)
    assert original.status_code == 200
    assert original.json()["inputs"]["peak_load_kw"] == 5
    assert original.json()["inputs"]["required_daily_energy_kwh"] == 80
