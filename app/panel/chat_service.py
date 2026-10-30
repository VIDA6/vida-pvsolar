"""Persist chat turns through the AI orchestrator with subscription enforcement."""
from __future__ import annotations

import json
from typing import Any

from .ai_orchestrator import _interpret, _table_from_result, orchestrate
from .db import iso, transaction
from .engineering import chart_for, summarize
from .errors import PanelError
from .security import new_token
from .subscriptions import charge, sync_user
from .tool_registry import execute_registered_tool
from . import records, llm_provider


def _history(user_id: str, conversation_id: str) -> list[dict[str, str]]:
    conversation = records.get_conversation(user_id, conversation_id)
    history: list[dict[str, str]] = []
    for item in conversation.get("messages") or []:
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str):
            history.append({"role": role, "content": content})
    return history



def _hybrid_interpretation(
    *,
    question: str,
    tool_id: str,
    inputs: dict[str, Any],
    result: dict[str, Any],
    language: str,
    history: list[dict[str, str]],
    fallback: str,
) -> tuple[str, bool]:
    """Interpret an already-computed result without changing authoritative numbers."""
    if not llm_provider.provider_status()["enabled"]:
        return fallback, False
    system = (
        "You are VIDA AI's engineering result interpreter. The JSON tool result "
        "is authoritative. Explain it in the requested language, including "
        "assumptions, units, uncertainties, and engineering limitations. "
        "Do not invent, recalculate, or alter numeric outputs, citations, "
        "or tool execution status. If a requested quantity is missing, say so. "
        "Clearly distinguish input assumptions from computed values."
    )
    context = {
        "question": question,
        "language": language,
        "tool_id": tool_id,
        "inputs": inputs,
        "tool_result": result,
        "history_tail": history[-4:],
    }
    try:
        answer = llm_provider.chat_completions(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False, default=str)},
            ],
        )
        if not isinstance(answer, str) or not answer.strip():
            return fallback, False
        return answer.strip(), True
    except (PanelError, ValueError, TypeError, KeyError):
        # Numerical tool results remain available even if LLM interpretation fails.
        return fallback, False



def chat_turn(
    user,
    *,
    conversation_id: str,
    content: str,
    preferred_tool: str | None = None,
    project_id: str | None = None,
    language: str | None = None,
    inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one authenticated chat turn and persist user/assistant messages."""
    conversation = records.get_conversation(user["id"], conversation_id)
    sync_user(user["id"])
    history = _history(user["id"], conversation_id)

    # Client-supplied complete tool payload keeps the previous explicit path.
    if preferred_tool and isinstance(inputs, dict) and inputs:
        saved = records.execute_analysis(
            user,
            tool_key=preferred_tool,
            inputs=inputs,
            project_id=project_id or conversation.get("project_id"),
            conversation_id=conversation_id,
            user_message=content,
        )
        return {
            "conversation": records.get_conversation(user["id"], conversation_id),
            "orchestration": {
                "mode": "engineering_result",
                "tool_id": preferred_tool,
                "assistant_message": saved.get("summary") or "",
                "tables": [],
                "charts": saved.get("chart"),
                "analysis": saved,
                "needs_clarification": False,
            },
        }

    decision = orchestrate(
        message=content,
        history=history,
        preferred_tool=preferred_tool,
        language_hint=language,
        execute=False,
    )

    now = iso()
    analysis_id = None
    tool_id = decision.get("tool_id")
    assistant_text = decision.get("assistant_message") or ""
    orchestration = dict(decision)

    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO messages (id, conversation_id, user_id, role, content, tool_key, created_at)
            VALUES (?, ?, ?, 'user', ?, ?, ?)
            """,
            (
                new_token(),
                conversation_id,
                user["id"],
                records._clean(content, 8000, keep_lines=True),
                tool_id,
                now,
            ),
        )

        if decision.get("mode") == "ready_to_execute" and tool_id:
            # Enforce subscription/quota before any real engine call.
            charge(connection, user, tool_id)
            collected = decision.get("collected_inputs") or {}
            try:
                executed = execute_registered_tool(tool_id, collected)
            except PanelError:
                raise
            engine_result = executed["result"]
            lang = decision.get("language") or "en"
            deterministic_text = _interpret(tool_id, engine_result, lang)
            assistant_text, hybrid_used = _hybrid_interpretation(
                question=content,
                tool_id=tool_id,
                inputs=executed["inputs"],
                result=engine_result,
                language=lang,
                history=history,
                fallback=deterministic_text,
            )
            analysis_id = new_token()
            connection.execute(
                """
                INSERT INTO analyses (
                    id, user_id, project_id, conversation_id, tool_key, inputs_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id,
                    user["id"],
                    project_id or conversation.get("project_id"),
                    conversation_id,
                    tool_id,
                    json.dumps(executed["inputs"], ensure_ascii=False),
                    json.dumps(engine_result, ensure_ascii=False),
                    now,
                ),
            )
            orchestration = {
                "mode": "engineering_result",
                "language": lang,
                "tool_id": tool_id,
                "needs_clarification": False,
                "assistant_message": assistant_text,
                "collected_inputs": executed["inputs"],
                "tables": _table_from_result(tool_id, engine_result, lang),
                "charts": chart_for(tool_id, engine_result),
                "analysis": {
                    "tool_id": tool_id,
                    "result": engine_result,
                    "summary": summarize(tool_id, engine_result),
                },
                "llm": {**(decision.get("llm") or {}), "hybrid_interpretation_used": hybrid_used},
            }
            connection.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, user_id, role, content, tool_key, analysis_id, created_at
                ) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?)
                """,
                (
                    new_token(),
                    conversation_id,
                    user["id"],
                    records._clean(assistant_text, 16000, keep_lines=True),
                    tool_id,
                    analysis_id,
                    now,
                ),
            )
        else:
            connection.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, user_id, role, content, tool_key, created_at
                ) VALUES (?, ?, ?, 'assistant', ?, ?, ?)
                """,
                (
                    new_token(),
                    conversation_id,
                    user["id"],
                    records._clean(assistant_text, 16000, keep_lines=True),
                    tool_id,
                    now,
                ),
            )

        connection.execute(
            "UPDATE conversations SET updated_at = ?, project_id = COALESCE(?, project_id) WHERE id = ?",
            (now, project_id, conversation_id),
        )
        if project_id:
            connection.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?",
                (now, project_id),
            )

    payload = {
        "conversation": records.get_conversation(user["id"], conversation_id),
        "orchestration": orchestration,
    }
    if analysis_id:
        analysis = records.get_analysis(user["id"], analysis_id)
        payload["orchestration"]["analysis"] = analysis
        payload["orchestration"]["charts"] = analysis.get("chart") or orchestration.get("charts")
    return payload
