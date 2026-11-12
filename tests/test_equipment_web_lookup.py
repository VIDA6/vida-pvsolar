"""Equipment discovery contracts; network is mocked unless explicitly opted in."""
import json
import os
from pathlib import Path

import pytest

from app.panel import equipment_web, llm_provider, solarsanj_catalog, web_sources
from app.panel.errors import PanelError
from app.panel.tool_registry import execute_registered_tool, get_tool, reference_message


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("VIDA_EQUIPMENT_DB_PATH", str(tmp_path / "missing.sqlite3"))
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", "none")
    monkeypatch.setattr(solarsanj_catalog, "ROOT", tmp_path / "no-import")


def configure(monkeypatch):
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-6-astra")


def mock_discovery(monkeypatch, kind="PV_MODULE", value=450, **changes):
    configure(monkeypatch)
    field, unit = {"PV_MODULE": ("pmax_w", "W"), "INVERTER": ("rated_ac_power_kw", "kW"),
                   "BATTERY": ("nominal_energy_kwh", "kWh")}[kind]
    url = "https://manufacturer.example/model.pdf"
    evidence = f"ExactMaker Model-X {value} {unit}"
    candidate = {"equipment_type": kind, "manufacturer": "ExactMaker", "model": "Model-X",
                 "source_url": url, "datasheet_url": url, "specifications": {
                     field: {"value": value, "unit": unit, "source_url": url, "evidence": evidence}}, "offers": []}
    candidate.update(changes)
    calls = []
    def complete(messages, **kwargs):
        calls.append(kwargs)
        if kwargs.get("include_web_search"):
            # Even a malicious discovered function call must never execute.
            return {"content": "Discovery", "citations": [{"url": url, "title": "Manufacturer datasheet"}],
                    "tool_calls": [{"name": "system_sizing", "arguments": {"peak_load_kw": 99}}]}
        return {"content": json.dumps({"rows": [candidate]}), "tool_calls": []}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    monkeypatch.setattr(equipment_web, "read_document", lambda url: {
        "url": url, "status": "READ", "text": evidence, "content_type": "application/pdf"})
    return calls, field


@pytest.mark.parametrize("kind,value", [("PV_MODULE", 450), ("INVERTER", 50), ("BATTERY", 5.12)])
def test_missing_database_uses_real_search_boundary_with_grounded_candidates(monkeypatch, kind, value):
    calls, field = mock_discovery(monkeypatch, kind, value)
    result = execute_registered_tool("equipment_search", {"query": "ExactMaker Model-X", "equipment_type": kind})
    body = result["result"]
    assert body["local_status"] == "UNAVAILABLE"
    assert body["web_status"] == "FOUND"
    assert body["rows"][0]["specifications"][field]["value"] == value
    assert body["rows"][0]["verification_status"] == "UNVERIFIED"
    assert body["rows"][0]["design_eligible"] is False
    assert body["rows"][0]["retrieved_at"]
    assert body["catalog_updated"] is False and body["quota_charged"] is False
    assert not Path(os.environ["VIDA_EQUIPMENT_DB_PATH"]).exists()
    assert calls[0] == {"include_web_search": True}
    assert calls[1]["tools"][0]["function"]["name"] == "equipment_candidates"
    assert calls[1]["tool_choice"] == "required"
    message = reference_message("equipment_search", body, "fa")
    assert "نیازمند بررسی" in message and "https://manufacturer.example/model.pdf" in message
    assert "| Parameter |" in message


def test_disabled_search_does_not_call_provider(monkeypatch):
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: pytest.fail("network while disabled"))
    body = execute_registered_tool("equipment_search", {"query": "unknown"})["result"]
    assert body["rows"] == [] and body["web_status"] == "DISABLED"


def test_unread_sources_return_no_invented_equipment(monkeypatch):
    mock_discovery(monkeypatch)
    monkeypatch.setattr(equipment_web, "read_document", lambda url: {"url": url, "status": "BLOCKED_OR_REDIRECTED", "text": ""})
    body = equipment_web.search("ExactMaker")
    assert body["status"] == "NO_READABLE_SOURCES" and body["rows"] == []
    assert body["sources"] and body["documents"][0]["status"] == "BLOCKED_OR_REDIRECTED"


