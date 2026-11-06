"""Reply quality: canned tool lists and one invented number must not replace an answer.

These cases mock the provider. They do not claim a live model was judged.
"""
from __future__ import annotations

import json

from app.panel.ai_orchestrator import orchestrate


def test_educational_question_without_a_model_does_not_dump_tool_ids(monkeypatch):
    monkeypatch.delenv("VIDA_AI_LLM_API_KEY", raising=False)
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    result = orchestrate(message="تفاوت پنل مونوکریستال و پلی‌کریستال چیست؟", language_hint="fa", execute=False)
    message = result["assistant_message"]
    assert result["mode"] == "conversation"
    assert result["tool_id"] is None
    assert result["llm"]["used"] is False
    assert "system_sizing" not in message
    assert "مدل زبانی متصل نیست" in message
    assert "http://" not in message and "https://" not in message


def test_follow_up_keeps_the_previous_calculation_instead_of_forgetting_it(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    history = [
        {"role": "user", "content": "یک نیروگاه بامی ۵۰ کیلووات طراحی کن"},
        {
            "role": "assistant",
            "content": "نتیجه موتور",
            "meta": {
                "mode": "engineering_result",
                "tool_id": "system_sizing",
                "collected_inputs": {"peak_load_kw": 50},
            },
        },
    ]
    result = orchestrate(message="محل نصب تهران است.", history=history, language_hint="fa", execute=False)
    message = result["assistant_message"]
    assert result["tool_id"] is None
    assert result["mode"] == "conversation"
    assert "محاسبهٔ قبلی" in message
    assert "۵۰" in message or "50" in message
    assert "system_sizing" not in message


def test_attached_file_is_quoted_when_the_model_is_off(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    result = orchestrate(
        message="در این فایل چه عددی برای انرژی آمده است؟",
        language_hint="fa",
        execute=False,
        file_context={
            "filename": "loads.csv",
            "status": "READ",
            "text": "energy_kwh, note\n12.5, measured daily",
            "warnings": [],
        },
    )
    assert result["tool_id"] is None
    assert "تفسیر یا عدد تازه‌ای ساخته نشد" in result["assistant_message"]
    assert "system_sizing" not in result["assistant_message"]


def test_one_invented_number_does_not_delete_the_rest_of_the_answer(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-test")
    from app.panel import llm_provider

    def respond(messages, **kwargs):
        del messages, kwargs
        return {
            "content": (
                "افت ولتاژ به طول مسیر، جریان و مقاومت هادی بستگی دارد.\n"
                "برای یک کابل ۵۰ متری معمولاً ۳ درصد افت در نظر گرفته می‌شود."
            ),
            "tool_calls": [],
            "citations": [],
        }

    monkeypatch.setattr(llm_provider, "complete_chat", respond)
    result = orchestrate(message="درباره مفهوم افت ولتاژ بگو", language_hint="fa", execute=False)
    message = result["assistant_message"]
    assert result["mode"] == "conversation"
    assert result["tool_id"] is None
    assert "طول مسیر" in message
    assert "۵۰" not in message and "50" not in message
    assert "۳" not in message


def test_a_long_explanation_is_kept(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-test")
    from app.panel import llm_provider

    paragraph = "این توضیح فقط مفهوم را می‌گوید و عددی ندارد. " * 40

    def respond(messages, **kwargs):
        del messages, kwargs
        return {"content": paragraph, "tool_calls": [], "citations": []}

    monkeypatch.setattr(llm_provider, "complete_chat", respond)
    result = orchestrate(message="مفهوم ضریب توان را باز کن", language_hint="fa", execute=False)
    assert len(result["assistant_message"]) > 1200
    assert result["tool_id"] is None


def test_project_values_and_the_file_reach_the_model(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "sk-test-placeholder")
    seen: list[list[dict]] = []

    def respond(messages, **kwargs):
        del kwargs
        seen.append(messages)
        return "بازده ویژه انرژی سالانه به‌ازای ظرفیت نصب‌شده است."

    from app.panel import llm_provider

    monkeypatch.setattr(llm_provider, "chat_completions", respond)
    result = orchestrate(
        message="بازده ویژه چیست؟",
        language_hint="fa",
        execute=False,
        project_inputs={"system_sizing": {"peak_load_kw": 5}},
        file_context={"filename": "note.txt", "status": "READ", "text": "site Tehran", "warnings": []},
    )
    blob = json.dumps(seen[0], ensure_ascii=False)
    assert result["tool_id"] is None
    assert "peak_load_kw" in blob
    assert "site Tehran" in blob
    assert "جست‌وجوی وب خاموش است" in blob
    assert "VIDA_AI_WEB_SEARCH" not in blob
    assert "بازده ویژه" in result["assistant_message"]


def test_a_ground_boundary_request_does_not_invent_geometry(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    result = orchestrate(message="پروژه زمینی است. محدوده زمین را ثبت کن.", language_hint="fa", execute=False)
    message = result["assistant_message"]
    assert result["tool_id"] is None
    assert "نقشه" in message
    assert "ساخته نشد" in message
    assert "http" not in message


def test_explicit_design_still_reaches_the_engine_without_a_model(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    result = orchestrate(message="Design a 50 kW solar PV system", execute=False)
    assert result["mode"] == "ready_to_execute"
    assert result["tool_id"] == "system_sizing"
    assert result["collected_inputs"]
