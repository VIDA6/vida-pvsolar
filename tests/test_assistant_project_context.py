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