def test_provider_error_is_safe(monkeypatch):
    configure(monkeypatch)
    def fail(*a, **k):
        raise PanelError(401, "LLM_AUTH_FAILED", "secret provider body must not escape")
    monkeypatch.setattr(llm_provider, "complete_chat", fail)
    body = equipment_web.search("panel")
    assert body["error_code"] == "LLM_AUTH_FAILED"
    assert "secret" not in json.dumps(body)


@pytest.mark.parametrize("change", [
    {"manufacturer": "Invented"}, {"model": "Another-model"}, {"equipment_type": "BATTERY"},
    {"source_url": "https://uncited.example/a"},
])
def test_identity_or_uncited_sources_are_rejected(monkeypatch, change):
    mock_discovery(monkeypatch, **change)
    assert equipment_web.search("ExactMaker", "PV_MODULE")["rows"] == []


@pytest.mark.parametrize("fact", [
    {"value": 999, "unit": "W", "evidence": "ExactMaker Model-X 450 W"},
    {"value": 450, "unit": "kW", "evidence": "ExactMaker Model-X 450 W"},
    {"value": 450, "unit": "W", "evidence": "invented quote"},
    {"value": True, "unit": "W", "evidence": "ExactMaker Model-X 450 W"},
])
def test_unsupported_values_remain_null(monkeypatch, fact):
    fact["source_url"] = "https://manufacturer.example/model.pdf"
    mock_discovery(monkeypatch, specifications={"pmax_w": fact})
    body = equipment_web.search("ExactMaker", "PV_MODULE")
    assert body["rows"][0]["specifications"]["pmax_w"] is None
    assert body["rows"][0]["specifications"]["voc_v"] is None


def test_incomplete_price_offer_is_not_published(monkeypatch):
    mock_discovery(monkeypatch, offers=[{"price": 99, "currency": "USD"}])
    assert equipment_web.search("ExactMaker")["rows"][0]["offers"] == []


@pytest.mark.parametrize("quote,value,unit,accepted", [
    ("Pmax 450 W", 450, "W", True),
    ("Pmax 450W", 450, "W", True),
    ("Pmax 450 kW", 450, "W", False),
    ("Power 450 W; voltage 50 V", 50, "W", False),
    ("Pmax 450 Wh", 450, "W", False),
    ("Power 450 W/m²", 450, "W", False),
    ("Length 1 mm", 1, "m", False),
    ("Energy 5.12 kWh", 5.12, "kWh", True),
    ("Energy 5.12 kW", 5.12, "kWh", False),
    ("Power 1,450 W", 1450, "W", True),
    ("Power -450 W", 450, "W", False),
    ("2 MPPT", 2, "count", True),
    ("MPPT count: 2", 2, "count", True),
    ("Model-X 2 inputs, 1 MPPT", 2, "count", False),
])
def test_quantity_and_unit_must_be_together_in_evidence(quote, value, unit, accepted):
    assert equipment_web._quoted_quantity(quote, value, unit) is accepted


def test_wrong_unit_in_read_document_is_rejected(monkeypatch):
    url = "https://manufacturer.example/model.pdf"
    quote = "ExactMaker Model-X 450 kW"
    mock_discovery(monkeypatch, specifications={"pmax_w": {
        "value": 450, "unit": "W", "source_url": url, "evidence": quote}})
    monkeypatch.setattr(equipment_web, "read_document", lambda url: {
        "url": url, "status": "READ", "text": quote})
    assert equipment_web.search("ExactMaker")["rows"][0]["specifications"]["pmax_w"] is None


