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


def timeout_seconds() -> float:
    raw = (os.getenv("VIDA_AI_LLM_TIMEOUT_SECONDS") or "30").strip()
    try:
        value = float(raw)
    except ValueError:
        value = 30.0
    return min(60.0, max(5.0, value))


def provider_status() -> dict[str, Any]:
    config = load_llm_config()
    return {
        "provider": config.provider,
        "model": config.model if config.enabled else None,
        "base_url": config.base_url if config.enabled else None,
        "enabled": config.enabled,
        "api_key_configured": bool(config.api_key),
        "timeout_seconds": timeout_seconds(),
        "max_tool_calls": 1,
        "reason": config.reason,
        "supported_providers": sorted(SUPPORTED_PROVIDERS),
    }


def complete_chat(
    messages: list[dict[str, Any]],
    *,
    temperature: float = 0.2,
    response_format: dict[str, Any] | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | None = None,
) -> dict[str, Any]:
    """Call the official OpenAI-compatible Chat Completions API.

    The key stays in the Authorization header and is not returned or logged.
    At most the orchestrator may act on one tool call from the reply.
    """
    config = load_llm_config()
    if not config.enabled:
        raise PanelError(503, "LLM_NOT_CONFIGURED", config.reason)
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = tool_choice or "auto"
    url = f"{config.base_url}/chat/completions"
    try:
        with httpx.Client(timeout=timeout_seconds()) as client:
            response = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {config.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.TimeoutException:
        raise PanelError(504, "LLM_TIMEOUT", "مهلت پاسخ مدل تمام شد. دوباره تلاش کنید.") from None
    except httpx.HTTPError:
        raise PanelError(502, "LLM_TRANSPORT_ERROR", "ارتباط با ارائه‌دهنده مدل برقرار نشد.") from None
    if response.status_code >= 400:
        raise PanelError(502, "LLM_PROVIDER_ERROR", "ارائه‌دهنده مدل درخواست را نپذیرفت.")
    try:
        message = response.json()["choices"][0]["message"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise PanelError(502, "LLM_RESPONSE_INVALID", "پاسخ مدل قابل تفسیر نبود.") from None
    if not isinstance(message, dict):
        raise PanelError(502, "LLM_RESPONSE_INVALID", "پاسخ مدل قابل تفسیر نبود.")
    tool_calls: list[dict[str, Any]] = []
    for call in message.get("tool_calls") or []:
        if not isinstance(call, dict):
            continue
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        name = function.get("name")
        raw_arguments = function.get("arguments") if function else None
        if not isinstance(name, str) or not name.strip():
            continue
        if isinstance(raw_arguments, str):
            try:
                arguments = json.loads(raw_arguments) if raw_arguments.strip() else {}
            except json.JSONDecodeError:
                raise PanelError(502, "LLM_RESPONSE_INVALID", "آرگومان ابزار در پاسخ مدل قابل خواندن نبود.") from None
        elif isinstance(raw_arguments, dict):
            arguments = raw_arguments
        else:
            arguments = {}
        if not isinstance(arguments, dict):
            raise PanelError(502, "LLM_RESPONSE_INVALID", "آرگومان ابزار در پاسخ مدل قابل خواندن نبود.")
        tool_calls.append({"id": str(call.get("id") or ""), "name": name.strip(), "arguments": arguments})
    content = message.get("content")
    return {
        "content": content if isinstance(content, str) else "",
        "tool_calls": tool_calls,
    }


def chat_completions(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    response_format: dict[str, Any] | None = None,
) -> str:
    """Text reply from the configured model. Tool calls use complete_chat."""
    message = complete_chat(
        messages,
        temperature=temperature,
        response_format=response_format,
    )
    content = message.get("content") or ""
    if not content.strip():
        raise PanelError(502, "LLM_RESPONSE_INVALID", "پاسخ مدل قابل تفسیر نبود.")
    return content
