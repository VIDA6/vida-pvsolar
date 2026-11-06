"""Fixed conversational scenarios; provider mocked, backend math runs separately."""
import pytest

from app.panel import ai_orchestrator as assistant, llm_provider
from app.panel.tool_registry import execute_registered_tool


def pending(inputs=None, tool="yield_estimate"):
    return [{"role": "user", "content": "تولید سالانه را محاسبه کن"},
            {"role": "assistant", "content": "توان نصب‌شده DC چقدر است؟", "meta": {
                "mode": "clarification", "tool_id": tool,
                "collected_inputs": inputs if inputs is not None else {
                    "annual_specific_yield_kwh_per_kwp": 1600}}}]


def provider(monkeypatch, live_path=False, calls=None, content="خواهش می‌کنم."):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai" if live_path else "none")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", "none")
    seen = []
    def complete(messages, **kwargs):
        seen.append(messages)
        return {"content": content, "tool_calls": calls or []}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    return seen


@pytest.mark.parametrize("live_path", [False, True])
@pytest.mark.parametrize("message", ["ممنون", "سلام", "لغو", "موضوع جدید: امروز هوا چطور است؟"])
def test_social_or_cancel_turn_does_not_repeat_pending_question(monkeypatch, live_path, message):
    seen = provider(monkeypatch, live_path)
    response = assistant.orchestrate(message=message, history=pending(), language_hint="fa", execute=False)
    assert response["mode"] == "conversation"
    assert response["tool_id"] is None and response["analysis"] is None
    assert not response["needs_clarification"]
    assert not any('"continue_tool"' in str(turn.get("content")) for turns in seen for turn in turns)


@pytest.mark.parametrize("live_path", [False, True])
def test_scalar_answer_keeps_context_and_uses_correct_field(monkeypatch, live_path):
    provider(monkeypatch, live_path, calls=[{"id": "wrong-field", "name": "bess_sizing",
                                            "arguments": {"required_energy_kwh": 30}}])
    response = assistant.orchestrate(message="۳۰", history=pending(), language_hint="fa", execute=False)
    assert response["tool_id"] == "yield_estimate"
    assert response["collected_inputs"] == {
        "annual_specific_yield_kwh_per_kwp": 1600, "installed_dc_kwp": 30}
    assert not response["needs_clarification"]
    actual = execute_registered_tool(response["tool_id"], response["collected_inputs"])["result"]
    assert actual["result"]["annual_energy_kwh"] == pytest.approx(48000)


@pytest.mark.parametrize("live_path", [False, True])
def test_hours_cannot_become_kwp(monkeypatch, live_path):
    provider(monkeypatch, live_path, calls=[{"id": "wrong-unit", "name": "yield_estimate",
                                            "arguments": {"installed_dc_kwp": 3}}])
    response = assistant.orchestrate(message="۳ ساعت", history=pending(), language_hint="fa", execute=False)
    assert "installed_dc_kwp" not in response.get("collected_inputs", {})
    assert response["analysis"] is None


@pytest.mark.parametrize("live_path", [False, True])
def test_new_project_does_not_reuse_pending_values(monkeypatch, live_path):
    provider(monkeypatch, live_path, calls=[{"id": "new", "name": "yield_estimate",
                                            "arguments": {"installed_dc_kwp": 30}}])
    response = assistant.orchestrate(message="پروژه جدید: تولید ۳۰ کیلووات‌پیک را محاسبه کن",
                                     history=pending(), language_hint="fa", execute=False)
    assert "annual_specific_yield_kwh_per_kwp" not in response["collected_inputs"]


def test_scalar_does_not_choose_among_multiple_missing_fields(monkeypatch):
    provider(monkeypatch, True, calls=[{"id": "guess", "name": "cable_calculation",
                                      "arguments": {"length_m": 30}}])
    response = assistant.orchestrate(message="۳۰", history=pending({}, "cable_calculation"),
                                     language_hint="fa", execute=False)
    assert response["needs_clarification"]
    assert response["collected_inputs"] == {}
    assert response["analysis"] is None


