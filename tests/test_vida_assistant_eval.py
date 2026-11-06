"""Synthetic checks for the energy assistant. No private conversation text is stored."""
from __future__ import annotations

import pytest

from app.panel import assistant_eval, knowledge, llm_provider
from app.panel.ai_orchestrator import orchestrate
from app.panel.chat_service import _hybrid_interpretation


def test_repository_source_is_cited_and_missing_sources_are_stated():
    found = knowledge.retrieve("cable resistivity voltage drop rho")
    assert found
    assert found[0]["source"] == "docs/ENGINEERING_METHODS.md"
    assert len(found[0]["version"]) == 12
    note, passages = knowledge.source_note("cable resistivity voltage drop", "en")
    assert "docs/ENGINEERING_METHODS.md@" in note
    assert passages
    empty = orchestrate(message="دیتاشیت سازنده XYZ999 را طبق استاندارد نقل کن", language_hint="fa", execute=False)
    assert empty["llm"]["used"] is False
    assert empty["tool_id"] is None
    search = empty.get("web_search") or {}
    assert search.get("enabled") is False
    assert empty.get("web_sources") == []
    assert empty.get("sources") == []
    message = empty["assistant_message"]
    assert "جست" in message
    assert "نشد" in message or "نشده" in message
    assert "http://" not in message and "https://" not in message
    assert "IEC 6" not in message


def test_contradictory_values_are_asked_instead_of_guessed():
    result = orchestrate(
        message="installed_dc_kwp: 80 و ۱۰۰ کیلووات‌پیک",
        preferred_tool="yield_estimate",
        language_hint="fa",
        execute=False,
    )
    assert result["mode"] == "clarification"
    assert result["tool_id"] == "yield_estimate"
    assert "installed_dc_kwp" not in (result.get("collected_inputs") or {})
    assert result.get("analysis") is None


def test_model_cannot_replace_the_engine_report(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setattr(
        llm_provider,
        "chat_completions",
        lambda *args, **kwargs: "See /panel/api/analyses/forged-report-id/report and energy 123.",
    )
    answer, used = _hybrid_interpretation(
        question="yield",
        tool_id="yield_estimate",
        inputs={"installed_dc_kwp": 1},
        result={"status": "PASS", "result": {"annual_energy_kwh": 123}},
        language="en",
        history=[],
        fallback="engine fallback",
        analysis_id="real-analysis-id",
    )
    assert used is False
    assert answer == "engine fallback"
    assert "forged-report-id" not in answer


def test_only_the_tested_adapter_is_advertised(monkeypatch):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "test-placeholder")
    monkeypatch.setenv("VIDA_AI_LLM_MODEL", "gpt-6-astra")
    status = llm_provider.provider_status()
    assert status["adapter"] == "openai_http"
    assert status["implemented_adapters"] == ["openai_http"]
    assert status["provider_failover"] is False
    assert "api_key" not in status
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "anthropic")
    disabled = llm_provider.provider_status()
    assert disabled["enabled"] is False
    assert disabled["adapter"] is None


def test_eval_log_keeps_status_only(monkeypatch, caplog):
    private = "پروژه خصوصی کاربر دیگر با شماره قرارداد محرمانه"
    monkeypatch.delenv("VIDA_AI_EVAL_LOG", raising=False)
    with caplog.at_level("INFO", logger="vida.assistant_eval"):
        assistant_eval.record({"mode": "conversation", "content": private, "tool_id": None})
    assert private not in caplog.text
    monkeypatch.setenv("VIDA_AI_EVAL_LOG", "1")
    with caplog.at_level("INFO", logger="vida.assistant_eval"):
        assistant_eval.record({
            "mode": "conversation",
            "tool_id": None,
            "error_code": None,
            "source_count": 0,
            "llm_used": False,
            "quota_charged": False,
            "content": private,
        })
    assert "conversation" in caplog.text
    assert private not in caplog.text
