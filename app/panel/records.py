"""Projects, conversations, and saved engineering results owned by one user."""
from __future__ import annotations

import json
from typing import Any

from .db import iso, read, transaction
from .engineering import TOOLS, chart_for, markdown_report, run_tool, summarize
from .errors import PanelError
from .security import new_token, digest
from .subscriptions import charge, sync_user


def _clean(value: str, limit: int, *, allow_empty: bool = False, keep_lines: bool = False) -> str:
    raw = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    if keep_lines:
        text = "\n".join(" ".join(line.split()) for line in raw.split("\n")).strip()
    else:
        text = " ".join(raw.split())
    if any(ord(ch) < 32 and ch != "\n" for ch in text):
        raise PanelError(422, "TEXT_INVALID", "متن واردشده مجاز نیست.")
    if not text and not allow_empty:
        raise PanelError(422, "TEXT_REQUIRED", "این فیلد نباید خالی باشد.")
    if len(text) > limit:
        raise PanelError(422, "TEXT_TOO_LONG", "متن واردشده طولانی است.")
    return text


def create_project(user_id: str, name: str, description: str = "", location_note: str = "") -> dict:
    now = iso()
    project_id = new_token()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO projects (id, user_id, name, description, location_note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                user_id,
                _clean(name, 120),
                _clean(description, 4000, allow_empty=True),
                _clean(location_note, 300, allow_empty=True),
                now,
                now,
            ),
        )
    return get_project(user_id, project_id)


def update_project(user_id: str, project_id: str, payload: dict) -> dict:
    current = get_project(user_id, project_id)
    if payload.get("archived") is True:
        with transaction() as connection:
            connection.execute(
                "UPDATE projects SET archived = 1, updated_at = ? WHERE id = ? AND user_id = ?",
                (iso(), project_id, user_id),
            )
        return {"id": project_id, "name": current["name"], "archived": True}
    name = _clean(payload.get("name", current["name"]), 120)
    description = _clean(payload.get("description", current["description"]), 4000, allow_empty=True)
    location = _clean(payload.get("location_note", current["location_note"]), 300, allow_empty=True)
    with transaction() as connection:
        connection.execute(
            """
            UPDATE projects
            SET name = ?, description = ?, location_note = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (name, description, location, iso(), project_id, user_id),
        )
    return get_project(user_id, project_id)


def _project_row(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "location_note": row["location_note"],
        "external_source": row["external_source"],
        "external_project_id": row["external_project_id"],
        "has_external_snapshot": bool(row["external_snapshot_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_projects(user_id: str) -> list[dict]:
    with read() as connection:
        rows = connection.execute(
            """
            SELECT * FROM projects
            WHERE user_id = ? AND archived = 0
            ORDER BY updated_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [_project_row(row) for row in rows]


def get_project(user_id: str, project_id: str) -> dict:
    with read() as connection:
        row = connection.execute(
            "SELECT * FROM projects WHERE id = ? AND user_id = ? AND archived = 0",
            (project_id, user_id),
        ).fetchone()
    if row is None:
        raise PanelError(404, "PROJECT_NOT_FOUND", "پروژه پیدا نشد.")
    item = _project_row(row)
    if row["external_snapshot_json"]:
        item["external_snapshot"] = json.loads(row["external_snapshot_json"])
    return item


def create_conversation(user_id: str, title: str, project_id: str | None, *, initial_turn_id: str | None = None) -> dict:
    if project_id:
        get_project(user_id, project_id)
    now = iso()
    conversation_id = (digest(json.dumps(["initial-chat-v1", user_id, initial_turn_id]))
                       if initial_turn_id else new_token())
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO conversations (id, user_id, project_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            (conversation_id, user_id, project_id, _clean(title, 160), now, now),
        )
    return get_conversation(user_id, conversation_id)


def list_conversations(user_id: str, query: str | None = None) -> list[dict]:
    sql = """
        SELECT id, project_id, title, created_at, updated_at
        FROM conversations
        WHERE user_id = ?
    """
    params: list[Any] = [user_id]
    text = " ".join(str(query or "").split())
    if text:
        if len(text) > 80:
            raise PanelError(422, "TEXT_TOO_LONG", "متن واردشده طولانی است.")
        needle = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{needle}%"
        sql += """
            AND (
                title LIKE ? ESCAPE '\\'
                OR id IN (
                    SELECT conversation_id FROM messages
                    WHERE user_id = ? AND content LIKE ? ESCAPE '\\'
                )
            )
        """
        params.extend([like, user_id, like])
    sql += " ORDER BY updated_at DESC LIMIT 100"
    with read() as connection:
        rows = connection.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def rename_conversation(user_id: str, conversation_id: str, title: str) -> dict:
    cleaned = _clean(title, 160)
    with transaction() as connection:
        row = _own_conversation(connection, user_id, conversation_id)
        if row is None:
            raise PanelError(404, "CONVERSATION_NOT_FOUND", "گفت‌وگو پیدا نشد.")
        connection.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (cleaned, iso(), conversation_id, user_id),
        )
    return get_conversation(user_id, conversation_id)


