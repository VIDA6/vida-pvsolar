"""Versioned project facts shared by chat and saved calculations.

Each value keeps a unit and a source. SolarSanj facts stay locked until the
user explicitly replaces them. Replacing a fact marks dependent analyses as
needing recalculation and leaves the previous result and revision history in
place. Restoring a revision appends a new revision; it does not delete history.
"""
from __future__ import annotations

import json
import math
from typing import Any

from .db import iso, read, transaction
from .errors import PanelError
from .security import new_token

SCHEMA = "vida.project.v1"
SOURCES = ("user", "file", "solarsanj", "web", "assumption", "engine")

# Server-owned units. A client cannot relabel a quantity.
_FIELDS: dict[tuple[str, str], tuple[str, str, tuple[str, ...] | None]] = {
    ("client", "need"): ("text", "", None),
    ("system", "mount"): ("enum", "", ("roof", "ground", "unknown")),
    ("system", "installation"): ("text", "", None),
    ("site", "note"): ("text", "", None),
    ("loads", "required_daily_energy_kwh"): ("number", "kWh/day", None),
    ("loads", "peak_load_kw"): ("number", "kW", None),
    ("assumptions", "note"): ("text", "", None),
    ("constraints", "note"): ("text", "", None),
}

# Tool field fed by a stored fact. Daily energy is not copied into battery energy.
_TOOL_FIELDS = {
    ("system_sizing", "loads", "required_daily_energy_kwh"): "required_daily_energy_kwh",
    ("system_sizing", "loads", "peak_load_kw"): "peak_load_kw",
    ("bess_sizing", "loads", "peak_load_kw"): "peak_power_kw",
}


def _blank() -> dict[str, Any]:
    return {"schema": SCHEMA, "facts": [], "references": []}


