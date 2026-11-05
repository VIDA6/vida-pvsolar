"""VIDA AI chat orchestrator.

Flow: user message → intent/tool routing → parameter collection → secure tool
execution via Tool Registry → bilingual interpretation with tables/charts.
"""
from __future__ import annotations

import json
import re
from typing import Any

from . import llm_provider
from .engineering import chart_for, summarize
from .errors import PanelError
from .tool_registry import execute_registered_tool, get_tool, list_registry

_TOOL_ALIASES: dict[str, tuple[str, ...]] = {
    "system_sizing": (
        "system sizing", "pv sizing", "solar design", "design a", "size a solar",
        "اندازه‌گذاری", "طراحی سامانه", "طراحی سیستم", "طراحی نیروگاه", "فتوولتائیک",
        "خورشیدی", "کیلووات", "kwp", "kw ",
    ),
    "string_sizing": (
        "string sizing", "mppt", "string layout", "modules per string",
        "رشته", "آرایش رشته", "ام‌پی‌پی‌تی",
    ),
    "bess_sizing": (
        "battery", "bess", "storage", "autonomy",
        "باتری", "ذخیره‌ساز", "ذخیره انرژی", "ذخیره‌سازی",
    ),
    "yield_estimate": (
        "yield", "annual generation", "energy production", "production estimate",
        "برآورد تولید", "تولید انرژی", "تولید سالانه", "بازده ویژه",
    ),
    "financial_model": (
        "financial", "npv", "irr", "payback", "lcoe", "economics", "capex",
        "مالی", "اقتصاد", "بازگشت سرمایه", "ارزش خالص",
    ),
    "cable_calculation": (
        "cable", "voltage drop", "conductor",
        "کابل", "افت ولتاژ", "هادی",
    ),
}