def test_unit_input_updates_only_its_field_and_keeps_other_values(monkeypatch):
    provider(monkeypatch, True, calls=[{"id": "update", "name": "bess_sizing", "arguments": {
        "required_energy_kwh": 3, "autonomy_hours": 3}}])
    response = assistant.orchestrate(message="۳ ساعت", history=pending({
        "required_energy_kwh": 20, "usable_dod": .6, "discharge_efficiency": .9}, "bess_sizing"),
        language_hint="fa", execute=False)
    assert response["collected_inputs"]["required_energy_kwh"] == 20
    assert response["collected_inputs"]["autonomy_hours"] == 3


def test_educational_detour_has_no_pending_tool_permission(monkeypatch):
    provider(monkeypatch)
    response = assistant.orchestrate(message="بازده ویژه چیست؟", history=pending(),
                                     language_hint="fa", execute=False)
    assert response["mode"] == "conversation" and response["tool_id"] is None


@pytest.mark.parametrize("message", ["نه، انرژی باتری ۳۰ کیلووات‌ساعت باشد", "no, required_energy_kwh: 30"])
def test_explicit_short_correction_reuses_unchanged_completed_inputs(monkeypatch, message):
    provider(monkeypatch, True, calls=[{"id": "correction", "name": "bess_sizing",
                                      "arguments": {"required_energy_kwh": 30}}])
    history = [{"role": "assistant", "content": "نتیجهٔ قبلی", "meta": {
        "mode": "engineering_result", "tool_id": "bess_sizing", "collected_inputs": {
            "required_energy_kwh": 20, "usable_dod": .6, "discharge_efficiency": .9}}}]
    response = assistant.orchestrate(message=message, history=history, language_hint="fa", execute=False)
    assert response["collected_inputs"] == {
        "required_energy_kwh": 30, "usable_dod": .6, "discharge_efficiency": .9}
    actual = execute_registered_tool("bess_sizing", response["collected_inputs"])["result"]
    assert actual["result"]["nominal_energy_requirement_kwh"] == pytest.approx(30 / (.6 * .9))


def test_short_answer_via_real_chat_api_is_charged_once_on_retry(monkeypatch, tmp_path):
    import sqlite3
    from fastapi.testclient import TestClient
    from app.main import app
    from app.panel.db import reset_ready_cache
    provider(monkeypatch)
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "continuity-test-secret")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com")
    monkeypatch.delenv("RENDER", raising=False)
    reset_ready_cache()
    try:
        client = TestClient(app)
        headers = {"X-VIDA-Panel": "1"}
        assert client.post("/panel/api/auth/email/request", json={"email": "engineer@example.com"},
                           headers=headers).status_code == 202
        code = (tmp_path / "outbox/engineer@example.com.txt").read_text().strip()
        login = client.post("/panel/api/auth/email/verify", json={"email": "engineer@example.com", "code": code},
                            headers=headers)
        assert login.status_code == 200
        headers["X-CSRF-Token"] = login.json()["csrf_token"]
        first = client.post("/panel/api/chat", headers=headers, json={
            "content": "annual_specific_yield_kwh_per_kwp: 1600", "tool": "yield_estimate",
            "language": "fa", "client_turn_id": "continuity-pending-01"})
        assert first.status_code == 200, first.text
        assert first.json()["orchestration"]["needs_clarification"]
        payload = {"conversation_id": first.json()["conversation"]["id"],
                   "content": "۳۰", "language": "fa", "client_turn_id": "continuity-answer-01"}
        result = client.post("/panel/api/chat", headers=headers, json=payload)
        assert result.status_code == 200, result.text
        assert result.json()["orchestration"]["analysis"]["result"]["result"]["annual_energy_kwh"] == 48000
        replay = client.post("/panel/api/chat", headers=headers, json=payload)
        assert replay.status_code == 200 and replay.json() == result.json()
        with sqlite3.connect(tmp_path / "panel.sqlite3") as connection:
            assert connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0] == 1
    finally:
        reset_ready_cache()