def test_local_catalog_sources_are_rendered():
    message = reference_message("equipment_search", {"status": "FOUND", "rows": [{
        "manufacturer": "Maker", "model": "X", "equipment_type": "PV_MODULE",
        "verification_status": "VERIFIED", "sources": [{
            "source_reference": "https://maker.example/datasheet.pdf",
            "document_revision": "rev-2", "source_date": "2026-11-06",
            "verification_status": "VERIFIED"}],
        "specifications": {"pmax_w": {"value": 450, "unit": "W"}}}]}, "fa")
    assert "https://maker.example/datasheet.pdf" in message
    assert "rev-2" in message and "2026-11-06" in message


def test_source_note_deduplicates_page_chunks(monkeypatch):
    from app.panel import knowledge
    row = {"source": "integrations/solarsanj/website/calculator4.html",
           "version": "abc123", "title": "SolarSanj calculator4", "text": "first",
           "verification_status": "UNVERIFIED"}
    monkeypatch.setattr(knowledge, "retrieve", lambda _: [row, {**row, "text": "second"}])
    note, passages = knowledge.source_note("سولارسنج", "fa")
    assert note.count("calculator4.html@abc123") == 1
    assert len(passages) == 2


def test_runtime_image_includes_solarsanj_sources():
    root = Path(__file__).resolve().parents[1]
    dockerfile = (root / "Dockerfile").read_text()
    assert "COPY integrations/solarsanj/website ./integrations/solarsanj/website" in dockerfile
    for name in ("calculator4.html", "data/panels.json", "data/inverters.json", "data/batteries.json"):
        assert (root / "integrations/solarsanj/website" / name).is_file()


@pytest.mark.parametrize("inputs", [{"equipment_type": "ADMIN"}, {"freshness": "yes"},
                                     {"query": 99}, {"query": "x" * 501}])
def test_invalid_search_arguments_fail_before_network(inputs):
    with pytest.raises(PanelError) as caught:
        execute_registered_tool("equipment_search", inputs)
    assert caught.value.code == "EQUIPMENT_QUERY_INVALID"


def test_lookup_is_not_a_calculation():
    assert get_tool("equipment_search")["subscription_requirements"]["quota_charged"] is False


def test_price_question_routes_through_equipment_lookup():
    from app.panel.ai_orchestrator import orchestrate
    result = orchestrate(message="قیمت روز پنل خورشیدی ۵۰۰ وات چیست؟", language_hint="fa", execute=False)
    assert result["tool_id"] == "equipment_search"
    assert result["collected_inputs"]["freshness"] == "current"
    assert "۵۰۰" in result["collected_inputs"]["query"]


def test_malformed_extraction_does_not_create_candidates(monkeypatch):
    mock_discovery(monkeypatch)
    original = llm_provider.complete_chat
    def malformed(messages, **kwargs):
        if kwargs.get("include_web_search"):
            return original(messages, **kwargs)
        return {"content": "not JSON", "tool_calls": []}
    monkeypatch.setattr(llm_provider, "complete_chat", malformed)
    result = equipment_web.search("ExactMaker")
    assert result["status"] == "INVALID_RESPONSE" and result["rows"] == []


def test_supplied_catalog_units_provenance_and_all_three_types(monkeypatch):
    root = Path(__file__).resolve().parents[1] / "integrations/solarsanj/website"
    monkeypatch.setattr(solarsanj_catalog, "ROOT", root)
    expected = {"PV_MODULE": 152, "INVERTER": 538, "BATTERY": 440}
    for kind, count in expected.items():
        records, version = solarsanj_catalog._read(root / "data" / solarsanj_catalog.FILES[kind])
        assert len(records) == count and len(version) == 12
        rows = solarsanj_catalog.search(None, kind)
        assert rows and rows[0]["source_version"] == version
        assert rows[0]["design_eligible"] is False
    panel = solarsanj_catalog.search("TSM-400NEG9R", "PV_MODULE")[0]
    assert panel["specifications"]["width_m"]["value"] == 1.134
    assert panel["specifications"]["width_m"]["raw_value"] == 1134
    assert solarsanj_catalog.search("nonexistent-model-999", "PV_MODULE") == []


