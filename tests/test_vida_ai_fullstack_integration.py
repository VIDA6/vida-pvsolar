"""Integration coverage for the corrected VIDA AI UI + chat orchestrator."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.panel.db import reset_ready_cache
from app.panel.ai_orchestrator import orchestrate
from app.panel.tool_registry import list_registry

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


def test_corrected_ui_assets_and_spa_routes(client):
    assert client.get("/vida-ui").status_code == 200
    assert "app.js" in client.get("/vida-ui").text
    assert client.get("/style.css").status_code == 200
    assert client.get("/app.js").status_code == 200
    assert client.get("/api-client.js").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/vida-ui/pricing").status_code == 200
    pricing = client.get("/vida-ui/pricing").text
    assert pricing  # shared shell; amounts are filled from the public plans API
    plans_js = client.get("/plans.js").text
    flows_js = client.get("/flows.js").text
    assert "loadPublicPlans" in flows_js
    assert "999" not in plans_js and "9900" not in plans_js and "29900" not in plans_js
    assert "7 day" not in plans_js.lower() and "7-day" not in plans_js.lower()
    assert "7900" not in plans_js  # no $79 one-time SKU in corrected catalog


def test_public_plans_exclude_trial_and_one_time(client, env):
    csrf = login(client, env)
    public = client.get("/panel/api/plans/public")
    assert public.status_code == 200
    body = public.json()
    assert body["trial_days"] == 0
    assert body["currency"] == "USD"
    assert "one_time" in body["excluded_skus"]
    keys = {plan["key"] for plan in body["plans"]}
    assert keys == {"monthly", "annual", "lifetime"}
    for plan in body["plans"]:
        assert plan["price_usd"] in {"9.99", "99.00", "299.00"}
    # Authenticated plans still work.
    assert client.get("/panel/api/plans", headers={**HEADER, "X-CSRF-Token": csrf}).status_code in {200, 403}


def test_tool_registry_lists_connected_engines(client, env):
    csrf = login(client, env)
    response = client.get("/panel/api/tools/registry", headers=HEADER)
    assert response.status_code == 200
    tools = response.json()["tools"]
    assert {row["tool_id"] for row in tools} >= {
        "system_sizing",
        "string_sizing",
        "bess_sizing",
        "yield_estimate",
        "financial_model",
        "cable_calculation",
    }
    assert all(row["execution_status"] == "LIVE" for row in tools)
    assert list_registry()


def test_orchestrator_clarifies_and_runs_without_llm_key(env):
    unclear = orchestrate(message="hello", execute=False)
    assert unclear["mode"] == "conversation"
    assert unclear["llm"]["status"]["enabled"] is False

    ready = orchestrate(message="Design a 50 kW solar PV system", execute=False)
    assert ready["mode"] == "ready_to_execute"
    assert ready["tool_id"] == "system_sizing"
    assert ready["collected_inputs"]

    result = orchestrate(message="Design a 50 kW solar PV system", execute=True)
    assert result["mode"] == "engineering_result"
    assert result["tables"]
    assert "API" not in (result["assistant_message"] or "")


def test_chat_requires_auth_and_subscription_for_tools(client, env, monkeypatch):
    denied = client.post("/panel/api/chat", json={"content": "Design a 50 kW system"}, headers=HEADER)
    assert denied.status_code == 401

    csrf = login(client, env)
    headers = {**HEADER, "X-CSRF-Token": csrf}
    # Without subscription, conversation guidance is allowed; paid execution is blocked.
    chat = client.post(
        "/panel/api/chat",
        json={"content": "What can you do?", "language": "en"},
        headers=headers,
    )
    assert chat.status_code == 200
    assert chat.json()["orchestration"]["mode"] == "conversation"

    blocked = client.post(
        "/panel/api/chat",
        json={"content": "Design a 50 kW solar PV system", "language": "en"},
        headers=headers,
    )
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "SUBSCRIPTION_REQUIRED"

    # Admin bypass via env.
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com")
    reset_ready_cache()
    allowed = client.post(
        "/panel/api/chat",
        json={"content": "Design a 50 kW solar PV system", "language": "en"},
        headers=headers,
    )
    assert allowed.status_code == 200
    body = allowed.json()
    assert body["orchestration"]["mode"] == "engineering_result"
    assert body["orchestration"]["tool_id"] == "system_sizing"
    assert body["conversation"]["messages"]


def test_status_exposes_llm_interface_without_secrets(client, env):
    status = client.get("/panel/api/status").json()
    assert status["llm"]["enabled"] is False
    assert status["llm"]["api_key_configured"] is False
    assert "api_key" not in status["llm"]
    assert status["ui"]["trial_offer_in_ui"] is False
    assert status["ui"]["one_time_project_sku_in_ui"] is False


def test_llm_key_is_not_guessed(monkeypatch, env):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.delenv("VIDA_AI_LLM_API_KEY", raising=False)
    from app.panel.llm_provider import provider_status

    status = provider_status()
    assert status["enabled"] is False
    assert "missing" in status["reason"].lower()


def test_conceptual_engineering_question_uses_scientific_chat(env, monkeypatch):
    from app.panel import llm_provider

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    calls = []

    def fake_completion(messages, **kwargs):
        calls.append((messages, kwargs))
        return "Exergy destruction is T0 times entropy generation."

    monkeypatch.setattr(llm_provider, "chat_completions", fake_completion)
    result = orchestrate(message="Explain exergy destruction in a turbine", execute=False)
    assert result["mode"] == "conversation"
    assert result["tool_id"] is None
    assert result["llm"]["used"] is True
    assert "entropy generation" in result["assistant_message"]
    assert len(calls) == 1
    assert calls[0][0][0]["role"] == "system"


def test_conceptual_pv_question_does_not_run_sizing_tool(env):
    result = orchestrate(message="تفاوت پنل مونوکریستال و پلی‌کریستال چیست؟", execute=False)
    assert result["mode"] == "conversation"
    assert result["tool_id"] is None
    assert result["llm"]["used"] is False


def test_hybrid_interpretation_uses_real_tool_output(env, monkeypatch):
    from app.panel import chat_service, llm_provider

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    captured = []

    def fake_completion(messages, **kwargs):
        captured.append(messages)
        return "Calculated energy is 123 kWh under the supplied assumptions."

    monkeypatch.setattr(llm_provider, "chat_completions", fake_completion)
    answer, used = chat_service._hybrid_interpretation(
        question="Interpret the result",
        tool_id="yield_estimate",
        inputs={"capacity_kw": 10},
        result={"energy_kwh": 123},
        language="en",
        history=[],
        fallback="Deterministic summary",
    )
    assert used is True
    assert "123 kWh" in answer
    assert '"energy_kwh": 123' in captured[0][1]["content"]


def test_hybrid_falls_back_on_provider_error(env, monkeypatch):
    from app.panel import chat_service, llm_provider
    from app.panel.errors import PanelError

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")

    def broken_provider(*args, **kwargs):
        raise PanelError(502, "LLM_PROVIDER_ERROR", "provider failed")

    monkeypatch.setattr(llm_provider, "chat_completions", broken_provider)
    answer, used = chat_service._hybrid_interpretation(
        question="Explain",
        tool_id="yield_estimate",
        inputs={},
        result={"energy_kwh": 123},
        language="en",
        history=[],
        fallback="Verified deterministic result",
    )
    assert used is False
    assert answer == "Verified deterministic result"
