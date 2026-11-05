"""Persist chat turns through the AI orchestrator with subscription enforcement."""
from __future__ import annotations

import json
import re
from datetime import timedelta, timezone
from typing import Any

from .ai_orchestrator import _numbers_in_text, _origin_note, _same_number, _table_from_result, orchestrate
from .assistant_eval import record as record_eval
from .db import iso, parse_iso, transaction, utcnow
from .engineering import chart_for, summarize
from .errors import PanelError
from .security import new_token
from .subscriptions import charge, sync_user
from .tool_registry import execute_registered_tool, get_tool
from . import records, llm_provider
from .stage3_import import project_inputs_for

_TURN_ID = re.compile(r"^[A-Za-z0-9_-]{8,80}$")


def _history(user_id: str, conversation_id: str) -> list[dict[str, Any]]:
    conversation = records.get_conversation(user_id, conversation_id)
    history: list[dict[str, Any]] = []
    for item in conversation.get("messages") or []:
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str):
            history.append({"role": role, "content": content, "meta": item.get("meta")})
    return history



def _authoritative_message(
    *,
    tool_id: str,
    inputs: dict[str, Any],
    result: dict[str, Any],
    analysis_id: str,
    language: str,
    origins: dict[str, str] | None = None,
) -> str:
    """Server-owned result. The model cannot replace this block."""
    tool = get_tool(tool_id)
    status = str(result.get("status") or "NOT_CHECKED")
    summary = summarize(tool_id, result)
    report = f"/panel/api/analyses/{analysis_id}/report"
    used = ", ".join(f"{key}={value}" for key, value in inputs.items())
    assumptions = result.get("assumptions") if isinstance(result.get("assumptions"), list) else []
    limitations = result.get("limitations") if isinstance(result.get("limitations"), list) else []
    if language == "fa":
        lines = [
            f"نتیجه معتبر موتور ویدا برای تحلیل {analysis_id} (وضعیت موتور: {status}).",
            "این خروجی طراحی نهایی تأییدشده نیست.",
            summary,
            f"ورودی‌های استفاده‌شده: {used}" if used else "ورودی ثبت‌شده‌ای در این اجرا نیست.",
            f"گزارش همین تحلیل: {report}",
        ]
        if assumptions:
            lines.append("فرض‌های ثبت‌شده موتور: " + "؛ ".join(str(item) for item in assumptions[:6]))
        if limitations:
            lines.append("محدودیت‌ها: " + "؛ ".join(str(item) for item in limitations[:4]))
        if status.upper() != "PASS":
            lines.append("وضعیت موتور PASS نیست؛ این خروجی را طراحی نهایی در نظر نگیرید.")
        note = _origin_note(origins, inputs, language)
        if note:
            lines.append(note)
        return "\n".join(lines)
    lines = [
        f"Authoritative VIDA engine result for analysis {analysis_id} (engine status: {status}).",
        "This output is not a stamped final design.",
        summary,
        f"Inputs used: {used}" if used else "This run has no recorded inputs.",
        f"Report for this analysis: {report}",
    ]
    if assumptions:
        lines.append("Engine assumptions: " + "; ".join(str(item) for item in assumptions[:6]))
    if limitations:
        lines.append("Limitations: " + "; ".join(str(item) for item in limitations[:4]))
    if status.upper() != "PASS":
        lines.append("The engine status is not PASS. Do not treat this output as a final design.")
    note = _origin_note(origins, inputs, language)
    if note:
        lines.append(note)
    return "\n".join(lines)


def _explanation_allowed(answer: str, result: dict[str, Any], question: str, analysis_id: str) -> bool:
    known = _numbers_in_text(json.dumps(result, ensure_ascii=False, default=str))
    known.extend(_numbers_in_text(question))
    known.extend(_numbers_in_text(analysis_id))
    if any(not any(_same_number(number, item) for item in known) for number in _numbers_in_text(answer)):
        return False
    status = str(result.get("status") or "") if isinstance(result, dict) else ""
    if "pass" in answer.lower() and status.upper() != "PASS":
        return False
    for found in re.findall(r"/panel/api/analyses/([A-Za-z0-9_-]+)/report", answer):
        if found != analysis_id:
            return False
    return True


