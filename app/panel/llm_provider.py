"""Configurable LLM provider interface for VIDA AI chat.

API keys are read only from server environment variables. No key is guessed or
hard-coded. When a provider/key is absent, callers use deterministic fallbacks.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

import httpx

from .errors import PanelError

logger = logging.getLogger("vida.llm")


SUPPORTED_PROVIDERS = frozenset({"openai", "openai_compatible", "none"})
# One tested HTTP adapter. A failed call is not sent to another provider.
IMPLEMENTED_ADAPTERS = {
    "openai": "openai_http",
    "openai_compatible": "openai_http",
}
_REASONING_EFFORTS = frozenset({"none", "minimal", "low", "medium", "high", "xhigh", "max"})
_NO_NONE_EFFORT = ("gpt-6-astra", "gpt-6.1-sol")
_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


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


def reasoning_effort() -> str | None:
    raw = (os.getenv("VIDA_AI_LLM_REASONING_EFFORT") or "").strip().lower()
    if raw in _REASONING_EFFORTS:
        return raw
    return None


def _sampling_rejected(model: str, effort: str | None) -> bool:
    """GPT-6 rejects temperature unless reasoning effort is none. Astra has no none."""
    name = model.strip().lower()
    if name.startswith(_NO_NONE_EFFORT):
        return True
    if name.startswith(("gpt-6", "gpt-5.6", "gpt-5.5", "o1", "o3", "o4")):
        return effort != "none"
    return False


def _accepted_effort(model: str, effort: str | None) -> str | None:
    if effort is None:
        return None
    if model.strip().lower().startswith(_NO_NONE_EFFORT) and effort == "none":
        return None
    return effort


def _tools_need_responses(model: str) -> bool:
    """Official GPT-6 guidance: function calls for these models use the Responses API."""
    return model.strip().lower().startswith(("gpt-6", "gpt-5.6"))


def active_adapter(config: LLMConfig | None = None) -> str | None:
    config = config or load_llm_config()
    if not config.enabled:
        return None
    return IMPLEMENTED_ADAPTERS.get(config.provider)


def provider_status() -> dict[str, Any]:
    config = load_llm_config()
    effort = reasoning_effort()
    return {
        "provider": config.provider,
        "model": config.model if config.enabled else None,
        "base_url": config.base_url if config.enabled else None,
        "enabled": config.enabled,
        "adapter": active_adapter(config),
        "implemented_adapters": sorted(set(IMPLEMENTED_ADAPTERS.values())),
        "provider_failover": False,
        "api_key_configured": bool(config.api_key),
        "timeout_seconds": timeout_seconds(),
        "max_tool_calls": 1,
        "reasoning_effort": _accepted_effort(config.model, effort) if config.enabled else None,
        "sampling_parameters": (not _sampling_rejected(config.model, effort)) if config.enabled else None,
        "tool_endpoint": (
            "responses" if config.enabled and _tools_need_responses(config.model) else "chat_completions"
        ) if config.enabled else None,
        "reason": config.reason,
        "supported_providers": sorted(SUPPORTED_PROVIDERS),
    }


def _safe_token(value: Any) -> str:
    if not isinstance(value, str) or _SAFE_TOKEN.fullmatch(value) is None:
        return ""
    return value


def _provider_failure(response: httpx.Response, model: str) -> PanelError:
    """Map an official error object to a Persian message. The body is not returned."""
    status = response.status_code
    error_type = ""
    error_code = ""
    error_param = ""
    try:
        body = response.json()
    except (json.JSONDecodeError, ValueError):
        body = None
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        error = body["error"]
        error_type = _safe_token(error.get("type"))
        error_code = _safe_token(error.get("code"))
        error_param = _safe_token(error.get("param"))
    logger.warning(
        "llm provider rejected status=%s type=%s code=%s param=%s model=%s",
        status,
        error_type or "-",
        error_code or "-",
        error_param or "-",
        model,
    )
    detail = f"HTTP {status}"
    if error_code:
        detail += f"، کد {error_code}"
    if error_param:
        detail += f"، پارامتر {error_param}"
    if status == 401:
        return PanelError(502, "LLM_AUTH_REJECTED", "کلید API از طرف ارائه‌دهنده پذیرفته نشد. مقدار کلید نشان داده نمی‌شود.")
    if status == 403:
        return PanelError(502, "LLM_ACCESS_DENIED", "حساب اجازه استفاده از این مدل را ندارد.")
    if status == 404:
        return PanelError(502, "LLM_MODEL_NOT_FOUND", f"مدل {model} برای این حساب در ارائه‌دهنده پیدا نشد.")
    if status == 429 and error_code == "insufficient_quota":
        return PanelError(502, "LLM_ACCOUNT_QUOTA", "اعتبار یا سهمیه حساب ارائه‌دهنده تمام شده است.")
    if status == 429:
        return PanelError(429, "LLM_RATE_LIMITED", "ارائه‌دهنده تعداد درخواست را محدود کرد. کمی بعد دوباره تلاش کنید.")
    if status == 400:
        return PanelError(502, "LLM_REQUEST_REJECTED", f"ارائه‌دهنده درخواست را نامعتبر دانست ({detail}).")
    if status >= 500:
        return PanelError(502, "LLM_PROVIDER_UNAVAILABLE", f"ارائه‌دهنده مدل موقتاً در دسترس نیست ({detail}).")
    return PanelError(502, "LLM_PROVIDER_ERROR", f"ارائه‌دهنده مدل درخواست را نپذیرفت ({detail}).")


def _arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            raise PanelError(502, "LLM_RESPONSE_INVALID", "آرگومان ابزار در پاسخ مدل قابل خواندن نبود.") from None
    elif isinstance(raw, dict):
        parsed = raw
    else:
        parsed = {}
    if not isinstance(parsed, dict):
        raise PanelError(502, "LLM_RESPONSE_INVALID", "آرگومان ابزار در پاسخ مدل قابل خواندن نبود.")
    return parsed


def _chat_payload(
    config: LLMConfig,
    messages: list[dict[str, Any]],
    *,
    temperature: float,
    response_format: dict[str, Any] | None,
    tools: list[dict[str, Any]] | None,
    tool_choice: str | None,
) -> dict[str, Any]:
    effort = _accepted_effort(config.model, reasoning_effort())
    payload: dict[str, Any] = {"model": config.model, "messages": messages}
    if not _sampling_rejected(config.model, effort):
        payload["temperature"] = temperature
    if effort:
        payload["reasoning_effort"] = effort
    if response_format is not None:
        payload["response_format"] = response_format
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = tool_choice or "auto"
    return payload


def _responses_payload(
    config: LLMConfig,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None,
    include_web_search: bool = False,
) -> dict[str, Any]:
    instructions: list[str] = []
    items: list[dict[str, str]] = []
    for message in messages:
        content = message.get("content") if isinstance(message.get("content"), str) else ""
        role = message.get("role")
        if role == "system":
            if content:
                instructions.append(content)
        elif role in {"user", "assistant", "developer"} and content:
            items.append({"role": role, "content": content})
    payload: dict[str, Any] = {"model": config.model, "input": items, "store": False}
    if instructions:
        payload["instructions"] = "\n\n".join(instructions)
    effort = _accepted_effort(config.model, reasoning_effort())
    if effort:
        payload["reasoning"] = {"effort": effort}
    if tools:
        converted = []
        for tool in tools:
            function = tool.get("function") if isinstance(tool.get("function"), dict) else {}
            name = function.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            converted.append({
                "type": "function",
                "name": name.strip(),
                "description": function.get("description") or "",
                "parameters": function.get("parameters") or {"type": "object", "properties": {}},
            })
        payload["tools"] = converted
        payload["tool_choice"] = "auto"
    if include_web_search:
        payload.setdefault("tools", [])
        payload["tools"].append({"type": "web_search"})
        payload["tool_choice"] = "auto"
    return payload


def _post(config: LLMConfig, url: str, payload: dict[str, Any]) -> httpx.Response:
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
        raise _provider_failure(response, config.model)
    return response


def _tool_call(name: Any, raw_arguments: Any, call_id: Any) -> dict[str, Any] | None:
    if not isinstance(name, str) or not name.strip():
        return None
    return {"id": str(call_id or ""), "name": name.strip(), "arguments": _arguments(raw_arguments)}


_UNPROCESSABLE = "پاسخ مدل قابل پردازش نبود."


def _parse_chat(response: httpx.Response) -> dict[str, Any]:
    try:
        message = response.json()["choices"][0]["message"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise PanelError(502, "LLM_RESPONSE_INVALID", _UNPROCESSABLE) from None
    if not isinstance(message, dict):
        raise PanelError(502, "LLM_RESPONSE_INVALID", _UNPROCESSABLE)
    tool_calls = []
    for call in message.get("tool_calls") or []:
        if not isinstance(call, dict):
            continue
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        parsed = _tool_call(function.get("name"), function.get("arguments"), call.get("id"))
        if parsed:
            tool_calls.append(parsed)
    content = message.get("content") if isinstance(message.get("content"), str) else ""
    refusal = message.get("refusal") if isinstance(message.get("refusal"), str) else ""
    if refusal.strip() and not content.strip() and not tool_calls:
        raise PanelError(502, "LLM_RESPONSE_REFUSED", "مدل از دادن پاسخ خودداری کرد. این خودداری نتیجه محاسبه نیست.")
    return {"content": content, "tool_calls": tool_calls, "citations": []}


def _parse_responses(response: httpx.Response) -> dict[str, Any]:
    """Read a Responses API body. Only output_text and completed function calls are usable.

    Refusal, incomplete output, and a failed generation are separate errors.
    Text that merely contains JSON is not turned into a tool call.
    """
    try:
        body = response.json()
    except (json.JSONDecodeError, ValueError):
        raise PanelError(502, "LLM_RESPONSE_INVALID", _UNPROCESSABLE) from None
    if not isinstance(body, dict):
        raise PanelError(502, "LLM_RESPONSE_INVALID", _UNPROCESSABLE)
    status = body.get("status") if isinstance(body.get("status"), str) else ""
    incomplete_reason = ""
    details = body.get("incomplete_details")
    if isinstance(details, dict) and isinstance(details.get("reason"), str):
        incomplete_reason = _safe_token(details.get("reason"))
    texts: list[str] = []
    tool_calls = []
    citations: list[dict[str, Any]] = []
    output_types: list[str] = []
    part_types: list[str] = []
    refusal = False
    response_incomplete = status == "incomplete"
    for item in body.get("output") or []:
        if not isinstance(item, dict):
            continue
        item_type = item.get("type") if isinstance(item.get("type"), str) else ""
        output_types.append(_safe_token(item_type) or "-")
        item_incomplete = item.get("status") == "incomplete"
        if item_type == "function_call":
            if response_incomplete or item_incomplete:
                continue
            parsed = _tool_call(item.get("name"), item.get("arguments"), item.get("call_id") or item.get("id"))
            if parsed:
                tool_calls.append(parsed)
        elif item_type == "message":
            for part in item.get("content") or []:
                if not isinstance(part, dict):
                    continue
                part_type = part.get("type") if isinstance(part.get("type"), str) else ""
                part_types.append(_safe_token(part_type) or "-")
                if part_type == "refusal":
                    refusal = True
                    continue
                if part_type == "output_text" and isinstance(part.get("text"), str) and part["text"].strip():
                    raw_text = part["text"]
                    texts.append(raw_text.strip())
                    for annotation in part.get("annotations") or []:
                        cite = _url_citation(annotation)
                        if cite:
                            start = cite.get("start")
                            end = cite.get("end")
                            if isinstance(start, int) and isinstance(end, int) and 0 <= start < end <= len(raw_text):
                                cite["excerpt"] = raw_text[start:end]
                            citations.append(cite)
    if not texts and not refusal and isinstance(body.get("output_text"), str) and body["output_text"].strip():
        texts.append(body["output_text"].strip())
    content = "\n".join(texts)
    logger.info(
        "llm response shape status=%s output=%s parts=%s refusal=%s incomplete=%s text_chars=%s tools=%s",
        _safe_token(status) or "-",
        ",".join(output_types) or "-",
        ",".join(part_types) or "-",
        refusal,
        incomplete_reason or "-",
        len(content),
        len(tool_calls),
    )
    if status in {"failed", "cancelled"} and not content and not tool_calls:
        raise PanelError(502, "LLM_NO_OUTPUT", "مدل پاسخ نداد.")
    if response_incomplete and not content:
        raise PanelError(502, "LLM_RESPONSE_INCOMPLETE", "پاسخ مدل ناقص بود و قابل پردازش نیست.")
    if refusal and not content:
        raise PanelError(502, "LLM_RESPONSE_REFUSED", "مدل از دادن پاسخ خودداری کرد. این خودداری نتیجه محاسبه نیست.")
    return {"content": content, "tool_calls": tool_calls, "citations": citations}


def _url_citation(annotation: Any) -> dict[str, Any] | None:
    """Keep an https citation the provider attached. Page text is not a tool call."""
    if not isinstance(annotation, dict) or annotation.get("type") != "url_citation":
        return None
    url = annotation.get("url")
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > 2000:
        return None
    title = annotation.get("title") if isinstance(annotation.get("title"), str) else ""
    start = annotation.get("start_index") if isinstance(annotation.get("start_index"), int) else None
    end = annotation.get("end_index") if isinstance(annotation.get("end_index"), int) else None
    return {"url": url, "title": title[:180], "start": start, "end": end}


def complete_chat(
    messages: list[dict[str, Any]],
    *,
    temperature: float = 0.2,
    response_format: dict[str, Any] | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | None = None,
    include_web_search: bool = False,
) -> dict[str, Any]:
    """Call the official OpenAI API. The key stays in the header and is not logged.

    GPT-6 function calls use the Responses API. Sampling parameters are omitted
    when that model family rejects them. At most one tool call is acted on later.
    """
    config = load_llm_config()
    if not config.enabled or active_adapter(config) is None:
        raise PanelError(503, "LLM_NOT_CONFIGURED", config.reason)
    if (tools or include_web_search) and _tools_need_responses(config.model):
        response = _post(
            config,
            f"{config.base_url}/responses",
            _responses_payload(config, messages, tools=tools, include_web_search=include_web_search),
        )
        return _parse_responses(response)
    response = _post(
        config,
        f"{config.base_url}/chat/completions",
        _chat_payload(
            config,
            messages,
            temperature=temperature,
            response_format=response_format,
            tools=tools,
            tool_choice=tool_choice,
        ),
    )
    return _parse_chat(response)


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
        raise PanelError(502, "LLM_RESPONSE_INVALID", _UNPROCESSABLE)
    return content
