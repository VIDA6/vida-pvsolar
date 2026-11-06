"""Scoped task resumption: mocked model, real local API/database/backend."""
import pytest

from app.panel import ai_orchestrator as assistant, llm_provider


def thread():
    return [{"role": "assistant", "content": "توان نصب‌شده چقدر است؟", "meta": {
        "mode": "clarification", "tool_id": "yield_estimate", "context_project_id": "project-a",
        "collected_inputs": {"annual_specific_yield_kwh_per_kwp": 1600}}},
        {"role": "user", "content": "بازده ویژه چیست؟"},
        {"role": "assistant", "content": "انرژی سالانه به‌ازای ظرفیت نصب‌شده است.", "meta": {
            "mode": "conversation", "context_project_id": "project-a"}}]


@pytest.fixture()
def offline(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", "none")


@pytest.mark.parametrize("message", ["ادامه بده، ۳۰", "ادامه محاسبه: ۳۰", "continue, 30", "resume 30",
                                     "ادامه بده، ۳۰ کیلووات‌پیک"])
@pytest.mark.parametrize("use_model", [False, True])
def test_explicit_resume_keeps_inputs_across_educational_detour(monkeypatch, offline, message, use_model):
    if use_model:
        monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
        monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
        monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: {
            "content": "", "tool_calls": [{"id": "incorrect", "name": "bess_sizing",
                                             "arguments": {"required_energy_kwh": 30}}]})
    result = assistant.orchestrate(message=message, history=thread(), language_hint="fa", execute=False)
    assert result["tool_id"] == "yield_estimate" and not result["needs_clarification"]
    assert result["collected_inputs"] == {"annual_specific_yield_kwh_per_kwp": 1600, "installed_dc_kwp": 30}
    assert result["analysis"] is None


@pytest.mark.parametrize("marker", ["لغو", "پروژه جدید", "از اول", "موضوع جدید", "cancel"])
def test_cancel_or_new_task_blocks_resuming_old_pending_state(offline, marker):
    history = thread() + [{"role": "user", "content": marker}, {
        "role": "assistant", "content": "پیام دریافت شد.",
        "meta": {"mode": "conversation", "context_project_id": "project-a"}}]
    result = assistant.orchestrate(message="ادامه بده،۳۰", history=history, language_hint="fa", execute=False)
    assert result["tool_id"] is None and result["analysis"] is None


@pytest.mark.parametrize("mode", ["engineering_result", "reference_result", "project_boundary", "error"])
def test_execution_boundary_or_failure_is_not_skipped(offline, mode):
    history = thread() + [{"role": "assistant", "content": "وضعیت جدید", "meta": {
        "mode": mode, "context_project_id": "project-a"}}]
    assert assistant._collection_for_turn(history, "ادامه بده،۳۰") == (None, {}, None)


def test_bare_number_after_detour_does_not_implicitly_resume(offline):
    result = assistant.orchestrate(message="۳۰", history=thread(), language_hint="fa", execute=False)
    assert result["tool_id"] is None and result["analysis"] is None


def test_plain_scalar_still_binds_without_a_resume_prefix():
    assert assistant._continuation_number("۳۰") == 30


def test_resume_without_value_keeps_pending_tool_even_if_model_suggests_another(monkeypatch, offline):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: {
        "content": "توان نصب‌شده چقدر است؟", "tool_calls": [{"id": "wrong", "name": "bess_sizing", "arguments": {}}]})
    result = assistant.orchestrate(message="continue", history=thread(), language_hint="fa", execute=False)
    assert result["tool_id"] == "yield_estimate" and result["needs_clarification"]
    assert result["collected_inputs"] == {"annual_specific_yield_kwh_per_kwp": 1600}


def test_legacy_unknown_scope_and_old_thread_cannot_resume(offline):
    history = thread()
    del history[0]["meta"]["context_project_id"]
    assert assistant._collection_for_turn(history, "ادامه بده،۳۰") == (None, {}, None)
    history = thread() + [thread()[-1]] * 24
    assert assistant._collection_for_turn(history, "ادامه بده،۳۰") == (None, {}, None)


def test_scope_boundary_blocks_completed_revision_inputs():
    history = [{"role": "assistant", "meta": {"mode": "engineering_result", "tool_id": "bess_sizing",
                "collected_inputs": {"required_energy_kwh": 20}}},
               {"role": "assistant", "meta": {"mode": "project_boundary"}}]
    assert assistant._revision_inputs(history, "باتری را دوباره محاسبه کن", "bess_sizing") == {}


@pytest.fixture()
def api(monkeypatch, tmp_path, offline):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.panel.db import reset_ready_cache
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "resume-test-secret")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com")
    monkeypatch.delenv("RENDER", raising=False)
    reset_ready_cache()
    client = TestClient(app)
    headers = {"X-VIDA-Panel": "1"}
    assert client.post("/panel/api/auth/email/request", json={"email": "engineer@example.com"},
                       headers=headers).status_code == 202
    code = (tmp_path / "outbox/engineer@example.com.txt").read_text().strip()
    verified = client.post("/panel/api/auth/email/verify", json={"email": "engineer@example.com", "code": code},
                           headers=headers)
    assert verified.status_code == 200
    headers["X-CSRF-Token"] = verified.json()["csrf_token"]
    yield client, headers, tmp_path
    reset_ready_cache()


@pytest.mark.parametrize("switch_project", [False, True])
def test_real_chat_resume_or_project_switch_and_replay(api, switch_project):
    import sqlite3
    client, headers, tmp_path = api
    project_a = client.post("/panel/api/projects", headers=headers, json={"name": "بام اول"}).json()
    project_b = client.post("/panel/api/projects", headers=headers, json={"name": "بام دوم"}).json()
    first = client.post("/panel/api/chat", headers=headers, json={
        "content": "annual_specific_yield_kwh_per_kwp: 1600", "tool": "yield_estimate", "language": "fa",
        "project_id": project_a["id"], "client_turn_id": "resume-pending-001"})
    assert first.status_code == 200, first.text
    conversation = first.json()["conversation"]["id"]
    detour = {"conversation_id": conversation, "content": "بازده ویژه چیست؟", "language": "fa",
              "client_turn_id": "resume-detour-001"}
    if switch_project:
        detour["project_id"] = project_b["id"]
    response = client.post("/panel/api/chat", headers=headers, json=detour)
    assert response.status_code == 200, response.text
    payload = {"conversation_id": conversation, "content": "ادامه بده،۳۰", "language": "fa",
               "client_turn_id": "resume-answer-001"}
    resumed = client.post("/panel/api/chat", headers=headers, json=payload)
    assert resumed.status_code == 200, resumed.text
    decision = resumed.json()["orchestration"]
    if switch_project:
        assert decision["tool_id"] is None and decision["analysis"] is None
    else:
        assert decision["analysis"]["result"]["result"]["annual_energy_kwh"] == 48000
        assert decision["collected_inputs"]["annual_specific_yield_kwh_per_kwp"] == 1600
    replay = client.post("/panel/api/chat", headers=headers, json=payload)
    assert replay.status_code == 200 and replay.json() == resumed.json()
    with sqlite3.connect(tmp_path / "panel.sqlite3") as connection:
        expected = 0 if switch_project else 1
        assert connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == expected
        assert connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0] == expected