def delete_conversation(user_id: str, conversation_id: str) -> dict:
    """Remove one conversation. The project and its analyses stay."""
    with transaction() as connection:
        row = _own_conversation(connection, user_id, conversation_id)
        if row is None:
            raise PanelError(404, "CONVERSATION_NOT_FOUND", "گفت‌وگو پیدا نشد.")
        project_id = row["project_id"]
        retained = connection.execute(
            "SELECT COUNT(*) FROM analyses WHERE user_id = ? AND project_id IS NOT NULL AND project_id = ?",
            (user_id, project_id or ""),
        ).fetchone()[0]
        connection.execute(
            "UPDATE analyses SET conversation_id = NULL WHERE conversation_id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        connection.execute(
            "DELETE FROM assistant_files WHERE user_id = ? AND conversation_id = ?",
            (user_id, conversation_id),
        )
        connection.execute(
            "DELETE FROM messages WHERE conversation_id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        connection.execute(
            "DELETE FROM chat_turn_receipts WHERE conversation_id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        connection.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
    return {
        "deleted": True,
        "conversation_id": conversation_id,
        "project_retained": project_id,
        "analyses_retained": retained,
    }


def _public_message(item) -> dict:
    data = dict(item)
    raw = data.pop("meta_json", None)
    meta = None
    if isinstance(raw, str) and raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            meta = parsed
    data["meta"] = meta
    return data


def get_conversation(user_id: str, conversation_id: str) -> dict:
    with read() as connection:
        row = connection.execute(
            "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if row is None:
            raise PanelError(404, "CONVERSATION_NOT_FOUND", "گفت‌وگو پیدا نشد.")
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
        "messages": [_public_message(item) for item in messages],
    }


def _own_project(connection, user_id: str, project_id: str | None) -> None:
    if not project_id:
        return
    row = connection.execute(
        "SELECT id FROM projects WHERE id = ? AND user_id = ? AND archived = 0",
        (project_id, user_id),
    ).fetchone()
    if row is None:
        raise PanelError(404, "PROJECT_NOT_FOUND", "پروژه پیدا نشد.")


def _own_conversation(connection, user_id: str, conversation_id: str | None):
    if not conversation_id:
        return None
    row = connection.execute(
        "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
        (conversation_id, user_id),
    ).fetchone()
    if row is None:
        raise PanelError(404, "CONVERSATION_NOT_FOUND", "گفت‌وگو پیدا نشد.")
    return row


def execute_analysis(
    user,
    *,
    tool_key: str,
    inputs: dict,
    project_id: str | None,
    conversation_id: str | None,
    user_message: str | None,
) -> dict:
    if tool_key not in TOOLS:
        raise PanelError(404, "TOOL_NOT_CONNECTED", "این قابلیت به موتور VIDA متصل نیست.")
    sync_user(user["id"])
    result = None
    with transaction() as connection:
        _own_project(connection, user["id"], project_id)
        conversation = _own_conversation(connection, user["id"], conversation_id)
        project_id = project_id or (conversation["project_id"] if conversation is not None else None)
        _own_project(connection, user["id"], project_id)
        charge(connection, user, tool_key)
        try:
            result = run_tool(tool_key, inputs)
        except PanelError:
            raise
        analysis_id = new_token()
        now = iso()
        connection.execute(
            """
            INSERT INTO analyses (
                id, user_id, project_id, conversation_id, tool_key, inputs_json, result_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                user["id"],
                project_id,
                conversation_id,
                tool_key,
                json.dumps(inputs, ensure_ascii=False),
                json.dumps(result, ensure_ascii=False),
                now,
            ),
        )
        summary = summarize(tool_key, result)
        if conversation is not None:
            question = _clean(user_message or TOOLS[tool_key]["title"], 8000, keep_lines=True)
            connection.execute(
                """
                INSERT INTO messages (id, conversation_id, user_id, role, content, tool_key, meta_json, created_at)
                VALUES (?, ?, ?, 'user', ?, ?, ?, ?)
                """,
                (new_token(), conversation_id, user["id"], question, tool_key,
                 json.dumps({"context_project_id": project_id}), now),
            )
            connection.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, user_id, role, content, tool_key, analysis_id, meta_json, created_at
                ) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, ?)
                """,
                (new_token(), conversation_id, user["id"], summary, tool_key, analysis_id,
                 json.dumps({"context_project_id": project_id}), now),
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
        from . import project_record

        project_record.note_basis(connection, user["id"], project_id, analysis_id, tool_key, inputs)
    saved = get_analysis(user["id"], analysis_id)
    saved["summary"] = summarize(tool_key, result)
    return saved


def reply_without_tool(user_id: str, conversation_id: str, content: str) -> dict:
    conversation = get_conversation(user_id, conversation_id)
    answer = "NO_LANGUAGE_MODEL"
    now = iso()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO messages (id, conversation_id, user_id, role, content, created_at)
            VALUES (?, ?, ?, 'user', ?, ?)
            """,
            (new_token(), conversation["id"], user_id, _clean(content, 8000, keep_lines=True), now),
        )
        connection.execute(
            """
            INSERT INTO messages (id, conversation_id, user_id, role, content, created_at)
            VALUES (?, ?, ?, 'assistant', ?, ?)
            """,
            (new_token(), conversation["id"], user_id, answer, now),
        )
        connection.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation["id"]),
        )
    return get_conversation(user_id, conversation_id)


def get_analysis(user_id: str, analysis_id: str) -> dict:
    with read() as connection:
        row = connection.execute(
            "SELECT * FROM analyses WHERE id = ? AND user_id = ?",
            (analysis_id, user_id),
        ).fetchone()
    if row is None:
        raise PanelError(404, "ANALYSIS_NOT_FOUND", "تحلیل پیدا نشد.")
    result = json.loads(row["result_json"])
    stale = bool(row["stale"]) if "stale" in row.keys() else False
    report = markdown_report(
            {
                "id": row["id"],
                "tool_title": TOOLS[row["tool_key"]]["title"],
                "created_at": row["created_at"],
                "result": result,
                "summary": summarize(row["tool_key"], result),
            }
        )
    if stale:
        report += "\n\nوضعیت: نیازمند محاسبهٔ مجدد. نتیجهٔ قبلی حذف نشده است.\n"
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "conversation_id": row["conversation_id"],
        "tool_key": row["tool_key"],
        "tool_title": TOOLS[row["tool_key"]]["title"],
        "inputs": json.loads(row["inputs_json"]),
        "result": result,
        "chart": chart_for(row["tool_key"], result),
        "summary": summarize(row["tool_key"], result),
        "created_at": row["created_at"],
        "needs_recalculation": stale,
        "report_markdown": report,
    }


def list_analyses(user_id: str, limit: int = 50) -> list[dict]:
    with read() as connection:
        rows = connection.execute(
            """
            SELECT id, project_id, conversation_id, tool_key, result_json, created_at, stale
            FROM analyses
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    items = []
    for row in rows:
        result = json.loads(row["result_json"])
        items.append(
            {
                "id": row["id"],
                "project_id": row["project_id"],
                "conversation_id": row["conversation_id"],
                "tool_key": row["tool_key"],
                "tool_title": TOOLS[row["tool_key"]]["title"],
                "status": result.get("status"),
                "needs_recalculation": bool(row["stale"]) if "stale" in row.keys() else False,
                "created_at": row["created_at"],
            }
        )
    return items


def dashboard(user) -> dict:
    from .payments import list_transactions
    from .security import public_user
    from .subscriptions import subscription_view

    projects = list_projects(user["id"])
    analyses = list_analyses(user["id"], limit=8)
    return {
        "user": public_user(user),
        "subscription": subscription_view(user),
        "project_count": len(projects),
        "recent_projects": projects[:5],
        "recent_analyses": analyses,
        "recent_payments": list_transactions(user["id"])[:8],
    }

