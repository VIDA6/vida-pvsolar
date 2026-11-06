"""Same-conversation revisions use saved inputs; model replies below are mocked."""
import json

import pytest

from app.panel import ai_orchestrator as assistant, llm_provider
from app.panel.tool_registry import execute_registered_tool


def history(tool="bess_sizing", inputs=None, origins=None):
    return [{"role": "user", "content": "انرژی ۲۰ کیلووات‌ساعت، عمق تخلیه ۰.۶ و بازده ۰.۹"},
            {"role": "assistant", "content": "نتیجهٔ قبلی", "meta": {
                "mode": "engineering_result", "tool_id": tool,
                "collected_inputs": inputs or {"required_energy_kwh": 20, "usable_dod": .6,
                                               "discharge_efficiency": .9},
                "input_origins": origins or {}}}]


def configured(monkeypatch, arguments, tool="bess_sizing"):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", "none")
    captured = []
    def complete(messages, **kwargs):
        captured.append(messages)
        return {"content": "", "tool_calls": [{"id": "revision", "name": tool, "arguments": arguments}]}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    return captured


def test_revision_preserves_efficiencies_and_real_engine_result(monkeypatch):
    captured = configured(monkeypatch, {"required_energy_kwh": 30, "usable_dod": .6,
                                       "discharge_efficiency": .9})
    decision = assistant.orchestrate(message="انرژی باتری را ۳۰ کیلووات‌ساعت کن و دوباره محاسبه کن",
        history=history(), language_hint="fa", execute=False)
    assert decision["collected_inputs"] == {"required_energy_kwh": 30, "usable_dod": .6,
                                             "discharge_efficiency": .9}
    result = execute_registered_tool("bess_sizing", decision["collected_inputs"])["result"]
    assert result["result"]["nominal_energy_requirement_kwh"] == pytest.approx(30 / (.6 * .9))
    assert decision["input_origins"]["usable_dod"] == "previous-execution"
    brief = json.dumps(captured[0], ensure_ascii=False)
    assert "previous_execution" in brief and "usable_dod" in brief


def test_explicit_revision_wins_over_a_conflicting_model_argument(monkeypatch):
    configured(monkeypatch, {"required_energy_kwh": .6, "usable_dod": .9})
    result = assistant.orchestrate(message="required_energy_kwh: 30\nدوباره محاسبه کن",
        preferred_tool="bess_sizing", history=history(), execute=False)
    assert result["collected_inputs"]["required_energy_kwh"] == 30
    assert result["collected_inputs"]["usable_dod"] == .6


@pytest.mark.parametrize("message,tool", [
    ("باتری پروژه جدید را دوباره محاسبه کن", "bess_sizing"),
    ("باتری را از اول محاسبه کن", "bess_sizing"),
    ("تولید را دوباره محاسبه کن", "yield_estimate"),
    ("باتری با انرژی ۳۰ کیلووات‌ساعت طراحی کن", "bess_sizing"),
])
def test_previous_inputs_do_not_cross_project_tool_or_new_request(message, tool):
    assert assistant._revision_inputs(history(), message, tool) == {}


def test_normalized_nested_string_inputs_are_reused():
    previous = history("string_sizing", {"module": {"voc_v": 50, "vmp_v": 40},
                                        "inverter": {"max_dc_voltage_v": 1000}})
    assert assistant._revision_inputs(previous, "رشته‌بندی قبلی را اصلاح کن", "string_sizing") == {
        "module.voc_v": 50, "module.vmp_v": 40, "inverter.max_dc_voltage_v": 1000}


def test_changed_project_source_is_not_replaced_with_old_calculation():
    previous = history(inputs={"required_energy_kwh": 20, "peak_power_kw": 5},
                       origins={"peak_power_kw": "solarsanj-stage3"})
    reused = assistant._revision_inputs(previous, "باتری قبلی را دوباره محاسبه کن", "bess_sizing",
                                        {"bess_sizing": {"peak_power_kw": 9}})
    assert "peak_power_kw" not in reused
    assert reused["required_energy_kwh"] == 20


def test_stale_execution_inputs_are_not_reused():
    previous = history()
    previous[-1]["meta"]["needs_recalculation"] = True
    assert assistant._revision_inputs(previous, "باتری را دوباره محاسبه کن", "bess_sizing") == {}


def test_offline_explicit_revision_also_keeps_previous_inputs(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    result = assistant.orchestrate(message="required_energy_kwh: 30\nدوباره محاسبه کن",
        preferred_tool="bess_sizing", history=history(), execute=False)
    assert result["collected_inputs"] == {"required_energy_kwh": 30, "usable_dod": .6,
                                           "discharge_efficiency": .9}


def test_chat_revision_runs_real_engine_once_and_replay_does_not_charge(monkeypatch, tmp_path):
    import sqlite3
    from fastapi.testclient import TestClient
    from app.main import app
    from app.panel.db import reset_ready_cache
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "revision-test-secret")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com")
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    monkeypatch.delenv("RENDER", raising=False)
    reset_ready_cache()
    client = TestClient(app)
    headers = {"X-VIDA-Panel": "1"}
    assert client.post("/panel/api/auth/email/request", json={"email": "engineer@example.com"}, headers=headers).status_code == 202
    code = (tmp_path / "outbox/engineer@example.com.txt").read_text().strip()
    login = client.post("/panel/api/auth/email/verify", json={"email": "engineer@example.com", "code": code}, headers=headers)
    assert login.status_code == 200
    headers["X-CSRF-Token"] = login.json()["csrf_token"]
    first = client.post("/panel/api/chat", headers=headers, json={
        "content": "محاسبه باتری", "language": "fa", "tool": "bess_sizing",
        "inputs": {"required_energy_kwh": 20, "usable_dod": .6, "discharge_efficiency": .9},
        "client_turn_id": "battery-original-001"})
    assert first.status_code == 200, first.text
    captured = configured(monkeypatch, {"required_energy_kwh": 30})
    payload = {"conversation_id": first.json()["conversation"]["id"], "language": "fa",
               "content": "انرژی باتری را ۳۰ کیلووات‌ساعت کن و دوباره محاسبه کن",
               "client_turn_id": "battery-revision-001"}
    revised = client.post("/panel/api/chat", headers=headers, json=payload)
    assert revised.status_code == 200, revised.text
    decision = revised.json()["orchestration"]
    assert decision["analysis"]["result"]["result"]["nominal_energy_requirement_kwh"] == pytest.approx(30 / (.6 * .9))
    calls = len(captured)
    replay = client.post("/panel/api/chat", headers=headers, json=payload)
    assert replay.status_code == 200
    assert replay.json() == revised.json()
    assert len(captured) == calls
    with sqlite3.connect(tmp_path / "panel.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0] == 2
    reset_ready_cache()