def _hybrid_interpretation(
    *,
    question: str,
    tool_id: str,
    inputs: dict[str, Any],
    result: dict[str, Any],
    language: str,
    history: list[dict[str, str]],
    fallback: str,
    analysis_id: str | None = None,
) -> tuple[str, bool]:
    """Interpret an already-computed result without changing authoritative numbers."""
    if not llm_provider.provider_status()["enabled"]:
        return fallback, False
    system = (
        "You are VIDA AI's engineering result interpreter. The JSON tool result "
        "is authoritative. Explain it in the requested language, including "
        "assumptions, units, uncertainties, and engineering limitations. "
        "Do not invent, recalculate, or alter numeric outputs, citations, "
        "or tool execution status. Do not invent a report link or analysis id. "
        "If a requested quantity is missing, say so. "
        "Clearly distinguish input assumptions from computed values."
    )
    labels = {}
    try:
        labels = {
            (f"{field['group']}.{field['name']}" if field.get("group") else field["name"]): field.get("label")
            for field in get_tool(tool_id)["fields"]
        }
    except PanelError:
        labels = {}
    context = {
        "question": question,
        "language": language,
        "tool_id": tool_id,
        "inputs": inputs,
        "input_labels": labels,
        "analysis_id": analysis_id,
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
        answer = answer.strip()
        if not _explanation_allowed(answer, result, question, analysis_id or ""):
            return fallback, False
        return answer, True
    except (PanelError, ValueError, TypeError, KeyError):
        # Numerical tool results remain available even if LLM interpretation fails.
        return fallback, False



def _normalize_turn_id(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if _TURN_ID.fullmatch(text) is None:
        raise PanelError(422, "TURN_ID_INVALID", "شناسه تلاش نامعتبر است.")
    return text


def _claim_turn(user_id: str, conversation_id: str, turn_id: str) -> dict[str, Any] | None:
    """Reserve one chat attempt. A completed attempt is returned without running again."""
    with transaction() as connection:
        row = connection.execute(
            """
            SELECT response_json, created_at
            FROM chat_turn_receipts
            WHERE user_id = ? AND conversation_id = ? AND client_turn_id = ?
            """,
            (user_id, conversation_id, turn_id),
        ).fetchone()
        if row and row["response_json"]:
            return json.loads(row["response_json"])
        if row:
            created = parse_iso(row["created_at"])
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            if utcnow() - created < timedelta(seconds=120):
                raise PanelError(
                    409,
                    "TURN_IN_PROGRESS",
                    "این پیام هنوز در حال پردازش است. کمی بعد همان تلاش را تکرار کنید.",
                )
            connection.execute(
                """
                DELETE FROM chat_turn_receipts
                WHERE user_id = ? AND conversation_id = ? AND client_turn_id = ?
                """,
                (user_id, conversation_id, turn_id),
            )
        connection.execute(
            """
            INSERT INTO chat_turn_receipts (
                user_id, conversation_id, client_turn_id, response_json, created_at
            ) VALUES (?, ?, ?, NULL, ?)
            """,
            (user_id, conversation_id, turn_id, iso()),
        )
    return None


def _release_turn(user_id: str, conversation_id: str, turn_id: str) -> None:
    with transaction() as connection:
        connection.execute(
            """
            DELETE FROM chat_turn_receipts
            WHERE user_id = ? AND conversation_id = ? AND client_turn_id = ? AND response_json IS NULL
            """,
            (user_id, conversation_id, turn_id),
        )


def _store_receipt(connection, user_id: str, conversation_id: str, turn_id: str, payload: dict) -> None:
    connection.execute(
        """
        UPDATE chat_turn_receipts
        SET response_json = ?
        WHERE user_id = ? AND conversation_id = ? AND client_turn_id = ?
        """,
        (json.dumps(payload, ensure_ascii=False, default=str), user_id, conversation_id, turn_id),
    )


def _message_meta(orchestration: dict[str, Any], analysis_id: str | None) -> str:
    analysis = orchestration.get("analysis") if isinstance(orchestration.get("analysis"), dict) else {}
    result = analysis.get("result") if isinstance(analysis.get("result"), dict) else {}
    return json.dumps(
        {
            "mode": orchestration.get("mode"),
            "tool_id": orchestration.get("tool_id"),
            "needs_clarification": bool(orchestration.get("needs_clarification")),
            "missing_parameters": orchestration.get("missing_parameters") or [],
            "collected_inputs": orchestration.get("collected_inputs") or {},
            "tables": orchestration.get("tables") or [],
            "charts": orchestration.get("charts"),
            "result_status": result.get("status"),
            "analysis_id": analysis_id,
            "llm_used": bool((orchestration.get("llm") or {}).get("used")),
            "sources": [
                {"source": item.get("source"), "version": item.get("version"), "title": item.get("title")}
                for item in (orchestration.get("sources") or [])
                if isinstance(item, dict)
            ],
            "input_origins": orchestration.get("input_origins") or {},
            "facts": orchestration.get("facts") if isinstance(orchestration.get("facts"), dict) else {},
        },
        ensure_ascii=False,
        default=str,
    )


def _snapshot(connection, user_id: str, conversation_id: str) -> dict[str, Any]:
    row = connection.execute(
        "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
        (conversation_id, user_id),
    ).fetchone()
    messages = connection.execute(
        """
        SELECT id, role, content, tool_key, analysis_id, meta_json, created_at
        FROM messages
        WHERE conversation_id = ? AND user_id = ?
        ORDER BY created_at ASC
        """,
        (conversation_id, user_id),
    ).fetchall()
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "title": row["title"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "messages": [records._public_message(item) for item in messages],
    }


def chat_turn(
    user,
    *,
    conversation_id: str,
    content: str,
    preferred_tool: str | None = None,
    project_id: str | None = None,
    language: str | None = None,
    inputs: dict[str, Any] | None = None,
    client_turn_id: str | None = None,
) -> dict[str, Any]:
    """Run one authenticated chat turn and persist user/assistant messages."""
    turn_id = _normalize_turn_id(client_turn_id)
    records.get_conversation(user["id"], conversation_id)
    sync_user(user["id"])
    claimed = False
    if turn_id:
        cached = _claim_turn(user["id"], conversation_id, turn_id)
        if cached is not None:
            return cached
        claimed = True
    try:
        result = _perform_turn(
            user,
            conversation_id=conversation_id,
            content=content,
            preferred_tool=preferred_tool,
            project_id=project_id,
            language=language,
            inputs=inputs,
            client_turn_id=turn_id,
        )
        orchestration = result.get("orchestration") if isinstance(result, dict) else {}
        record_eval({
            "mode": orchestration.get("mode"),
            "tool_id": orchestration.get("tool_id"),
            "error_code": None,
            "source_count": len(orchestration.get("sources") or []),
            "llm_used": bool((orchestration.get("llm") or {}).get("used")),
            "quota_charged": orchestration.get("mode") == "engineering_result",
        })
        return result
    except Exception as exc:
        record_eval({
            "mode": None,
            "tool_id": None,
            "error_code": getattr(exc, "code", None) or type(exc).__name__,
            "source_count": 0,
            "llm_used": False,
            "quota_charged": False,
        })
        if claimed and turn_id:
            _release_turn(user["id"], conversation_id, turn_id)
        raise


def _perform_turn(
    user,
    *,
    conversation_id: str,
    content: str,
    preferred_tool: str | None,
    project_id: str | None,
    language: str | None,
    inputs: dict[str, Any] | None,
    client_turn_id: str | None,
) -> dict[str, Any]:
    conversation = records.get_conversation(user["id"], conversation_id)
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
        payload = {
            "conversation": records.get_conversation(user["id"], conversation_id),
            "orchestration": {
                "mode": "engineering_result",
                "tool_id": preferred_tool,
                "assistant_message": saved.get("summary") or "",
                "collected_inputs": saved.get("inputs") or inputs,
                "tables": [],
                "charts": saved.get("chart"),
                "analysis": saved,
                "needs_clarification": False,
            },
        }
        if client_turn_id:
            with transaction() as connection:
                _store_receipt(connection, user["id"], conversation_id, client_turn_id, payload)
        return payload

    decision = orchestrate(
        message=content,
        history=history,
        preferred_tool=preferred_tool,
        language_hint=language,
        execute=False,
        project_inputs=project_inputs_for(user["id"], conversation),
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
            analysis_id = new_token()
            deterministic_text = _authoritative_message(
                tool_id=tool_id,
                inputs=executed["inputs"],
                result=engine_result,
                analysis_id=analysis_id,
                language=lang,
                origins=decision.get("input_origins") if isinstance(decision.get("input_origins"), dict) else None,
            )
            explanation, hybrid_used = _hybrid_interpretation(
                question=content,
                tool_id=tool_id,
                inputs=executed["inputs"],
                result=engine_result,
                language=lang,
                history=history,
                fallback="",
                analysis_id=analysis_id,
            )
            assistant_text = deterministic_text if not hybrid_used else f"{deterministic_text}\n\n{explanation}"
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
                "input_origins": decision.get("input_origins") or {},
                "tables": _table_from_result(tool_id, engine_result, lang),
                "charts": chart_for(tool_id, engine_result),
                "analysis": {
                    "id": analysis_id,
                    "tool_id": tool_id,
                    "inputs": executed["inputs"],
                    "result": engine_result,
                    "summary": summarize(tool_id, engine_result),
                },
                "llm": {**(decision.get("llm") or {}), "hybrid_interpretation_used": hybrid_used},
            }
            connection.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, user_id, role, content, tool_key, analysis_id, meta_json, created_at
                ) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, ?)
                """,
                (
                    new_token(),
                    conversation_id,
                    user["id"],
                    records._clean(assistant_text, 16000, keep_lines=True),
                    tool_id,
                    analysis_id,
                    _message_meta(orchestration, analysis_id),
                    now,
                ),
            )
        else:
            connection.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, user_id, role, content, tool_key, meta_json, created_at
                ) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?)
                """,
                (
                    new_token(),
                    conversation_id,
                    user["id"],
                    records._clean(assistant_text, 16000, keep_lines=True),
                    tool_id,
                    _message_meta(orchestration, None),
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
            "conversation": _snapshot(connection, user["id"], conversation_id),
            "orchestration": orchestration,
        }
        if client_turn_id:
            _store_receipt(connection, user["id"], conversation_id, client_turn_id, payload)
    return payload