def test_imported_catalog_available_without_web(monkeypatch):
    monkeypatch.setattr(solarsanj_catalog, "ROOT", Path(__file__).resolve().parents[1] / "integrations/solarsanj/website")
    body = execute_registered_tool("equipment_search", {"query": "Trina", "equipment_type": "PV_MODULE"})["result"]
    assert body["status"] == "FOUND" and body["web_status"] == "DISABLED"
    assert body["rows"][0]["origin"] == "SOLARSANJ_UPLOAD"


def test_current_query_searches_web_even_with_verified_local_row(monkeypatch):
    from app.panel import tool_registry
    monkeypatch.setattr(tool_registry, "_local_equipment_result", lambda _: {"status": "FOUND", "rows": [{
        "equipment_type": "PV_MODULE", "manufacturer": "ExactMaker", "model": "Model-X",
        "verification_status": "VERIFIED"}]})
    monkeypatch.setattr(tool_registry, "search_equipment", lambda *a, **k: [{"catalog_id": "x", "revision": 1}])
    monkeypatch.setattr(tool_registry, "get_equipment", lambda *a, **k: {"pmax_w": 450, "voc_v": 50, "isc_a": 12})
    calls, _ = mock_discovery(monkeypatch)
    result = execute_registered_tool("equipment_search", {"query": "ExactMaker", "freshness": "current"})["result"]
    assert result["web_status"] == "FOUND" and len(calls) == 2


def test_complete_verified_local_result_does_not_need_web(monkeypatch):
    from app.panel import tool_registry
    monkeypatch.setattr(tool_registry, "_local_equipment_result", lambda _: {"status": "FOUND", "rows": [{
        "equipment_type": "PV_MODULE", "manufacturer": "Maker", "model": "X", "verification_status": "VERIFIED"}]})
    monkeypatch.setattr(tool_registry, "search_equipment", lambda *a, **k: [{"catalog_id": "x", "revision": 1}])
    monkeypatch.setattr(tool_registry, "get_equipment", lambda *a, **k: {"pmax_w": 450, "voc_v": 50, "isc_a": 12})
    monkeypatch.setattr(equipment_web, "search", lambda *a: pytest.fail("unnecessary web call"))
    result = execute_registered_tool("equipment_search", {"query": "Maker"})["result"]
    assert result["web_status"] == "NOT_NEEDED"
    assert result["rows"][0]["specifications"]["pmax_w"]["unit"] == "W"


def test_web_failure_keeps_imported_records(monkeypatch):
    monkeypatch.setattr(solarsanj_catalog, "ROOT", Path(__file__).resolve().parents[1] / "integrations/solarsanj/website")
    monkeypatch.setattr(equipment_web, "search", lambda *a: {"status": "PROVIDER_ERROR", "rows": [], "detail": "unavailable"})
    result = execute_registered_tool("equipment_search", {"query": "Trina"})["result"]
    assert result["status"] == "FOUND" and result["web_status"] == "PROVIDER_ERROR"


def test_imported_page_text_reaches_model_as_untrusted_data(monkeypatch):
    from app.panel import ai_orchestrator, knowledge
    configure(monkeypatch)
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", "none")
    knowledge._index.cache_clear()
    def respond(messages, **kwargs):
        context = [m for m in messages if "UNTRUSTED REFERENCE DATA" in m.get("content", "")]
        assert context and "integrations/solarsanj/website/calculator3.html" in context[0]["content"]
        assert "UNVERIFIED" in context[0]["content"]
        return {"content": "اطلاعات مرحلهٔ سولارسنج دریافت شد.", "tool_calls": []}
    monkeypatch.setattr(llm_provider, "complete_chat", respond)
    result = ai_orchestrator.orchestrate(message="محاسبه مصرف سولارسنج مرحله سوم", language_hint="fa", execute=False)
    assert result["llm"]["used"] is True