def _same(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left == right
    try:
        return math.isfinite(float(left)) and math.isfinite(float(right)) and float(left) == float(right)
    except (TypeError, ValueError):
        return left == right


def _clean_text(value: Any) -> str:
    text = " ".join(str(value or "").split())
    if not text or len(text) > 500:
        raise PanelError(422, "RECORD_VALUE_INVALID", "مقدار این فیلد قابل ثبت نیست.")
    if any(ord(ch) < 32 for ch in text):
        raise PanelError(422, "RECORD_VALUE_INVALID", "مقدار این فیلد قابل ثبت نیست.")
    return text


def _normalize(section: str, key: str, value: Any) -> tuple[Any, str]:
    spec = _FIELDS.get((section, key))
    if spec is None:
        raise PanelError(422, "RECORD_FIELD_UNKNOWN", "این فیلد در رکورد پروژه تعریف نشده است.")
    kind, unit, options = spec
    if kind == "number":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise PanelError(422, "RECORD_VALUE_INVALID", "مقدار عددی این فیلد قابل ثبت نیست.") from None
        if not math.isfinite(number) or number < 0:
            raise PanelError(422, "RECORD_VALUE_INVALID", "مقدار عددی این فیلد قابل ثبت نیست.")
        return number, unit
    text = _clean_text(value)
    if kind == "enum" and options is not None and text not in options:
        raise PanelError(422, "RECORD_VALUE_INVALID", "مقدار این فیلد در فهرست مجاز نیست.")
    return text, unit


def _facts(document: dict[str, Any]) -> list[dict[str, Any]]:
    raw = document.get("facts")
    return [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


def _find(document: dict[str, Any], section: str, key: str) -> dict[str, Any] | None:
    for item in _facts(document):
        if item.get("section") == section and item.get("key") == key:
            return item
    return None


def _load(connection, user_id: str, project_id: str) -> tuple[dict[str, Any], int]:
    project = connection.execute(
        "SELECT id FROM projects WHERE id = ? AND user_id = ? AND archived = 0",
        (project_id, user_id),
    ).fetchone()
    if project is None:
        raise PanelError(404, "PROJECT_NOT_FOUND", "پروژه پیدا نشد.")
    row = connection.execute(
        "SELECT revision, document_json FROM project_records WHERE project_id = ? AND user_id = ?",
        (project_id, user_id),
    ).fetchone()
    if row is None:
        return _blank(), 0
    try:
        document = json.loads(row["document_json"])
    except json.JSONDecodeError:
        document = _blank()
    if not isinstance(document, dict):
        document = _blank()
    document.setdefault("schema", SCHEMA)
    document.setdefault("facts", [])
    document.setdefault("references", [])
    return document, int(row["revision"])


def _public(project_id: str, revision: int, document: dict[str, Any]) -> dict[str, Any]:
    return {
        "project_id": project_id,
        "schema": SCHEMA,
        "revision": revision,
        "facts": _facts(document),
        "load_profile": document.get("load_profile") or {},
        "references": document.get("references") if isinstance(document.get("references"), list) else [],
    }


def get_record(user_id: str, project_id: str) -> dict[str, Any]:
    with read() as connection:
        document, revision = _load(connection, user_id, project_id)
    return _public(project_id, revision, document)


def context_for_chat(user_id: str, project_id: str | None) -> dict[str, Any] | None:
    """Read bounded facts from this user's active project, never another account."""
    if not project_id:
        return None
    try:
        record = get_record(user_id, project_id)
    except PanelError as exc:
        if exc.status == 404:
            return None
        raise
    facts = []
    for fact in record["facts"]:
        if (fact.get("section"), fact.get("key")) not in _FIELDS:
            continue
        facts.append({key: fact.get(key) for key in (
            "section", "key", "value", "unit", "source", "source_ref", "locked",
        )})
    from .project_loads import page
    loads = page(user_id, project_id, limit=20)
    if loads.get('profile_modified'):
        facts = [f for f in facts if f.get('section') != 'loads']
        if loads['totals']['daily_energy_kwh'] is not None:
            facts.append({'section':'loads','key':'required_daily_energy_kwh',
                          'value':loads['totals']['daily_energy_kwh'],'unit':'kWh/day',
                          'source':'engine','source_ref':'user-duration-correction'})
    if loads.get('energy_needs_review'):
        facts = [f for f in facts if not (f.get('section')=='loads' and f.get('key')=='required_daily_energy_kwh')]
    return {"schema": record["schema"], "revision": record["revision"], "facts": facts,
            "loads": loads, "loads_reader": "read_project_loads (offset, limit); reads only this owned project"} if facts or loads["total"] else None


def _write(connection, user_id: str, project_id: str, document: dict[str, Any], revision: int) -> None:
    now = iso()
    payload = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    connection.execute(
        """
        INSERT INTO project_records (project_id, user_id, revision, document_json, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(project_id) DO UPDATE SET
            revision = excluded.revision,
            document_json = excluded.document_json,
            updated_at = excluded.updated_at
        """,
        (project_id, user_id, revision, payload, now),
    )
    connection.execute(
        """
        INSERT INTO project_record_revisions (
            id, project_id, user_id, revision, document_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (new_token(), project_id, user_id, revision, payload, now),
    )


def _refresh_stale(connection, user_id: str, project_id: str, document: dict[str, Any]) -> int:
    rows = connection.execute(
        """
        SELECT id, basis_json, stale FROM analyses
        WHERE user_id = ? AND project_id = ?
        """,
        (user_id, project_id),
    ).fetchall()
    states, dependencies = {}, {}
    for row in rows:
        try:
            basis = json.loads(row["basis_json"] or "[]")
        except json.JSONDecodeError:
            basis = []
        if not isinstance(basis, list) or not basis:
            states[row["id"]] = bool(row["stale"])
            continue
        from .load_profile import digest
        has_profile_basis = any(isinstance(item,dict) and item.get('key')=='loads.profile_digest' for item in basis)
        stale = int(bool(document.get('load_profile')) and not has_profile_basis)
        dependencies[row["id"]] = []
        for item in basis:
            if not isinstance(item, dict):
                continue
            if isinstance(item.get("analysis_id"), str):
                dependencies[row["id"]].append(item["analysis_id"])
            key = str(item.get("key") or "")
            if "." not in key:
                continue
            if key == 'loads.profile_digest':
                if item.get('value') != digest(document):
                    stale = 1
                continue
            section, name = key.split(".", 1)
            fact = _find(document, section, name)
            if fact is None or not _same(fact.get("value"), item.get("value")):
                stale = 1
                break
        states[row["id"]] = bool(stale)
    def is_stale(analysis_id, visiting, depth=0):
        if analysis_id not in states or analysis_id in visiting or depth >= 64:
            return True
        if states[analysis_id]:
            return True
        visiting = visiting | {analysis_id}
        if any(is_stale(parent, visiting, depth+1) for parent in dependencies.get(analysis_id, [])):
            states[analysis_id] = True
        return states[analysis_id]
    for analysis_id in states:
        is_stale(analysis_id, set())
    for analysis_id, stale in states.items():
        connection.execute(
            "UPDATE analyses SET stale = ? WHERE id = ? AND user_id = ?",
            (int(stale), analysis_id, user_id),
        )
    return sum(states.values())


def _apply(document: dict[str, Any], incoming: list[dict[str, Any]], *, source: str, source_ref: str, replace_solarsanj: bool) -> dict[str, Any]:
    facts = [dict(item) for item in _facts(document)]
    for item in incoming:
        section = str(item.get("section") or "")
        key = str(item.get("key") or "")
        value, unit = _normalize(section, key, item.get("value"))
        current = next((fact for fact in facts if fact.get("section") == section and fact.get("key") == key), None)
        if current and current.get("source") == "solarsanj" and not replace_solarsanj and source != "solarsanj":
            raise PanelError(
                409,
                "RECORD_SOLARSANJ_LOCKED",
                "دادهٔ سولارسنج بدون اقدام صریح عوض نمی‌شود.",
            )
        stored = {
            "section": section,
            "key": key,
            "value": value,
            "unit": unit,
            "source": source,
            "source_ref": source_ref,
        }
        if current and current.get("source") == "solarsanj" and replace_solarsanj and source == "user":
            stored["source_ref"] = "replaces:solarsanj"
        if current:
            current.update(stored)
        else:
            facts.append(stored)
    updated = dict(document)
    updated["schema"] = SCHEMA
    updated["facts"] = facts
    updated["references"] = document.get("references") if isinstance(document.get("references"), list) else []
    return updated


def put_facts(user_id: str, project_id: str, facts: list[dict[str, Any]], *, replace_solarsanj: bool = False) -> dict[str, Any]:
    if not facts:
        raise PanelError(422, "RECORD_VALUE_INVALID", "هیچ فیلدی برای ثبت نیامده است.")
    with transaction() as connection:
        document, revision = _load(connection, user_id, project_id)
        updated = _apply(
            document,
            facts,
            source="user",
            source_ref="user",
            replace_solarsanj=replace_solarsanj,
        )
        next_revision = revision + 1
        _write(connection, user_id, project_id, updated, next_revision)
        _refresh_stale(connection, user_id, project_id, updated)
    return _public(project_id, next_revision, updated)


def sync_solarsanj(user_id: str, project_id: str, mapped: dict[str, Any], content_hash: str) -> dict[str, Any]:
    """Mirror a stage-3 import. A fact the user already replaced is left alone."""
    incoming: list[dict[str, Any]] = []
    system = mapped.get("system_sizing") if isinstance(mapped.get("system_sizing"), dict) else {}
    if "required_daily_energy_kwh" in system:
        incoming.append({
            "section": "loads",
            "key": "required_daily_energy_kwh",
            "value": system["required_daily_energy_kwh"],
        })
    if "peak_load_kw" in system:
        incoming.append({"section": "loads", "key": "peak_load_kw", "value": system["peak_load_kw"]})
    if not incoming:
        return get_record(user_id, project_id)
    with transaction() as connection:
        document, revision = _load(connection, user_id, project_id)
        editable = []
        for item in incoming:
            current = _find(document, item["section"], item["key"])
            if current and current.get("source") not in (None, "", "solarsanj"):
                continue
            if current and current.get("source") == "solarsanj" and _same(current.get("value"), item["value"]):
                continue
            editable.append(item)
        if not editable:
            return _public(project_id, revision, document)
        updated = _apply(document, editable, source="solarsanj", source_ref=content_hash, replace_solarsanj=True)
        next_revision = revision + 1
        _write(connection, user_id, project_id, updated, next_revision)
        _refresh_stale(connection, user_id, project_id, updated)
    return _public(project_id, next_revision, updated)


def restore(user_id: str, project_id: str, revision: int) -> dict[str, Any]:
    with transaction() as connection:
        current, current_revision = _load(connection, user_id, project_id)
        row = connection.execute(
            """
            SELECT document_json FROM project_record_revisions
            WHERE project_id = ? AND user_id = ? AND revision = ?
            """,
            (project_id, user_id, revision),
        ).fetchone()
        if row is None:
            raise PanelError(404, "RECORD_REVISION_NOT_FOUND", "این نسخهٔ رکورد پیدا نشد.")
        try:
            document = json.loads(row["document_json"])
        except json.JSONDecodeError:
            raise PanelError(422, "RECORD_VALUE_INVALID", "نسخهٔ ذخیره‌شده قابل خواندن نیست.") from None
        if not isinstance(document, dict):
            raise PanelError(422, "RECORD_VALUE_INVALID", "نسخهٔ ذخیره‌شده قابل خواندن نیست.")
        next_revision = current_revision + 1
        _write(connection, user_id, project_id, document, next_revision)
        _refresh_stale(connection, user_id, project_id, document)
        kept = connection.execute(
            "SELECT COUNT(*) FROM project_record_revisions WHERE project_id = ? AND user_id = ?",
            (project_id, user_id),
        ).fetchone()[0]
    public = _public(project_id, next_revision, document)
    public["history_count"] = kept
    public["restored_from"] = revision
    del current
    return public


def tool_inputs(user_id: str, project_id: str) -> dict[str, dict[str, Any]]:
    with read() as connection:
        try:
            document, _revision = _load(connection, user_id, project_id)
        except PanelError:
            return {}
    grouped: dict[str, dict[str, Any]] = {}
    for (tool_id, section, key), field in _TOOL_FIELDS.items():
        fact = _find(document, section, key)
        if fact is None:
            continue
        grouped.setdefault(tool_id, {})[field] = fact["value"]
    return grouped


def note_basis(connection, user_id: str, project_id: str | None, analysis_id: str, tool_key: str, inputs: dict[str, Any]) -> None:
    if not project_id or not isinstance(inputs, dict):
        return
    try:
        document, _revision = _load(connection, user_id, project_id)
    except PanelError:
        return
    from .load_profile import digest
    basis = [{'key':'loads.profile_digest','value':digest(document)}]
    for (tool_id, section, key), field in _TOOL_FIELDS.items():
        if tool_id != tool_key or field not in inputs:
            continue
        fact = _find(document, section, key)
        if fact is None or not _same(fact.get("value"), inputs.get(field)):
            continue
        basis.append({"key": f"{section}.{key}", "field": field, "value": fact.get("value")})
    connection.execute(
        "UPDATE analyses SET basis_json = ?, stale = 0 WHERE id = ? AND user_id = ?",
        (json.dumps(basis, ensure_ascii=False), analysis_id, user_id),
    )
