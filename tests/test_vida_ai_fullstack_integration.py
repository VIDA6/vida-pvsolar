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
    assert "loadPublicPlans" not in flows_js
    assert "ویدا برای همه رایگان است" not in flows_js
    assert "خرید، تمدید اشتراک و سهمیهٔ پولی حذف شده‌اند" not in flows_js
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
    assert keys == set()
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


def test_chat_requires_auth_but_no_subscription_for_tools(client, env, monkeypatch):
    denied = client.post("/panel/api/chat", json={"content": "Design a 50 kW system"}, headers=HEADER)
    assert denied.status_code == 401

    csrf = login(client, env)
    headers = {**HEADER, "X-CSRF-Token": csrf}
    # Authenticated conversation and calculations are free.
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
    assert blocked.status_code == 200
    assert blocked.json()["orchestration"]["mode"] == "engineering_result"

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


def _usage_count(env: Path) -> int:
    import sqlite3

    connection = sqlite3.connect(env / "panel.sqlite3")
    try:
        return connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0]
    finally:
        connection.close()


def _admin_headers(client, env, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com")
    reset_ready_cache()
    csrf = login(client, env)
    return {**HEADER, "X-CSRF-Token": csrf}


def test_chat_without_tool_does_not_charge_and_followup_keeps_inputs(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    conceptual = client.post(
        "/panel/api/chat",
        json={"content": "What is specific yield?", "language": "en", "client_turn_id": "concept-turn-01"},
        headers=headers,
    )
    assert conceptual.status_code == 200
    assert conceptual.json()["orchestration"]["mode"] == "conversation"
    assert _usage_count(env) == before

    started = client.post(
        "/panel/api/chat",
        json={"content": "Estimate the annual generation", "language": "en"},
        headers=headers,
    )
    assert started.status_code == 200
    body = started.json()
    assert body["orchestration"]["mode"] == "clarification"
    assert body["orchestration"]["tool_id"] == "yield_estimate"
    assert _usage_count(env) == before
    conversation_id = body["conversation"]["id"]
    completed = client.post(
        "/panel/api/chat",
        json={
            "content": "installed_dc_kwp: 80",
            "conversation_id": conversation_id,
            "language": "en",
            "client_turn_id": "yield-follow-01",
        },
        headers=headers,
    )
    assert completed.status_code == 200, completed.text
    done = completed.json()
    assert done["orchestration"]["mode"] == "engineering_result"
    assert done["orchestration"]["tool_id"] == "yield_estimate"
    assert done["orchestration"]["collected_inputs"]["installed_dc_kwp"] == 80
    assert _usage_count(env) == before + 1
    saved = client.get(f"/panel/api/conversations/{conversation_id}", headers=headers)
    assert saved.status_code == 200
    assert any(item["role"] == "assistant" and item.get("meta", {}).get("mode") == "engineering_result" for item in saved.json()["messages"])


def test_chat_turn_retry_does_not_charge_twice(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    created = client.post("/panel/api/conversations", json={"title": "Retry"}, headers=headers)
    assert created.status_code == 200
    payload = {
        "content": "Design a 50 kW solar PV system",
        "language": "en",
        "conversation_id": created.json()["id"],
        "client_turn_id": "system-turn-01",
    }
    first = client.post("/panel/api/chat", json=payload, headers=headers)
    second = client.post("/panel/api/chat", json=payload, headers=headers)
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["orchestration"]["analysis"]["id"] == second.json()["orchestration"]["analysis"]["id"]
    assert len(second.json()["conversation"]["messages"]) == len(first.json()["conversation"]["messages"]) == 2
    assert _usage_count(env) == before + 1


def test_each_connected_tool_runs_from_chat(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    prompts = {
        "system_sizing": "Design a 50 kW solar PV system",
        "string_sizing": (
            "string layout module.voc_v: 49.5; module.vmp_v: 41.2; module.isc_a: 13.9; "
            "module.imp_a: 13.2; module.power_w: 540; inverter.max_dc_voltage_v: 1100; "
            "inverter.mppt_min_voltage_v: 200; inverter.mppt_max_voltage_v: 1000; "
            "inverter.max_input_current_a: 30; inverter.ac_nominal_power_kw: 10; "
            "minimum_cell_temperature_c: -10; maximum_cell_temperature_c: 70; "
            "modules_per_string: 18; parallel_strings: 2"
        ),
        "bess_sizing": (
            "battery storage required_energy_kwh: 40; autonomy_hours: 8; peak_power_kw: 10; "
            "usable_dod: 0.9; discharge_efficiency: 0.95; battery_module_energy_kwh: 5"
        ),
        "yield_estimate": "yield estimate installed_dc_kwp: 100; annual_specific_yield_kwh_per_kwp: 1500",
        "financial_model": (
            "financial model capex: 100000; annual_opex: 1000; annual_generation_kwh: 15000; "
            "electricity_value_per_kwh: 0.2; currency: USD; revenue_escalation_fraction: 0; "
            "opex_escalation_fraction: 0; degradation_fraction: 0.005; discount_rate: 0.1; "
            "project_life_years: 5"
        ),
        "cable_calculation": (
            "cable voltage drop cable_id: feeder; one_way_length_m: 50; section_mm2: 10; "
            "resistivity_ohm_mm2_per_m: 0.0175; resistance_temperature_coefficient_per_c: 0.004; "
            "conductor_temperature_c: 70; reference_temperature_c: 20; current_a: 10; voltage_v: 500; "
            "circuit: DC_TWO_WIRE; source: datasheet"
        ),
    }
    for tool_id, content in prompts.items():
        response = client.post(
            "/panel/api/chat",
            json={"content": content, "language": "en", "client_turn_id": f"{tool_id}-run-0001"},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        body = response.json()["orchestration"]
        assert body["mode"] == "engineering_result", (tool_id, body["mode"], body.get("assistant_message"))
        assert body["tool_id"] == tool_id
        assert body["analysis"]["id"]


def test_invalid_tool_input_is_not_a_successful_result(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    content = (
        "cable voltage drop cable_id: feeder; one_way_length_m: -1; section_mm2: 10; "
        "resistivity_ohm_mm2_per_m: 0.0175; resistance_temperature_coefficient_per_c: 0.004; "
        "conductor_temperature_c: 70; reference_temperature_c: 20; current_a: 10; voltage_v: 500; "
        "circuit: DC_TWO_WIRE; source: datasheet"
    )
    failed = client.post(
        "/panel/api/chat",
        json={"content": content, "language": "en", "client_turn_id": "cable-bad-0001"},
        headers=headers,
    )
    assert failed.status_code == 422
    assert failed.json()["code"] == "INPUT_INVALID"
    assert _usage_count(env) == before
    again = client.post(
        "/panel/api/chat",
        json={"content": content, "language": "en", "client_turn_id": "cable-bad-0001"},
        headers=headers,
    )
    assert again.status_code == 422
    assert _usage_count(env) == before


def test_conversation_is_not_visible_to_another_user(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    created = client.post(
        "/panel/api/chat",
        json={"content": "What can you do?", "language": "en"},
        headers=headers,
    )
    assert created.status_code == 200
    conversation_id = created.json()["conversation"]["id"]
    stranger = TestClient(app)
    stranger_headers = {**HEADER, "X-CSRF-Token": login(stranger, env, "stranger@example.com")}
    hidden = stranger.get(f"/panel/api/conversations/{conversation_id}", headers=stranger_headers)
    assert hidden.status_code == 404
    assert hidden.json()["code"] == "CONVERSATION_NOT_FOUND"
    own_list = stranger.get("/panel/api/conversations", headers=stranger_headers)
    assert conversation_id not in {item["id"] for item in own_list.json()["conversations"]}


def _enable_mock_model(monkeypatch, responder):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-test")
    from app.panel import llm_provider

    monkeypatch.setattr(llm_provider, "complete_chat", responder)


def test_persian_lesson_does_not_run_a_tool_or_charge(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)

    def respond(messages, **kwargs):
        assert kwargs.get("tools") is None
        return {"content": "بازده ویژه، انرژی خالص سالانه به‌ازای هر کیلووات‌پیک نصب‌شده است.", "tool_calls": []}

    from app.panel import llm_provider
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(llm_provider, "chat_completions", lambda messages, **kwargs: respond(messages, **kwargs)["content"])
    response = client.post(
        "/panel/api/chat",
        json={"content": "بازده ویژه چیست؟", "language": "fa", "client_turn_id": "lesson-fa-0001"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["orchestration"]["mode"] == "conversation"
    assert body["orchestration"]["tool_id"] is None
    assert "بازده ویژه" in body["orchestration"]["assistant_message"]
    assert "sk-test-placeholder" not in response.text
    assert _usage_count(env) == before


def test_model_asks_then_runs_the_real_tool_with_persian_digits(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    calls = {"n": 0}

    def respond(messages, **kwargs):
        calls["n"] += 1
        names = {tool["function"]["name"] for tool in kwargs["tools"]}
        assert {
            "system_sizing", "string_sizing", "bess_sizing", "yield_estimate", "financial_model", "cable_calculation",
        } <= names
        assert names <= {
            "system_sizing", "string_sizing", "bess_sizing", "yield_estimate", "financial_model", "cable_calculation",
            "equipment_search", "read_web_source", "read_project_loads",
        }
        user_text = messages[-1]["content"]
        if "۸۰" in user_text or "80" in user_text:
            return {
                "content": "",
                "tool_calls": [{
                    "id": "call-2",
                    "name": "yield_estimate",
                    "arguments": {
                        "installed_dc_kwp": "۸۰٫۵",
                        "annual_specific_yield_kwh_per_kwp": 1500,
                        "user_id": "someone-else",
                        "project_id": "foreign-project",
                    },
                }],
            }
        return {
            "content": "توان نصب‌شده را به کیلووات‌پیک بگویید.",
            "tool_calls": [{"id": "call-1", "name": "yield_estimate", "arguments": {}}],
        }

    _enable_mock_model(monkeypatch, respond)
    started = client.post(
        "/panel/api/chat",
        json={"content": "تولید سالانه را حساب کن", "language": "fa", "client_turn_id": "yield-ask-0001"},
        headers=headers,
    )
    assert started.status_code == 200, started.text
    first = started.json()
    assert first["orchestration"]["mode"] == "clarification"
    assert first["orchestration"]["tool_id"] == "yield_estimate"
    assert _usage_count(env) == before
    conversation_id = first["conversation"]["id"]
    done = client.post(
        "/panel/api/chat",
        json={
            "content": "توان ۸۰٫۵ کیلووات‌پیک است و بازده ویژه ۱۵۰۰ کیلووات‌ساعت بر کیلووات‌پیک",
            "conversation_id": conversation_id,
            "language": "fa",
            "client_turn_id": "yield-run-0001",
        },
        headers=headers,
    )
    assert done.status_code == 200, done.text
    body = done.json()["orchestration"]
    assert body["mode"] == "engineering_result"
    assert body["collected_inputs"]["installed_dc_kwp"] == 80.5
    assert body["collected_inputs"]["annual_specific_yield_kwh_per_kwp"] == 1500
    assert "user_id" not in body["collected_inputs"]
    assert "project_id" not in body["collected_inputs"]
    annual = body["analysis"]["result"]["result"]["annual_energy_kwh"]
    assert annual == 80.5 * 1500
    analysis_id = body["analysis"]["id"]
    report = client.get(f"/panel/api/analyses/{analysis_id}/report", headers=headers)
    assert report.status_code == 200
    assert str(int(annual)) in report.text
    assert _usage_count(env) == before + 1
    stranger = TestClient(app)
    stranger_headers = {**HEADER, "X-CSRF-Token": login(stranger, env, "other-model@example.com")}
    assert stranger.get(f"/panel/api/conversations/{conversation_id}", headers=stranger_headers).status_code == 404
    assert stranger.get(f"/panel/api/analyses/{analysis_id}/report", headers=stranger_headers).status_code == 404
    stranger.close()


def test_model_errors_invalid_arguments_and_replay(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    from app.panel.errors import PanelError

    def provider_error(messages, **kwargs):
        raise PanelError(502, "LLM_PROVIDER_ERROR", "ارائه‌دهنده مدل درخواست را نپذیرفت.")

    _enable_mock_model(monkeypatch, provider_error)
    failed = client.post(
        "/panel/api/chat",
        json={"content": "تولید سالانه را حساب کن", "language": "fa", "client_turn_id": "model-err-0001"},
        headers=headers,
    )
    assert failed.status_code == 502
    assert failed.json()["code"] == "LLM_PROVIDER_ERROR"
    assert "sk-test-placeholder" not in failed.text
    assert _usage_count(env) == before

    def timeout_once(messages, **kwargs):
        raise PanelError(504, "LLM_TIMEOUT", "مهلت پاسخ مدل تمام شد. دوباره تلاش کنید.")

    _enable_mock_model(monkeypatch, timeout_once)
    timed = client.post(
        "/panel/api/chat",
        json={"content": "تولید سالانه را حساب کن", "language": "fa", "client_turn_id": "model-timeout-01"},
        headers=headers,
    )
    assert timed.status_code == 504
    assert timed.json()["code"] == "LLM_TIMEOUT"
    assert _usage_count(env) == before

    calls = {"n": 0}

    def cable(messages, **kwargs):
        calls["n"] += 1
        return {
            "content": "",
            "tool_calls": [{
                "id": "cable-1",
                "name": "cable_calculation",
                "arguments": {
                    "cable_id": "feeder",
                    "one_way_length_m": -1,
                    "section_mm2": 10,
                    "resistivity_ohm_mm2_per_m": 0.0175,
                    "resistance_temperature_coefficient_per_c": 0.004,
                    "conductor_temperature_c": 70,
                    "reference_temperature_c": 20,
                    "current_a": 10,
                    "voltage_v": 500,
                    "circuit": "DC_TWO_WIRE",
                    "source": "datasheet",
                },
            }],
        }

    _enable_mock_model(monkeypatch, cable)
    content = (
        "cable voltage drop cable_id: feeder; one_way_length_m: -1; section_mm2: 10; "
        "resistivity_ohm_mm2_per_m: 0.0175; resistance_temperature_coefficient_per_c: 0.004; "
        "conductor_temperature_c: 70; reference_temperature_c: 20; current_a: 10; voltage_v: 500; "
        "circuit: DC_TWO_WIRE; source: datasheet"
    )
    invalid = client.post(
        "/panel/api/chat",
        json={"content": content, "language": "en", "client_turn_id": "model-cable-0001"},
        headers=headers,
    )
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "INPUT_INVALID"
    assert _usage_count(env) == before

    def yield_call(messages, **kwargs):
        if kwargs.get("tools"):
            calls["n"] += 1
        return {
            "content": "",
            "tool_calls": [{
                "id": "yield-1",
                "name": "yield_estimate",
                "arguments": {"installed_dc_kwp": 100, "annual_specific_yield_kwh_per_kwp": 1500},
            }],
        }

    calls["n"] = 0
    _enable_mock_model(monkeypatch, yield_call)
    created = client.post("/panel/api/conversations", json={"title": "Replay"}, headers=headers)
    assert created.status_code == 200
    payload = {
        "content": "yield estimate installed_dc_kwp: 100; annual_specific_yield_kwh_per_kwp: 1500",
        "language": "en",
        "conversation_id": created.json()["id"],
        "client_turn_id": "model-replay-001",
    }
    first = client.post("/panel/api/chat", json=payload, headers=headers)
    second = client.post("/panel/api/chat", json=payload, headers=headers)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["orchestration"]["analysis"]["id"] == second.json()["orchestration"]["analysis"]["id"]
    assert calls["n"] == 1
    assert _usage_count(env) == before + 1


def test_openai_timeout_and_model_name_do_not_leak_the_key(monkeypatch):
    import httpx
    from app.panel import llm_provider
    from app.panel.errors import PanelError

    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-live-looking-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-test-model")
    monkeypatch.setenv("VIDA_AI_LLM_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("VIDA_AI_LLM_TIMEOUT_SECONDS", "8")

    class TimeoutClient:
        def __init__(self, timeout):
            assert timeout == 8
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, headers, json):
            assert url == "https://api.openai.com/v1/chat/completions"
            assert json["model"] == "gpt-test-model"
            assert headers["Authorization"] == "Bearer sk-live-looking-placeholder"
            raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(llm_provider.httpx, "Client", TimeoutClient)
    with pytest.raises(PanelError) as caught:
        llm_provider.complete_chat([{"role": "user", "content": "سلام"}])
    assert caught.value.code == "LLM_TIMEOUT"
    assert "sk-live-looking-placeholder" not in caught.value.message
    status = llm_provider.provider_status()
    assert status["model"] == "gpt-test-model"
    assert status["api_key_configured"] is True
    assert "api_key" not in status
    assert "sk-live-looking-placeholder" not in str(status)


def test_gpt6_astra_omits_temperature_and_uses_responses_for_tools(monkeypatch, caplog):
    from app.panel import llm_provider
    from app.panel.errors import PanelError

    secret = "sk-live-looking-placeholder"
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", secret)
    monkeypatch.setenv("VIDA_AI_LLM_BASE_URL", "https://api.openai.com/v1")
    seen = []

    class Client:
        def __init__(self, timeout):
            assert timeout == 30
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, headers, json):
            seen.append((url, json, headers["Authorization"]))
            if url.endswith("/responses"):
                return _FakeResponse(200, {"output": [{
                    "type": "function_call",
                    "name": "yield_estimate",
                    "call_id": "call_1",
                    "arguments": "{}",
                }]})
            if json.get("model") == "gpt-4o-mini":
                return _FakeResponse(200, {"choices": [{"message": {"content": "ok", "tool_calls": []}}]})
            return _FakeResponse(400, {"error": {
                "message": f"rejected {secret}",
                "type": "invalid_request_error",
                "code": "unsupported_parameter",
                "param": "temperature",
            }})

    monkeypatch.setattr(llm_provider.httpx, "Client", Client)
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-6-astra")
    with caplog.at_level("WARNING", logger="vida.llm"):
        with pytest.raises(PanelError) as caught:
            llm_provider.complete_chat([{"role": "user", "content": "سلام"}])
    assert caught.value.code == "LLM_REQUEST_REJECTED"
    assert "unsupported_parameter" in caught.value.message
    assert "temperature" in caught.value.message
    assert secret not in caught.value.message
    assert secret not in caplog.text
    assert seen[0][0] == "https://api.openai.com/v1/chat/completions"
    assert "temperature" not in seen[0][1]
    assert seen[0][1]["model"] == "gpt-6-astra"

    seen.clear()
    result = llm_provider.complete_chat(
        [{"role": "system", "content": "be brief"}, {"role": "user", "content": "حساب کن"}],
        tools=[{"type": "function", "function": {"name": "yield_estimate", "description": "yield", "parameters": {"type": "object"}}}],
    )
    assert seen[0][0] == "https://api.openai.com/v1/responses"
    assert seen[0][1]["store"] is False
    assert "temperature" not in seen[0][1]
    assert seen[0][1]["tools"][0]["name"] == "yield_estimate"
    assert seen[0][1]["tools"][0]["type"] == "function"
    assert result["tool_calls"][0]["name"] == "yield_estimate"

    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-4o-mini")
    llm_provider.complete_chat([{"role": "user", "content": "hello"}])
    assert seen[-1][0].endswith("/chat/completions")
    assert seen[-1][1]["temperature"] == 0.2

    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-6-astra")
    seen.clear()

    def auth_rejected(self, url, headers, json):
        return _FakeResponse(401, {"error": {"message": f"bad {secret}", "type": "invalid_request_error", "code": "invalid_api_key"}})
    Client.post = auth_rejected
    with pytest.raises(PanelError) as auth:
        llm_provider.complete_chat([{"role": "user", "content": "سلام"}])
    assert auth.value.code == "LLM_AUTH_REJECTED"
    assert secret not in auth.value.message

    def quota(self, url, headers, json):
        return _FakeResponse(429, {"error": {"message": "quota", "type": "insufficient_quota", "code": "insufficient_quota"}})
    Client.post = quota
    with pytest.raises(PanelError) as limited:
        llm_provider.complete_chat([{"role": "user", "content": "سلام"}])
    assert limited.value.code == "LLM_ACCOUNT_QUOTA"


class _FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
    def json(self):
        return self._body


def test_provider_error_can_be_retried_with_the_same_turn_id(client, env, monkeypatch):
    headers = _admin_headers(client, env, monkeypatch)
    before = _usage_count(env)
    from app.panel.errors import PanelError
    calls = {"n": 0}

    def respond(messages, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise PanelError(502, "LLM_REQUEST_REJECTED", "ارائه‌دهنده درخواست را نامعتبر دانست (HTTP 400، کد unsupported_parameter، پارامتر temperature).")
        return {"content": "بازده ویژه، انرژی خالص سالانه به‌ازای هر کیلووات‌پیک نصب‌شده است.", "tool_calls": []}

    _enable_mock_model(monkeypatch, respond)
    created = client.post("/panel/api/conversations", json={"title": "Retry"}, headers=headers)
    payload = {
        "content": "بازده ویژه چیست؟",
        "language": "fa",
        "conversation_id": created.json()["id"],
        "client_turn_id": "retry-after-err01",
    }
    failed = client.post("/panel/api/chat", json=payload, headers=headers)
    retried = client.post("/panel/api/chat", json=payload, headers=headers)
    assert failed.status_code == 502
    assert failed.json()["code"] == "LLM_REQUEST_REJECTED"
    assert retried.status_code == 200, retried.text
    assert retried.json()["orchestration"]["mode"] == "conversation"
    assert retried.json()["orchestration"]["tool_id"] is None
    assert calls["n"] == 2
    assert _usage_count(env) == before


def test_chat_module_is_served(client):
    assert client.get("/vida-chat.js").status_code == 200
    module = client.get("/vida-chat.js").text
    assert "client_turn_id" in module
    assert "Shift" in module
    assert "id=\"vida-file\"" in module
    assert "label_fa" in module
    assert "جست‌وجو انجام شد" in module
    assert "خواندن فایل انجام شد" in module
    assert "محاسبه انجام شد" in module
    assert "data-vida=\"retry\"" in module
    assert "id=\"vida-project-panel\"" in module
    assert "نقشه و نمای سه‌بعدی" in module
    assert "data-vida=\"map\"" not in module
    assert "data-vida=\"stop\"" not in module
    assert "VIDA_OCR_SERVICE_URL" not in module
    shell = client.get("/app.js").text
    assert "mountVidaChat" in shell
    assert "vida-chat-root" in shell