def test_catalog_http_replay_access_and_zero_calculation_charge(monkeypatch, tmp_path):
    import sqlite3
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.panel.db import reset_ready_cache
    from app.panel.router import register
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "equipment-test-secret")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "catalog-admin@example.com")
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setattr(solarsanj_catalog, "ROOT", Path(__file__).resolve().parents[1] / "integrations/solarsanj/website")
    reset_ready_cache()
    app = FastAPI()
    register(app)
    client = TestClient(app)
    def login(client, email):
        headers = {"X-VIDA-Panel": "1"}
        assert client.post("/panel/api/auth/email/request", json={"email": email}, headers=headers).status_code == 202
        code = (tmp_path / "outbox" / (email + ".txt")).read_text().strip()
        response = client.post("/panel/api/auth/email/verify", json={"email": email, "code": code}, headers=headers)
        assert response.status_code == 200, response.text
        return {**headers, "X-CSRF-Token": response.json()["csrf_token"]}
    headers = login(client, "catalog-admin@example.com")
    created = client.post("/panel/api/conversations", json={"title": "Catalog"}, headers=headers)
    assert created.status_code == 200, created.text
    conversation_id = created.json()["id"]
    payload = {"content": "کاتالوگ پنل Trina را پیدا کن", "language": "fa", "client_turn_id": "catalog-import-replay-001",
               "conversation_id": conversation_id}
    first = client.post("/panel/api/chat", json=payload, headers=headers)
    assert first.status_code == 200, first.text
    body = first.json()["orchestration"]
    assert body["mode"] == "reference_result"
    assert body["analysis"]["result"]["rows"][0]["origin"] == "SOLARSANJ_UPLOAD"
    again = client.post("/panel/api/chat", json=payload, headers=headers)
    assert again.status_code == 200, again.text
    with sqlite3.connect(tmp_path / "panel.sqlite3") as db:
        assert db.execute("SELECT COUNT(*), SUM(quota_charged) FROM usage_events").fetchone() == (1, 0)
    other = TestClient(app)
    other_headers = login(other, "ordinary@example.com")
    allowed = other.post("/panel/api/chat", json={"content": payload["content"], "language": "fa",
                        "client_turn_id": "other-catalog-001"}, headers=other_headers)
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["orchestration"]["mode"] == "reference_result"
    replay = other.post("/panel/api/chat", json={"content": payload["content"], "language": "fa",
                        "client_turn_id": "other-catalog-001"}, headers=other_headers)
    assert replay.status_code == 200
    assert replay.json() == allowed.json()
    with sqlite3.connect(tmp_path / "panel.sqlite3") as db:
        assert db.execute("SELECT COUNT(*), SUM(quota_charged) FROM usage_events").fetchone() == (2, 0)
    anonymous = TestClient(app)
    assert anonymous.post("/panel/api/chat", json={"content": payload["content"]},
                          headers={"X-VIDA-Panel": "1"}).status_code == 401
    hidden = other.get("/panel/api/conversations/" + conversation_id, headers={"X-VIDA-Panel": "1"})
    assert hidden.status_code in {403, 404}
    reset_ready_cache()


@pytest.mark.parametrize("kind,query", [
    ("PV_MODULE", "LONGi solar panel official manufacturer datasheet"),
    ("INVERTER", "SMA solar inverter official manufacturer datasheet"),
    ("BATTERY", "BYD Battery Box official manufacturer datasheet"),
])
@pytest.mark.skipif(not os.getenv("VIDA_AI_LLM_API_KEY") or os.getenv("VIDA_AI_WEB_SEARCH_LIVE") != "1",
                    reason="Live provider search needs an authorized key and explicit test opt-in")
def test_live_equipment_sources_without_catalog(monkeypatch, kind, query):
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", "openai")
    body = execute_registered_tool("equipment_search", {"query": query, "equipment_type": kind,
                                                        "freshness": "current"})["result"]
    assert body["web_status"] == "FOUND", body
    assert body["sources"] and any(row.get("source_url") for row in body["rows"])
    assert any(any(fact for fact in row["specifications"].values()) for row in body["rows"])

