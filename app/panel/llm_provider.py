"""Configurable LLM provider interface for VIDA AI chat.

API keys are read only from server environment variables. No key is guessed or
hard-coded. When a provider/key is absent, callers use deterministic fallbacks.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import httpx

from .errors import PanelError


SUPPORTED_PROVIDERS = frozenset({"openai", "openai_compatible", "none"})


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    api_key: str
    base_url: str
    model: str
    enabled: bool
    reason: str


def load_llm_config() -> LLMConfig:
    provider = (os.getenv("VIDA_AI_LLM_PROVIDER") or "none").strip().lower()
    api_key = (os.getenv("VIDA_AI_LLM_API_KEY") or "").strip()
    base_url = (
        os.getenv("VIDA_AI_LLM_BASE_URL")
        or "https://api.openai.com/v1"
    ).strip().rstrip("/")
    model = (os.getenv("VIDA_AI_LLM_MODEL") or "gpt-4o-mini").strip()

    if provider in {"", "none", "off", "disabled"}:
        return LLMConfig(
            provider="none",
            api_key="",
            base_url=base_url,
            model=model,
            enabled=False,
            reason="VIDA_AI_LLM_PROVIDER is unset or none. Deterministic orchestrator is active.",
        )
    if provider not in SUPPORTED_PROVIDERS:
        return LLMConfig(
            provider=provider,
            api_key="",
            base_url=base_url,
            model=model,
            enabled=False,
            reason=(
                f"Unsupported VIDA_AI_LLM_PROVIDER={provider!r}. "
                "Supported: openai, openai_compatible, none."
            ),
        )
    if not api_key:
        return LLMConfig(
            provider=provider,
            api_key="",
            base_url=base_url,
            model=model,
            enabled=False,
            reason="VIDA_AI_LLM_API_KEY is missing. Refusing to guess a key.",
        )
    return LLMConfig(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
        enabled=True,
        reason="configured",
    )


def provider_status() -> dict[str, Any]:
    config = load_llm_config()
    return {
        "provider": config.provider,
        "model": config.model if config.enabled else None,
        "base_url": config.base_url if config.enabled else None,
        "enabled": config.enabled,
        "api_key_configured": bool(config.api_key),
        "reason": config.reason,
        "supported_providers": sorted(SUPPORTED_PROVIDERS),
    }


def chat_completions(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    response_format: dict[str, Any] | None = None,
) -> str:
    """Call an OpenAI-compatible Chat Completions endpoint when configured."""
    config = load_llm_config()
    if not config.enabled:
        raise PanelError(
            503,
            "LLM_NOT_CONFIGURED",
            config.reason,
        )
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    url = f"{config.base_url}/chat/completions"
    try:
        with httpx.Client(timeout=45.0) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise PanelError(502, "LLM_TRANSPORT_ERROR", "ارتباط با ارائه‌دهنده مدل برقرار نشد.") from exc
    if response.status_code >= 400:
        raise PanelError(
            502,
            "LLM_PROVIDER_ERROR",
            "ارائه‌دهنده مدل درخواست را نپذیرفت.",
        )
    try:
        body = response.json()
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise PanelError(502, "LLM_RESPONSE_INVALID", "پاسخ مدل قابل تفسیر نبود.") from exc
