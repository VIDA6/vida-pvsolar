"""Model-output contract for the 50 kW → خالص → تهران dialogue.

Mock tests drive the parser and the chat API. A live provider call is skipped
unless VIDA_AI_LLM_API_KEY is present, and it is reported separately.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.panel.db import reset_ready_cache
from app.panel.errors import PanelError

HEADER = {"X-VIDA-Panel": "1"}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "test-secret-value")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("VIDA_AI_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("VIDA_AI_LLM_API_KEY", raising=False)
    monkeypatch.delenv("VIDA_PANEL_ADMIN_EMAILS", raising=False)
    reset_ready_cache()
    return tmp_path


@pytest.fixture()
def client(env):
    return TestClient(app)


def _code(env: Path, email: str) -> str:
    return (env / "outbox" / f"{email}.txt").read_text(encoding="utf-8").strip()


def login(client: TestClient, env: Path, email: str = "engineer@example.com") -> str:
    assert client.post("/panel/api/auth/email/request", json={"email": email}, headers=HEADER).status_code == 202
    verified = client.post(
        "/panel/api/auth/email/verify",
        json={"email": email, "code": _code(env, email)},
        headers=HEADER,
    )
    assert verified.status_code == 200
    return verified.json()["csrf_token"]


def _admin_headers(client, env, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com")
    reset_ready_cache()
    return {**HEADER, "X-CSRF-Token": login(client, env)}


def _usage_count(env: Path) -> int:
    import sqlite3

    connection = sqlite3.connect(env / "panel.sqlite3")
    try:
        return connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0]
    finally:
        connection.close()


class _Response:
    def __init__(self, body, status_code=200):
        self._body = body
        self.status_code = status_code

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


def _enable_responses(monkeypatch, body):
    from app.panel import llm_provider

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-6-astra")
    monkeypatch.setenv("VIDA_AI_LLM_BASE_URL", "https://api.openai.com/v1")

    class Client:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers, json):
            assert url.endswith("/responses")
            assert headers["Authorization"] == "Bearer sk-test-placeholder"
            return _Response(body)

    monkeypatch.setattr(llm_provider.httpx, "Client", Client)


def test_response_shapes_stay_distinct(monkeypatch, caplog):
    from app.panel import llm_provider

    secret = "sk-test-placeholder"
    persian = "آیا ۵۰ کیلووات ظرفیت DC پنل است یا خروجی AC اینورتر، و محل نصب کجاست؟"
    _enable_responses(monkeypatch, {
        "status": "completed",
        "output": [{"type": "message", "role": "assistant", "content": [
            {"type": "output_text", "text": persian, "annotations": []},
        ]}],
        "output_text": persian,
    })
    with caplog.at_level("INFO", logger="vida.llm"):
        parsed = llm_provider.complete_chat(
            [{"role": "user", "content": "Design a 50 kW solar PV system."}],
            tools=[{"type": "function", "function": {"name": "system_sizing", "parameters": {"type": "object"}}}],
        )
    assert parsed["content"] == persian
    assert parsed["tool_calls"] == []
    assert secret not in caplog.text
    assert "output_text" in caplog.text

    _enable_responses(monkeypatch, {
        "status": "completed",
        "output": [{"type": "function_call", "name": "yield_estimate", "call_id": "call_1", "arguments": "{\"installed_dc_kwp\":80}"}],
    })
    tool = llm_provider.complete_chat(
        [{"role": "user", "content": "حساب کن"}],
        tools=[{"type": "function", "function": {"name": "yield_estimate", "parameters": {"type": "object"}}}],
    )
    assert tool["tool_calls"][0]["name"] == "yield_estimate"
    assert tool["tool_calls"][0]["arguments"]["installed_dc_kwp"] == 80

    _enable_responses(monkeypatch, {
        "status": "completed",
        "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "private refusal text"}]}],
    })
    caplog.clear()
    with caplog.at_level("INFO", logger="vida.llm"):
        with pytest.raises(PanelError) as refused:
            llm_provider.complete_chat(
                [{"role": "user", "content": "حساب کن"}],
                tools=[{"type": "function", "function": {"name": "system_sizing", "parameters": {"type": "object"}}}],
            )
    assert refused.value.code == "LLM_RESPONSE_REFUSED"
    assert refused.value.message == "مدل از دادن پاسخ خودداری کرد. این خودداری نتیجه محاسبه نیست."
    assert "private refusal text" not in caplog.text
    assert "مدل پاسخ نداد" not in refused.value.message

    _enable_responses(monkeypatch, {
        "status": "incomplete",
        "incomplete_details": {"reason": "max_output_tokens"},
        "output": [
            {"type": "reasoning", "summary": []},
            {"type": "function_call", "status": "incomplete", "name": "system_sizing", "call_id": "call_x", "arguments": "{truncated"},
        ],
    })
    with pytest.raises(PanelError) as incomplete:
        llm_provider.complete_chat(
            [{"role": "user", "content": "حساب کن"}],
            tools=[{"type": "function", "function": {"name": "system_sizing", "parameters": {"type": "object"}}}],
        )
    assert incomplete.value.code == "LLM_RESPONSE_INCOMPLETE"
    assert incomplete.value.message == "پاسخ مدل ناقص بود و قابل پردازش نیست."

    _enable_responses(monkeypatch, json.JSONDecodeError("bad", "x", 0))
    with pytest.raises(PanelError) as invalid:
        llm_provider.complete_chat(
            [{"role": "user", "content": "حساب کن"}],
            tools=[{"type": "function", "function": {"name": "system_sizing", "parameters": {"type": "object"}}}],
        )
    assert invalid.value.code == "LLM_RESPONSE_INVALID"
    assert invalid.value.message == "پاسخ مدل قابل پردازش نبود."

    _enable_responses(monkeypatch, {
        "status": "failed",
        "output": [],
    })
    with pytest.raises(PanelError) as silent:
        llm_provider.complete_chat(
            [{"role": "user", "content": "حساب کن"}],
            tools=[{"type": "function", "function": {"name": "system_sizing", "parameters": {"type": "object"}}}],
        )
    assert silent.value.code == "LLM_NO_OUTPUT"
    assert silent.value.message == "مدل پاسخ نداد."


def test_prose_json_is_not_a_tool_call(monkeypatch):
    from app.panel import llm_provider

    prose = '{"name":"system_sizing","arguments":{"peak_load_kw":50}}'
    _enable_responses(monkeypatch, {
        "status": "completed",
        "output": [{"type": "message", "content": [{"type": "output_text", "text": prose}]}],
    })
    parsed = llm_provider.complete_chat(
        [{"role": "user", "content": "Design a 50 kW solar PV system."}],
        tools=[{"type": "function", "function": {"name": "system_sizing", "parameters": {"type": "object"}}}],
    )
    assert parsed["tool_calls"] == []
    assert parsed["content"] == prose


def test_screenshot_dialogue_records_tehran_and_does_not_confirm_ac(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    calls = {"n": 0}

    def respond(messages, **kwargs):
        calls["n"] += 1
        user_text = messages[-1]["content"]
        if user_text == "تهران":
            return {
                "content": "محل نصب تهران ثبت شد. منظورتان ۵۰ کیلووات توان خالص AC در نقطه تحویل برق است.",
                "tool_calls": [{
                    "id": "call-tehran",
                    "name": "system_sizing",
                    "arguments": {"peak_load_kw": 50},
                }],
            }
        if "خالص" in user_text:
            return {
                "content": "منظورتان ۵۰ کیلووات توان خالص AC در نقطه تحویل برق است و محل نصب کدام شهر است؟",
                "tool_calls": [{
                    "id": "call-net",
                    "name": "system_sizing",
                    "arguments": {"peak_load_kw": 50},
                }],
            }
        return {
            "content": "I will treat 50 kW as AC inverter output.",
            "tool_calls": [{
                "id": "call-design",
                "name": "system_sizing",
                "arguments": {"peak_load_kw": 50},
            }],
        }

    from app.panel import llm_provider

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-6-astra")
    monkeypatch.setattr(llm_provider, "complete_chat", respond)

    first = client.post(
        "/panel/api/chat",
        json={"content": "Design a 50 kW solar PV system.", "language": "fa", "client_turn_id": "pv50-turn-0001"},
        headers=headers,
    )
    assert first.status_code == 200, first.text
    conversation_id = first.json()["conversation"]["id"]
    assert "توان خالص" not in first.json()["orchestration"]["assistant_message"]
    assert "DC" in first.json()["orchestration"]["assistant_message"]
    assert "AC" in first.json()["orchestration"]["assistant_message"]
    assert first.json()["orchestration"]["analysis"] is None

    second = client.post(
        "/panel/api/chat",
        json={
            "content": "50 کیلو خالص",
            "conversation_id": conversation_id,
            "language": "fa",
            "client_turn_id": "pv50-turn-0002",
        },
        headers=headers,
    )
    assert second.status_code == 200, second.text
    second_text = second.json()["orchestration"]["assistant_message"]
    assert "خالص" in second_text
    assert "توان خالص" not in second_text
    assert "منظورتان" not in second_text
    assert second.json()["orchestration"]["facts"]["power_basis"] is None
    assert second.json()["orchestration"]["facts"]["location"] is None
    assert second.json()["orchestration"]["collected_inputs"] == {}

    third = client.post(
        "/panel/api/chat",
        json={
            "content": "تهران",
            "conversation_id": conversation_id,
            "language": "fa",
            "client_turn_id": "pv50-turn-0003",
        },
        headers=headers,
    )
    assert third.status_code == 200, third.text
    body = third.json()
    answer = body["orchestration"]["assistant_message"]
    assert answer.startswith("محل نصب تهران ثبت شد.")
    assert "هنوز مشخص نیست" in answer
    assert "DC" in answer and "AC" in answer
    assert "توان خالص" not in answer
    assert body["orchestration"]["mode"] == "clarification"
    assert body["orchestration"]["tool_id"] is None
    assert body["orchestration"]["analysis"] is None
    assert body["orchestration"]["facts"]["location"] == "تهران"
    assert body["orchestration"]["facts"]["power_basis"] is None
    assert body["orchestration"]["collected_inputs"] == {}
    messages = body["conversation"]["messages"]
    assert [item["content"] for item in messages if item["role"] == "user"] == [
        "Design a 50 kW solar PV system.",
        "50 کیلو خالص",
        "تهران",
    ]
    assert _usage_count(env) == before
    assert calls["n"] == 3

    replay = client.post(
        "/panel/api/chat",
        json={
            "content": "تهران",
            "conversation_id": conversation_id,
            "language": "fa",
            "client_turn_id": "pv50-turn-0003",
        },
        headers=headers,
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["orchestration"]["assistant_message"] == answer
    assert calls["n"] == 3
    assert _usage_count(env) == before
    stored = client.get(f"/panel/api/conversations/{conversation_id}", headers=headers)
    user_rows = [item for item in stored.json()["messages"] if item["role"] == "user" and item["content"] == "تهران"]
    assert len(user_rows) == 1


def test_prior_model_sentence_is_not_user_confirmation():
    from app.panel.ai_orchestrator import _pv_basis_facts

    history = [
        {"role": "user", "content": "Design a 50 kW solar PV system."},
        {"role": "assistant", "content": "Does 50 kW mean DC panel capacity or AC inverter output, and where will the system be installed?"},
        {"role": "user", "content": "50 کیلو خالص"},
        {"role": "assistant", "content": "منظورتان ۵۰ کیلووات توان خالص AC در نقطه تحویل برق است و محل نصب کدام شهر است؟"},
    ]
    facts = _pv_basis_facts(history, "تهران")
    assert facts["location"] == "تهران"
    assert facts["power_basis"] is None
    assert facts["stated_kw"] == 50


def test_retry_after_unprocessable_response_does_not_duplicate_or_charge(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    calls = {"n": 0}
    created = client.post("/panel/api/conversations", json={"title": "retry"}, headers=headers)
    conversation_id = created.json()["id"]

    def respond(messages, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise PanelError(502, "LLM_RESPONSE_INVALID", "پاسخ مدل قابل پردازش نبود.")
        return {"content": "بازه را بگویید.", "tool_calls": []}

    from app.panel import llm_provider

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(llm_provider, "complete_chat", respond)
    payload = {
        "content": "کابل را حساب کن",
        "conversation_id": conversation_id,
        "language": "fa",
        "client_turn_id": "retry-parse-01",
    }
    failed = client.post("/panel/api/chat", json=payload, headers=headers)
    assert failed.status_code == 502
    assert failed.json()["code"] == "LLM_RESPONSE_INVALID"
    assert failed.json()["message"] == "پاسخ مدل قابل پردازش نبود."
    assert "مدل پاسخ نداد" not in failed.json()["message"]
    stored = client.get(f"/panel/api/conversations/{conversation_id}", headers=headers)
    assert stored.json()["messages"] == []
    assert _usage_count(env) == before

    recovered = client.post("/panel/api/chat", json=payload, headers=headers)
    assert recovered.status_code == 200, recovered.text
    again = client.post("/panel/api/chat", json=payload, headers=headers)
    assert again.status_code == 200, again.text
    messages = again.json()["conversation"]["messages"]
    assert [item["content"] for item in messages if item["role"] == "user"] == ["کابل را حساب کن"]
    assert calls["n"] == 2
    assert _usage_count(env) == before
    assert again.json()["orchestration"]["analysis"] is None


def test_explicit_dc_after_the_question_is_a_normal_reply(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)

    def respond(messages, **kwargs):
        if messages[-1]["content"] == "ظرفیت DC پنل است":
            return {"content": "ظرفیت DC پنل ثبت شد. انرژی روزانه را هم بگویید.", "tool_calls": []}
        return {
            "content": "ignored",
            "tool_calls": [{"id": "call-1", "name": "system_sizing", "arguments": {"peak_load_kw": 50}}],
        }

    from app.panel import llm_provider

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(llm_provider, "complete_chat", respond)
    opened = client.post(
        "/panel/api/chat",
        json={"content": "Design a 50 kW solar PV system.", "language": "fa", "client_turn_id": "dc-open-0001"},
        headers=headers,
    )
    assert opened.status_code == 200, opened.text
    follow = client.post(
        "/panel/api/chat",
        json={
            "content": "ظرفیت DC پنل است",
            "conversation_id": opened.json()["conversation"]["id"],
            "language": "fa",
            "client_turn_id": "dc-follow-001",
        },
        headers=headers,
    )
    assert follow.status_code == 200, follow.text
    assert follow.json()["orchestration"]["assistant_message"] == "ظرفیت DC پنل ثبت شد. انرژی روزانه را هم بگویید."
    assert follow.json()["orchestration"]["analysis"] is None
    assert _usage_count(env) == before


def test_a_later_yield_request_is_not_held_by_the_open_power_question(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)

    def respond(messages, **kwargs):
        if "تولید سالانه" in messages[-1]["content"]:
            return {
                "content": "",
                "tool_calls": [{
                    "id": "call-yield",
                    "name": "yield_estimate",
                    "arguments": {"installed_dc_kwp": 80, "annual_specific_yield_kwh_per_kwp": 1500},
                }],
            }
        return {"content": "ignored", "tool_calls": []}

    from app.panel import llm_provider

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(llm_provider, "complete_chat", respond)
    opened = client.post(
        "/panel/api/chat",
        json={"content": "Design a 50 kW solar PV system.", "language": "fa", "client_turn_id": "yield-open-01"},
        headers=headers,
    )
    assert opened.status_code == 200, opened.text
    follow = client.post(
        "/panel/api/chat",
        json={
            "content": "تولید سالانه را حساب کن. installed_dc_kwp: 80; annual_specific_yield_kwh_per_kwp: 1500",
            "conversation_id": opened.json()["conversation"]["id"],
            "language": "fa",
            "client_turn_id": "yield-next-01",
        },
        headers=headers,
    )
    assert follow.status_code == 200, follow.text
    assert follow.json()["orchestration"]["tool_id"] == "yield_estimate"
    assert follow.json()["orchestration"]["mode"] == "engineering_result"
    assert _usage_count(env) == before + 1


def test_error_copy_separates_silence_from_an_unprocessable_response():
    text = Path("frontend/vida-ui/vida-chat.js").read_text(encoding="utf-8")
    provider_line = next(line for line in text.splitlines() if "LLM_PROVIDER_ERROR" in line)
    assert "LLM_RESPONSE_INVALID" not in provider_line
    assert "LLM_RESPONSE_REFUSED" not in provider_line
    assert "LLM_RESPONSE_INCOMPLETE" not in provider_line
    assert "پاسخ مدل قابل پردازش نبود" in text
    assert "مدل پاسخ نداد" in text


@pytest.mark.skipif(
    not os.getenv("VIDA_AI_LLM_API_KEY"),
    reason="live provider key is not configured in this environment",
)
def test_live_provider_tehran_turn():
    """Not a mock. Runs only when a real key is configured. Never prints the key."""
    from app.panel import llm_provider
    from app.panel.ai_orchestrator import orchestrate

    result = orchestrate(
        message="تهران",
        history=[
            {"role": "user", "content": "Design a 50 kW solar PV system."},
            {"role": "assistant", "content": "آیا ۵۰ کیلووات ظرفیت DC پنل است یا خروجی AC اینورتر و محل نصب کجاست؟"},
            {"role": "user", "content": "50 کیلو خالص"},
            {"role": "assistant", "content": "منظورتان ۵۰ کیلووات توان خالص AC در نقطه تحویل برق است و محل نصب کدام شهر است؟"},
        ],
        language_hint="fa",
        execute=False,
    )
    assert result["facts"]["location"] == "تهران"
    assert result["facts"]["power_basis"] is None
    assert result["analysis"] is None
    assert "توان خالص" not in result["assistant_message"]
    assert llm_provider.provider_status()["api_key_configured"] is True
