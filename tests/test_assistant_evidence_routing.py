"""Provider responses are mocked; unit conversion uses the actual backend."""
import pytest

from app.panel import ai_orchestrator as assistant, llm_provider
from app.panel.response_units import verified_unit_equivalence


@pytest.mark.parametrize("text", [
    "هر کیلووات برابر با ۱۰۰۰ وات است.", "یک کیلووات‌ساعت معادل ۱۰۰۰ وات‌ساعت است.",
    "1000 W equals 1 kW", "یک ساعت برابر با ۶۰ دقیقه است.",
])
def test_exact_si_equivalence_is_verified_by_backend(text):
    assert verified_unit_equivalence(text)
    assert assistant._safe_model_text(text, []) == text


@pytest.mark.parametrize("text", [
    "هر کیلووات برابر با ۱۰۰۰۰ وات است.", "یک کیلووات معادل ۱۰۰۰ وات‌ساعت است.",
    "پنل جدید ۱۰۰۰ وات است.", "تولید سالانه ۱۰۰۰ کیلووات‌ساعت است.",
    "هر کیلووات برابر با ۱۰۰۰ وات است و قیمت آن ۹۹ دلار است.",
    "1000 mW equals 1 W", "PASS: 1 kW = 1000 W",
])
def test_unknown_numbers_or_wrong_dimensions_are_not_whitelisted(text):
    assert not verified_unit_equivalence(text)
    assert assistant._safe_model_text(text, []) is None


def configure(monkeypatch, web="none"):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-6-astra")
    monkeypatch.setenv("VIDA_AI_WEB_SEARCH", web)


def test_educational_conversion_reaches_user_without_fake_engine_run(monkeypatch):
    configure(monkeypatch)
    text = "هر کیلووات برابر با ۱۰۰۰ وات است."
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: {"content": text, "tool_calls": []})
    response = assistant.orchestrate(message="کیلووات چیست؟", language_hint="fa", execute=False)
    assert response["assistant_message"].startswith(text)
    assert response["mode"] == "conversation" and response["analysis"] is None


def test_missing_local_regulation_uses_enabled_search_and_keeps_citation(monkeypatch):
    configure(monkeypatch, "openai")
    seen = []
    url = "https://official.example/regulations"
    monkeypatch.setattr(assistant.knowledge, "retrieve", lambda _: [])
    def complete(messages, **kwargs):
        seen.append(kwargs)
        return {"content": "برای پاسخ باید متن مقررات بررسی شود. " + url,
                "tool_calls": [], "citations": [{"url": url, "title": "Regulations"}]}
    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    response = assistant.orchestrate(message="مقررات جدید اتصال نیروگاه در کیش چیست؟",
                                     language_hint="fa", execute=False)
    assert seen and seen[0]["include_web_search"] is True
    assert response["web_sources"] == [{"url": url, "title": "Regulations"}]
    assert response["analysis"] is None
    assert url in response["assistant_message"]


def test_missing_source_with_search_disabled_stays_honest(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(assistant.knowledge, "retrieve", lambda _: [])
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: pytest.fail("disabled search used"))
    response = assistant.orchestrate(message="مقررات جدید اتصال نیروگاه در کیش چیست؟",
                                     language_hint="fa", execute=False)
    assert not response["llm"]["used"] and not response.get("web_sources")


def test_multiple_calls_do_not_display_model_claim_of_execution(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: {
        "content": "دو مرحله اجرا شد و گزارش آماده است.", "tool_calls": [
            {"id": "a", "name": "bess_sizing", "arguments": {}},
            {"id": "b", "name": "financial_model", "arguments": {}}]})
    response = assistant.orchestrate(message="باتری و اقتصاد را محاسبه کن", language_hint="fa", execute=False)
    assert response["mode"] == "clarification" and response["analysis"] is None
    assert "دو مرحله اجرا شد" not in response["assistant_message"]
