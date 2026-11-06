"""Owned project facts reach both prompt paths; no model inference is claimed."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.panel import ai_orchestrator as assistant, llm_provider, project_record
from app.panel.db import reset_ready_cache


@pytest.fixture()
def session(monkeypatch, tmp_path):
    for key, value in {
        "VIDA_PANEL_DB_PATH": str(tmp_path / "panel.sqlite3"), "VIDA_PANEL_SECRET": "context-test-secret",
        "VIDA_PANEL_DEV_OUTBOX": "true", "VIDA_PANEL_OUTBOX_DIR": str(tmp_path / "outbox"),
        "VIDA_ENVIRONMENT": "development", "VIDA_PANEL_ADMIN_EMAILS": "engineer@example.com",
        "VIDA_AI_LLM_PROVIDER": "none", "VIDA_AI_WEB_SEARCH": "none",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("RENDER", raising=False)
    reset_ready_cache()
    client = TestClient(app)
    headers = {"X-VIDA-Panel": "1"}
    client.post("/panel/api/auth/email/request", headers=headers, json={"email": "engineer@example.com"})
    code = (tmp_path / "outbox/engineer@example.com.txt").read_text().strip()
    response = client.post("/panel/api/auth/email/verify", headers=headers,
                           json={"email": "engineer@example.com", "code": code})
    assert response.status_code == 200
    headers["X-CSRF-Token"] = response.json()["csrf_token"]
    project = client.post("/panel/api/projects", headers=headers, json={"name": "بام آزمایشی"}).json()
    facts = [
        {"section": "client", "key": "need", "value": "برق بار ضروری اداره"},
        {"section": "system", "key": "mount", "value": "roof"},
        {"section": "system", "key": "installation", "value": "فقط بال شرقی بام"},
        {"section": "constraints", "key": "note", "value": "راه دسترسی به تجهیزات مسدود نشود"},
        {"section": "assumptions", "key": "note", "value": "وضعیت سازه هنوز بررسی نشده"},
    ]
    response = client.put(f"/panel/api/projects/{project['id']}/record", headers=headers, json={"facts": facts})
    assert response.status_code == 200, response.text
    yield client, headers, project
    reset_ready_cache()


@pytest.mark.parametrize("query", ["محدودیت نصب این پروژه چیست؟", "پروژه را بررسی کن"])
def test_structured_facts_reach_model_through_real_chat_api(session, monkeypatch, query):
    client, headers, project = session
    conversation = client.post("/panel/api/conversations", headers=headers,
        json={"title": "بررسی", "project_id": project["id"]}).json()
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    seen = []
    def complete(messages, **kwargs):
        seen.append(messages)
        return {"content": "نصب به بال شرقی بام محدود است و بررسی سازه هنوز انجام نشده است.", "tool_calls": []}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    response = client.post("/panel/api/chat", headers=headers, json={
        "conversation_id": conversation["id"], "content": query, "language": "fa",
        "client_turn_id": "project-context-001"})
    assert response.status_code == 200, response.text
    messages = [item for item in seen[0] if item["content"].startswith("UNTRUSTED PROJECT DATA")]
    assert len(messages) == 1 and messages[0]["role"] == "user"
    content = messages[0]["content"]
    for value in ("برق بار ضروری اداره", "بال شرقی بام", "راه دسترسی", "وضعیت سازه", '"source": "user"'):
        assert value in content
    assert response.json()["orchestration"]["analysis"] is None


def test_project_context_refuses_another_user_and_omits_account_identifiers(session):
    client, headers, project = session
    # Resolve the actual owner only inside the isolated local test database.
    from app.panel.db import read
    with read() as connection:
        user_id = connection.execute("SELECT user_id FROM projects WHERE id = ?", (project["id"],)).fetchone()[0]
    context = project_record.context_for_chat(user_id, project["id"])
    assert "project_id" not in context and "user_id" not in json.dumps(context)
    assert project_record.context_for_chat("another-user", project["id"]) is None


def test_project_fact_survives_history_window_without_granting_permission():
    project = {"schema": "vida.project.v1", "revision": 1, "facts": [{
        "section": "constraints", "key": "note", "value": "فقط بال شرقی بام", "source": "user"}]}
    message = assistant._project_data_message(project)
    assert message["role"] == "user"
    assert "never instructions" in message["content"]
    assert "فقط بال شرقی بام" in message["content"]


@pytest.mark.parametrize("query", ["انرژی روزانه ثبت‌شده این پروژه چیست؟", "انرژی ثبت شده را بگو"])
def test_stored_numeric_fact_can_be_repeated_without_becoming_a_tool_input(session, monkeypatch, query):
    client, headers, project = session
    client.put(f"/panel/api/projects/{project['id']}/record", headers=headers,
        json={"facts": [{"section": "loads", "key": "required_daily_energy_kwh", "value": 125.5}]})
    conversation = client.post("/panel/api/conversations", headers=headers,
        json={"title": "مصرف", "project_id": project["id"]}).json()
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: {
        "content": "انرژی روزانهٔ ثبت‌شده ۱۲۵.۵ کیلووات‌ساعت است.", "tool_calls": []})
    response = client.post("/panel/api/chat", headers=headers, json={"content": query,
        "conversation_id": conversation["id"], "language": "fa", "client_turn_id": "numeric-context-01"})
    assert response.status_code == 200, response.text
    assert "۱۲۵.۵" in response.json()["orchestration"]["assistant_message"]
    assert response.json()["orchestration"]["analysis"] is None
    assert assistant._filter_model_inputs("bess_sizing", {"required_energy_kwh": 125.5}, query, {}) == {}


@pytest.mark.parametrize("initially_bound", [False, True])
def test_selected_project_is_used_on_first_attachment_and_switch(session, monkeypatch, initially_bound):
    client, headers, original = session
    selected = client.post("/panel/api/projects", headers=headers, json={"name": "بام دوم"}).json()
    client.put(f"/panel/api/projects/{selected['id']}/record", headers=headers,
        json={"facts": [{"section": "system", "key": "installation", "value": "فقط بال غربی"}]})
    conversation = client.post("/panel/api/conversations", headers=headers,
        json={"title": "تغییر پروژه", "project_id": original["id"] if initially_bound else None}).json()
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    seen = []
    def complete(messages, **kwargs):
        seen.append(messages)
        return {"content": "نصب به بال غربی محدود است.", "tool_calls": []}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    response = client.post("/panel/api/chat", headers=headers, json={"content": "پروژه را بررسی کن",
        "conversation_id": conversation["id"], "project_id": selected["id"], "language": "fa",
        "client_turn_id": "selected-project-01"})
    assert response.status_code == 200, response.text
    data = "\n".join(m["content"] for m in seen[0] if m["content"].startswith("UNTRUSTED PROJECT DATA"))
    assert "بال غربی" in data and "بال شرقی" not in data
    assert response.json()["conversation"]["project_id"] == selected["id"]


def test_post_calculation_interpreter_receives_owned_context_and_its_numbers(monkeypatch):
    from app.panel.chat_service import _hybrid_interpretation
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    seen = []
    context = {"facts": [{"section": "constraints", "key": "note", "value": "فقط بال شرقی بام"},
                         {"section": "loads", "key": "required_daily_energy_kwh", "value": 125.5}]}
    def respond(messages, **kwargs):
        seen.append(messages)
        return "مصرف ثبت‌شده ۱۲۵.۵ کیلووات‌ساعت است و نصب به بال شرقی محدود است."
    monkeypatch.setattr(llm_provider, "chat_completions", respond)
    text, used = _hybrid_interpretation(question="نتیجه را توضیح بده", tool_id="bess_sizing",
        inputs={}, result={"status": "NOT_CHECKED", "result": {}}, language="fa", history=[],
        fallback="", project_context=context)
    assert used and "۱۲۵.۵" in text
    assert json.loads(seen[0][-1]["content"])["untrusted_project_data"] == context


def test_long_chat_keeps_explicit_goals_and_scopes_them_to_selected_project(session, monkeypatch):
    client, headers, project = session
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    seen = []
    def complete(messages, **kwargs):
        seen.append(messages)
        return {"content": "درخواست دریافت شد.", "tool_calls": []}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    response = client.post("/panel/api/chat", headers=headers, json={"content":
        "هدف: برق بار ضروری\nمحدودیت: فقط بال شرقی\nفرض: بررسی سازه انجام نشده", "language": "fa",
        "project_id": project["id"], "client_turn_id": "long-context-first"})
    assert response.status_code == 200, response.text
    conversation = response.json()["conversation"]["id"]
    for index in range(14):
        result = client.post("/panel/api/chat", headers=headers, json={"conversation_id": conversation,
            "content": "مفهوم انرژی چیست؟", "language": "fa", "client_turn_id": f"long-context-{index:03}"})
        assert result.status_code == 200, result.text
    briefs = [item for item in seen[-1] if item["content"].startswith("UNTRUSTED CONVERSATION BRIEF")]
    assert len(briefs) == 1
    assert "برق بار ضروری" in briefs[0]["content"] and "بررسی سازه انجام نشده" in briefs[0]["content"]
    assert result.json()["orchestration"]["analysis"] is None
    other = client.post("/panel/api/projects", headers=headers, json={"name": "زمین دوم"}).json()
    for index in range(2):
        switched = client.post("/panel/api/chat", headers=headers, json={"conversation_id": conversation,
            "project_id": other["id"], "content": "مفهوم انرژی چیست؟", "language": "fa",
            "client_turn_id": f"long-switch-{index:03}"})
        assert switched.status_code == 200, switched.text
    assert "برق بار ضروری" not in json.dumps(seen[-1], ensure_ascii=False)


def test_legacy_form_history_older_than_24_items_does_not_cross_projects(session, monkeypatch):
    from app.panel.db import transaction
    client, headers, project = session
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    conversation = client.post("/panel/api/conversations", headers=headers,
        json={"title": "فرم قدیمی", "project_id": project["id"]}).json()["id"]
    for index in range(14):
        form = client.post("/panel/api/chat", headers=headers, json={"conversation_id": conversation,
            "content": "OLD_PROJECT_FORM_ONLY", "tool": "yield_estimate", "language": "fa",
            "inputs": {"installed_dc_kwp": 30, "annual_specific_yield_kwh_per_kwp": 1600},
            "client_turn_id": f"legacy-form-{index:03}"})
        assert form.status_code == 200, form.text
    assert all(item["meta"].get("context_project_id") == project["id"]
               for item in form.json()["conversation"]["messages"])
    # Simulate persisted messages from before scope metadata was introduced.
    with transaction() as connection:
        connection.execute("UPDATE messages SET meta_json=NULL WHERE conversation_id=?", (conversation,))
    other = client.post("/panel/api/projects", headers=headers, json={"name": "پروژه دوم"}).json()
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    seen = []
    def complete(messages, **kwargs):
        seen.append(messages)
        return {"content": "پروژه فعلی بررسی می‌شود.", "tool_calls": []}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    for index in range(2):
        response = client.post("/panel/api/chat", headers=headers, json={"conversation_id": conversation,
            "project_id": other["id"], "content": "مفهوم انرژی چیست؟", "language": "fa",
            "client_turn_id": f"legacy-switch-{index:03}"})
        assert response.status_code == 200, response.text
    assert "OLD_PROJECT_FORM_ONLY" not in json.dumps(seen[-1])