def _detect_language(text: str) -> str:
    persian = len(re.findall(r"[\u0600-\u06FF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return "fa" if persian >= latin and persian > 0 else "en"


def _numbers(text: str) -> list[float]:
    normalized = (
        text.replace("۰", "0").replace("۱", "1").replace("۲", "2").replace("۳", "3")
        .replace("۴", "4").replace("۵", "5").replace("۶", "6").replace("۷", "7")
        .replace("۸", "8").replace("۹", "9")
        .replace("٠", "0").replace("١", "1").replace("٢", "2").replace("٣", "3")
        .replace("٤", "4").replace("٥", "5").replace("٦", "6").replace("٧", "7")
        .replace("٨", "8").replace("٩", "9")
        .replace(",", "")
    )
    values: list[float] = []
    for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(kwh|kwp|kw|w|mwh|m2|m²|%|years?|سال|وات|کیلووات)?", normalized, re.I):
        try:
            values.append(float(match.group(1)))
        except ValueError:
            continue
    return values


def _score_tool(message: str) -> tuple[str | None, float]:
    lowered = message.lower()
    best_id = None
    best_score = 0.0
    for tool_id, aliases in _TOOL_ALIASES.items():
        score = 0.0
        for alias in aliases:
            if alias.lower() in lowered:
                score += 1.0 + min(len(alias), 12) / 20.0
        if score > best_score:
            best_score = score
            best_id = tool_id
    if best_score < 1.0:
        return None, best_score
    return best_id, best_score


def _heuristic_inputs(tool_id: str, message: str) -> dict[str, Any]:
    nums = _numbers(message)
    lowered = message.lower()
    inputs: dict[str, Any] = {}
    if tool_id == "system_sizing":
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(kwh|کیلووات[\s\-]?ساعت)", lowered, re.I):
            inputs["required_daily_energy_kwh"] = float(match.group(1))
            break
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(kwp|کیلووات[\s\-]?پیک|kw(?!\s*h))", lowered, re.I):
            # peak or capacity hint → peak_load_kw when daily energy not set as capacity
            if "peak" in lowered or "پیک" in message:
                inputs["peak_load_kw"] = float(match.group(1))
            break
        if "module_power_w" not in inputs:
            for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(w|وات)\b", lowered, re.I):
                value = float(match.group(1))
                if 50 <= value <= 800:
                    inputs["module_power_w"] = value
                    break
        if "required_daily_energy_kwh" not in inputs and nums:
            # Prefer first large energy-like number as daily energy when units omitted.
            if any(token in lowered for token in ("energy", "مصرف", "انرژی", "daily", "روزانه")):
                inputs["required_daily_energy_kwh"] = nums[0]
            elif any(token in lowered for token in ("peak", "پیک", "load", "بار")):
                inputs["peak_load_kw"] = nums[0]
            elif any(token in lowered for token in ("design", "طراحی", "size", "اندازه", "kw", "کیلووات")):
                inputs["peak_load_kw"] = nums[0]
    elif tool_id == "bess_sizing":
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(kwh|کیلووات[\s\-]?ساعت)", lowered, re.I):
            inputs["required_energy_kwh"] = float(match.group(1))
            break
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(h|hour|hours|ساعت)", lowered, re.I):
            inputs["autonomy_hours"] = float(match.group(1))
            break
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(kw|کیلووات)\b", lowered, re.I):
            inputs["peak_power_kw"] = float(match.group(1))
            break
    elif tool_id == "yield_estimate":
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(kwp|کیلووات[\s\-]?پیک)", lowered, re.I):
            inputs["installed_dc_kwp"] = float(match.group(1))
            break
        if "installed_dc_kwp" not in inputs and nums:
            inputs["installed_dc_kwp"] = nums[0]
        for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(kwh/?kwp|کیلووات[\s\-]?ساعت بر کیلووات)", lowered, re.I):
            inputs["annual_specific_yield_kwh_per_kwp"] = float(match.group(1))
            break
    return inputs


def _missing_required(tool_id: str, inputs: dict[str, Any]) -> list[str]:
    tool = get_tool(tool_id)
    missing: list[str] = []
    for field in tool["fields"]:
        if not field.get("required"):
            continue
        name = field["name"]
        group = field.get("group")
        if group:
            present = (
                f"{group}.{name}" in inputs
                or (isinstance(inputs.get(group), dict) and name in inputs[group])
            )
        else:
            present = name in inputs and inputs[name] not in (None, "")
        if not present:
            missing.append(field.get("label") or name)
    # Tools without explicit required fields still need at least one driver input.
    if not missing and not inputs:
        for field in tool["fields"][:3]:
            missing.append(field.get("label") or field["name"])
    return missing


def _clarify_message(tool_id: str, missing: list[str], lang: str) -> str:
    tool = get_tool(tool_id)
    if lang == "fa":
        lines = [
            f"برای اجرای «{tool['tool_name']}» به پارامترهای بیشتری نیاز است.",
            "لطفاً موارد زیر را ارسال کنید:",
        ]
        lines.extend(f"- {item}" for item in missing[:8])
        lines.append("پس از دریافت ورودی‌ها، محاسبه واقعی موتور VIDA اجرا می‌شود.")
        return "\n".join(lines)
    lines = [
        f"To run “{tool['tool_name']}” I still need a few parameters.",
        "Please provide:",
    ]
    lines.extend(f"- {item}" for item in missing[:8])
    lines.append("Once the inputs are complete, VIDA will run the real engineering engine.")
    return "\n".join(lines)


def _table_from_result(tool_id: str, result: dict[str, Any], lang: str) -> list[dict[str, Any]]:
    body = result.get("result") if isinstance(result.get("result"), dict) else result
    if not isinstance(body, dict):
        return []
    rows: list[dict[str, Any]] = []
    for key, value in body.items():
        if isinstance(value, (int, float, str, bool)) and value != "":
            rows.append(
                {
                    "parameter": key,
                    "value": value,
                    "unit": "",
                }
            )
        if len(rows) >= 24:
            break
    return rows


def _interpret(tool_id: str, result: dict[str, Any], lang: str) -> str:
    tool = get_tool(tool_id)
    summary = summarize(tool_id, result)
    status = result.get("status", "NOT_CHECKED")
    if lang == "fa":
        return (
            f"نتیجه موتور «{tool['tool_name']}» آماده است (وضعیت: {status}).\n"
            f"{summary}\n\n"
            "این خروجی قطعی مخزن مهندسی VIDA است و جایگزین تأیید مهندس مسئول نیست."
        )
    return (
        f"Result from “{tool['tool_name']}” is ready (status: {status}).\n"
        f"{summary}\n\n"
        "This is a deterministic VIDA engineering output and is not a stamped design approval."
    )


def _llm_route(message: str, history: list[dict[str, str]], lang: str) -> dict[str, Any] | None:
    status = llm_provider.provider_status()
    if not status["enabled"]:
        return None
    catalog = [
        {
            "tool_id": row["tool_id"],
            "tool_name": row["tool_name"],
            "description": row["description"],
            "required": [f.get("label") or f["name"] for f in row["fields"] if f.get("required")],
            "fields": [f["name"] if not f.get("group") else f"{f['group']}.{f['name']}" for f in row["fields"]],
        }
        for row in list_registry()
    ]
    system = (
        "You are the VIDA AI engineering orchestrator. "
        "Choose at most one tool_id from the catalog, extract numeric inputs, "
        "or ask for missing parameters. Reply with JSON only: "
        '{"tool_id": string|null, "inputs": object, "assistant_message": string, '
        '"needs_clarification": boolean}.'
    )
    payload = {
        "language": lang,
        "user_message": message,
        "tools": catalog,
        "history_tail": history[-8:],
    }
    content = llm_provider.chat_completions(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        response_format={"type": "json_object"},
    )
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed



def _prior_collection(history: list[dict[str, Any]] | None) -> tuple[str | None, dict[str, Any], str | None]:
    """Continue a clarification in the same conversation instead of dropping collected inputs."""
    for item in reversed(history or []):
        if item.get("role") != "assistant":
            continue
        meta = item.get("meta")
        if not isinstance(meta, dict):
            return None, {}, None
        mode = meta.get("mode") if isinstance(meta.get("mode"), str) else None
        tool_id = meta.get("tool_id") if isinstance(meta.get("tool_id"), str) else None
        collected = meta.get("collected_inputs") if isinstance(meta.get("collected_inputs"), dict) else {}
        if mode == "clarification" and tool_id:
            return tool_id, dict(collected), mode
        return None, {}, mode
    return None, {}, None


def _parse_labeled_inputs(tool_id: str, text: str) -> dict[str, Any]:
    """Read explicit name:value or Persian-label:value pairs. Unlabeled numbers are not guessed."""
    try:
        tool = get_tool(tool_id)
    except PanelError:
        return {}
    found: dict[str, Any] = {}
    for field in tool["fields"]:
        name = str(field.get("name") or "")
        group = field.get("group")
        key = f"{group}.{name}" if group else name
        labels = [name, name.replace("_", " ")]
        if group:
            labels.extend((f"{group}.{name}", f"{group} {name.replace('_', ' ')}"))
        short = re.sub(r"\s*\([^)]*\)\s*", "", str(field.get("label") or "")).strip()
        if short:
            labels.append(short)
        value = None
        options = [str(item) for item in (field.get("options") or [])]
        for label in labels:
            if not label:
                continue
            match = re.search(
                rf"(?:^|[\s,;]){re.escape(label)}\s*[:=]\s*([^\n,;]+)",
                text,
                flags=re.IGNORECASE,
            )
            if match is None:
                continue
            raw = match.group(1).strip().strip("`\"'")
            if options:
                for option in options:
                    if option.lower() == raw.lower():
                        value = option
                        break
            elif re.fullmatch(r"-?\d+", raw):
                value = int(raw)
            elif re.fullmatch(r"-?\d+\.\d+", raw):
                value = float(raw)
            elif raw:
                value = raw
            if value is not None:
                break
        if value is not None:
            found[key] = value
    return found


def _conceptual_question(message: str) -> bool:
    """Keep explanatory questions away from numeric tools unless explicitly requested."""
    lowered = message.lower().strip()
    explanations = (
        "چیست", "چیست؟", "توضیح بده", "تفاوت", "مفهوم", "چرا ",
        "تعریف", "مزایا", "معایب", "what is", "explain", "why ",
        "difference between", "compare", "how does", "principle",
    )
    actions = (
        "محاسبه کن", "حساب کن", "طراحی کن", "سایز کن", "برآورد کن",
        "calculate", "compute", "size ", "design ", "estimate ",
    )
    return any(word in lowered for word in explanations) and not any(
        word in lowered for word in actions
    )


def _engineering_chat(message: str, history: list[dict[str, str]], lang: str) -> str:
    """Free-form scientific explanation; calculations remain in the tool path."""
    system = (
        "You are VIDA AI, an energy-systems engineering research assistant. "
        "Answer the user's question directly in Persian when language is fa, "
        "otherwise in English. Explain equations, assumptions, units, and limitations "
        "when relevant. Never claim to have run a numerical engineering tool unless "
        "one was actually executed. Do not invent citations or measured results. "
        "When numerical validation is needed, identify the missing inputs."
    )
    context = [
        {"role": item["role"], "content": item["content"]}
        for item in history[-8:]
        if item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str)
    ]
    return llm_provider.chat_completions(
        [{"role": "system", "content": system}, *context, {"role": "user", "content": message}]
    )



def orchestrate(
    *,
    message: str,
    history: list[dict[str, str]] | None = None,
    preferred_tool: str | None = None,
    language_hint: str | None = None,
    execute: bool = True,
) -> dict[str, Any]:
    text = (message or "").strip()
    if not text:
        raise PanelError(422, "EMPTY_MESSAGE", "پیام خالی است.")
    if len(text) > 8000:
        raise PanelError(413, "MESSAGE_TOO_LARGE", "پیام بیش از حد طولانی است.")

    lang = language_hint if language_hint in {"fa", "en"} else _detect_language(text)
    history = history or []
    llm_meta = llm_provider.provider_status()
    registered = {row["tool_id"] for row in list_registry()}

    # Conceptual questions must not accidentally trigger a calculation tool.
    conceptual = not preferred_tool and _conceptual_question(text)
    routed = None if conceptual else _llm_route(text, history, lang)
    tool_id = preferred_tool if preferred_tool in registered else None
    inputs: dict[str, Any] = {}
    assistant_override = None

    if routed:
        candidate = routed.get("tool_id")
        if isinstance(candidate, str) and candidate in registered:
            tool_id = tool_id or candidate
        if isinstance(routed.get("inputs"), dict):
            inputs.update({k: v for k, v in routed["inputs"].items() if v not in (None, "")})
        if routed.get("needs_clarification") and isinstance(routed.get("assistant_message"), str):
            assistant_override = routed["assistant_message"]

    prior_tool, prior_inputs, prior_mode = _prior_collection(history)
    scored_id, score = (None, 0.0) if conceptual else _score_tool(text)
    if tool_id is None and not conceptual:
        if prior_mode == "clarification" and prior_tool in registered:
            if scored_id and scored_id != prior_tool and score >= 2:
                tool_id = scored_id
            else:
                tool_id = prior_tool
                inputs = {**prior_inputs, **inputs}
        elif scored_id:
            tool_id = scored_id

    if tool_id is None:
        available = ", ".join(sorted(registered))
        if lang == "fa":
            content = (
                "آماده کمک برای محاسبات مهندسی VIDA هستم. "
                f"ابزارهای متصل: {available}. "
                "مثلاً بگویید: «یک سامانه ۵۰ کیلوواتی طراحی کن» یا «ظرفیت باتری با ۸ ساعت خوداتکایی»."
            )
        else:
            content = (
                "I can run VIDA engineering tools for you. "
                f"Connected tools: {available}. "
                "Try: “Design a 50 kW PV system” or “Size a battery for 8 hours autonomy”."
            )
        if assistant_override:
            content = assistant_override
        elif llm_meta["enabled"]:
            content = _engineering_chat(text, history, lang)
        return {
            "mode": "conversation",
            "language": lang,
            "tool_id": None,
            "needs_clarification": False,
            "assistant_message": content,
            "tables": [],
            "charts": None,
            "analysis": None,
            "llm": {"used": bool(routed) or llm_meta["enabled"], "status": llm_meta},
        }

    fresh = _heuristic_inputs(tool_id, text)
    labeled = _parse_labeled_inputs(tool_id, text)
    if prior_tool == tool_id and prior_mode == "clarification":
        inputs = {**prior_inputs, **fresh, **inputs, **labeled}
    elif inputs:
        inputs = {**fresh, **inputs, **labeled}
    else:
        inputs = {**fresh, **labeled}
    inputs = {key: value for key, value in inputs.items() if value not in (None, "")}
    missing = _missing_required(tool_id, inputs)
    if missing or (assistant_override and routed and routed.get("needs_clarification")):
        return {
            "mode": "clarification",
            "language": lang,
            "tool_id": tool_id,
            "needs_clarification": True,
            "missing_parameters": missing,
            "assistant_message": assistant_override or _clarify_message(tool_id, missing, lang),
            "collected_inputs": inputs,
            "tables": [],
            "charts": None,
            "analysis": None,
            "llm": {"used": bool(routed), "status": llm_meta},
        }

    if not execute:
        return {
            "mode": "ready_to_execute",
            "language": lang,
            "tool_id": tool_id,
            "needs_clarification": False,
            "collected_inputs": inputs,
            "assistant_message": "",
            "tables": [],
            "charts": None,
            "analysis": None,
            "llm": {"used": bool(routed), "status": llm_meta},
        }

    executed = execute_registered_tool(tool_id, inputs)
    engine_result = executed["result"]
    interpretation = _interpret(tool_id, engine_result, lang)
    chart = chart_for(tool_id, engine_result)
    return {
        "mode": "engineering_result",
        "language": lang,
        "tool_id": tool_id,
        "needs_clarification": False,
        "assistant_message": interpretation,
        "collected_inputs": executed["inputs"],
        "tables": _table_from_result(tool_id, engine_result, lang),
        "charts": chart,
        "analysis": {
            "tool_id": tool_id,
            "result": engine_result,
            "summary": summarize(tool_id, engine_result),
        },
        "llm": {"used": bool(routed), "status": llm_meta},
    }
