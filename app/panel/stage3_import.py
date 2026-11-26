"""Read-only intake for SolarSanj calculator stage 3.

The live calculator keeps the load profile in the browser
(sessionStorage ``solar_calc_step3_summary`` and ``solar_calc_step3_items``).
VIDA cannot read that storage. The signed-in user sends the structured
object to this server. Nothing here calls a SolarSanj API, rewrites the
calculator, runs an engineering tool, or charges tool quota.

Field units are the ones used by calculator3 (DATA_VERSION ``2025-STEP3-V2``):

- ``summary.totalWh``, ``totalDayWh``, ``totalNightWh`` and device ``*Wh`` are watt-hours.
  ``required_daily_energy_kwh = totalWh / 1000``.
- ``summary.peakW``, ``avgW``, ``dayPeakW``, ``nightPeakW``, ``dayWatts``,
  ``nightWatts``, item ``watts`` / ``peak`` / ``startPower`` and ``hourlyProfile``
  slots are watts. ``peak_load_kw`` and ``bess_sizing.peak_power_kw`` are
  ``peakW / 1000``. That battery field is the same measured load peak.
- Daily energy is not copied into battery energy. Doing so would assume
  one day of autonomy.
- ``count`` / ``qty`` is dimensionless. ``start`` and ``end`` are ``HH:MM``.
- Hour and factor fields stay in the snapshot. None of the six VIDA tools
  takes a load schedule, so they are not turned into a tool argument.
- An empty value stays missing. It is not replaced with zero.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

from . import records
from .db import iso, transaction
from .errors import PanelError
from .security import new_token

SOURCE = "solarsanj.calculator3.sessionStorage"
SCHEMA = "2025-STEP3-V2"
_MAX_BYTES = 100_000
_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})$")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789.")

_SUMMARY_NUMBERS = {
    "totalWh": "Wh",
    "avgW": "W",
    "peakW": "W",
    "dayPeakW": "W",
    "nightPeakW": "W",
    "totalDayWh": "Wh",
    "totalNightWh": "Wh",
    "productionHours": "h",
    "productionDayHours": "h",
    "productionNightHours": "h",
    "dayWatts": "W",
    "nightWatts": "W",
    "diversityFactor": "1",
    "loadFactor": "1",
    "utilizationFactor": "1",
}
_CLOCK_FIELDS = ("peakHour", "dayPeakHour", "nightPeakHour")
_DEVICE_NUMBERS = {
    "power": "W",
    "totalWh": "Wh",
    "totalHours": "h",
    "dayHours": "h",
    "nightHours": "h",
    "dayWh": "Wh",
    "nightWh": "Wh",
}
_ITEM_NUMBERS = {"watts": "W", "peak": "W", "startPower": "W", "count": "1"}


def _invalid(name: str) -> PanelError:
    return PanelError(422, "STAGE3_VALUE_INVALID", f"مقدار {name} برای داده مرحله ۳ قابل استفاده نیست.")


def _number(value: Any, name: str) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise _invalid(name)
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        token = value.translate(_DIGITS).strip().replace(",", "")
        if not token:
            return None
        try:
            number = float(token)
        except ValueError:
            raise _invalid(name) from None
    else:
        raise _invalid(name)
    if not math.isfinite(number) or number < 0:
        raise _invalid(name)
    return number


def _clock(value: Any, name: str, *, allow_day_boundary: bool = False) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise _invalid(name)
    match = _CLOCK.fullmatch(value.strip())
    if match is None:
        raise _invalid(name)
    hour, minute = int(match.group(1)), int(match.group(2))
    # SolarSanj offers 24:00 in both load-schedule selectors. Keep it as
    # end-of-day, rather than collapsing a 00:00–24:00 schedule to zero hours.
    if allow_day_boundary and hour == 24 and minute == 0:
        return "24:00"
    if hour > 23 or minute > 59:
        raise _invalid(name)
    return f"{hour:02d}:{minute:02d}"


def _text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise PanelError(422, "STAGE3_VALUE_INVALID", "نام تجهیز مرحله ۳ متن نیست.")
    text = " ".join(value.split())
    if len(text) > limit:
        raise PanelError(422, "STAGE3_VALUE_INVALID", "نام تجهیز مرحله ۳ طولانی است.")
    return text


def _summary(raw: Any) -> tuple[dict[str, Any], list[str], list[str]]:
    if not isinstance(raw, dict):
        raise PanelError(422, "STAGE3_PAYLOAD_INVALID", "خلاصه مرحله ۳ سولارسنج دریافت نشد.")
    cleaned: dict[str, Any] = {}
    incomplete: list[str] = []
    warnings: list[str] = []
    for key in _SUMMARY_NUMBERS:
        if key not in raw or raw.get(key) in (None, ""):
            if key in {"totalWh", "peakW"}:
                incomplete.append(f"summary.{key}")
            continue
        cleaned[key] = _number(raw.get(key), f"summary.{key}")
    for key in _CLOCK_FIELDS:
        if key in raw and raw.get(key) not in (None, ""):
            cleaned[key] = _clock(raw.get(key), f"summary.{key}")
    if "hourlyProfile" in raw and raw.get("hourlyProfile") not in (None, ""):
        profile = raw.get("hourlyProfile")
        if not isinstance(profile, list) or len(profile) > 96 * 4:
            raise _invalid("summary.hourlyProfile")
        cleaned["hourlyProfile"] = [
            _number(item, "summary.hourlyProfile") for item in profile
        ]
        if any(item is None for item in cleaned["hourlyProfile"]):
            raise _invalid("summary.hourlyProfile")
        if len(cleaned["hourlyProfile"]) != 96:
            warnings.append("hourly_profile_length")
    if "devices" in raw and raw.get("devices") not in (None, ""):
        devices = raw.get("devices")
        if not isinstance(devices, list) or len(devices) > 500:
            raise _invalid("summary.devices")
        cleaned_devices = []
        for index, device in enumerate(devices):
            if not isinstance(device, dict):
                raise _invalid("summary.devices")
            row: dict[str, Any] = {}
            if "index" in device and device.get("index") not in (None, ""):
                row["index"] = _number(device.get("index"), "summary.devices.index")
            for key in _DEVICE_NUMBERS:
                if key in device and device.get(key) not in (None, ""):
                    row[key] = _number(device.get(key), f"summary.devices.{key}")
            cleaned_devices.append(row)
        cleaned["devices"] = cleaned_devices
    return cleaned, incomplete, warnings


def _items(raw: Any) -> tuple[list[dict[str, Any]], list[str]]:
    if raw is None:
        return [], []
    if not isinstance(raw, list) or len(raw) > 500:
        raise PanelError(422, "STAGE3_PAYLOAD_INVALID", "فهرست تجهیزات مرحله ۳ قابل استفاده نیست.")
    cleaned: list[dict[str, Any]] = []
    incomplete: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise _invalid(f"items[{index}]")
        row: dict[str, Any] = {}
        for key in ("category", "profile", "group", "device", "phase", "season", "period"):
            if key in item and item.get(key) not in (None, ""):
                row[key] = _text(item.get(key), 160)
        for key in _ITEM_NUMBERS:
            source = item.get(key)
            if key == "count" and source in (None, "") and item.get("qty") not in (None, ""):
                source = item.get("qty")
            if source in (None, ""):
                if key in {"watts", "count"}:
                    incomplete.append(f"items[{index}].{key}")
                continue
            row[key] = _number(source, f"items[{index}].{key}")
        for key in ("start", "end"):
            if key in item and item.get(key) not in (None, ""):
                row[key] = _clock(item.get(key), f"items[{index}].{key}", allow_day_boundary=True)
        cleaned.append(row)
    return cleaned, incomplete


def _mapped(summary: dict[str, Any]) -> dict[str, dict[str, float]]:
    mapped: dict[str, dict[str, float]] = {}
    system: dict[str, float] = {}
    if "totalWh" in summary:
        system["required_daily_energy_kwh"] = summary["totalWh"] / 1000
    if "peakW" in summary:
        system["peak_load_kw"] = summary["peakW"] / 1000
    if system:
        mapped["system_sizing"] = system
    if "peakW" in summary:
        mapped["bess_sizing"] = {"peak_power_kw": summary["peakW"] / 1000}
    return mapped


def _hash(summary: dict[str, Any], items: list[dict[str, Any]]) -> str:
    blob = json.dumps(
        {"schema": SCHEMA, "summary": summary, "items": items},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _changes(previous: dict[str, Any], mapped: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    old = previous.get("mapped_inputs") if isinstance(previous.get("mapped_inputs"), dict) else {}
    changes: list[dict[str, Any]] = []
    keys = set(old) | set(mapped)
    for tool_id in sorted(keys):
        before = old.get(tool_id) if isinstance(old.get(tool_id), dict) else {}
        after = mapped.get(tool_id) or {}
        for field in sorted(set(before) | set(after)):
            if before.get(field) != after.get(field):
                changes.append({
                    "tool_id": tool_id,
                    "field": field,
                    "previous": before.get(field),
                    "current": after.get(field),
                })
    return changes


def _summary_text(
    *,
    received_at: str,
    mapped: dict[str, dict[str, float]],
    incomplete: list[str],
    duplicate: bool,
    changed: bool,
    changes: list[dict[str, Any]],
) -> str:
    if duplicate:
        return (
            "همین داده مرحله ۳ سولارسنج قبلاً برای این گفتگو ثبت شده است. "
            "محاسبه‌ای اجرا نشد و سهمیه ابزار کم نشد."
        )
    system = mapped.get("system_sizing") or {}
    lines = [
        "خلاصه داده مرحله ۳ سولارسنج برای همین پروژه و گفتگو ثبت شد.",
        "```",
        f"source: {SOURCE}",
        f"schema: {SCHEMA}",
        f"received_at: {received_at}",
    ]
    if "required_daily_energy_kwh" in system:
        lines.append(f"required_daily_energy_kwh: {system['required_daily_energy_kwh']}  # totalWh / 1000")
    if "peak_load_kw" in system:
        lines.append(f"peak_load_kw: {system['peak_load_kw']}  # peakW / 1000")
    lines.append("```")
    if incomplete:
        lines.append("موارد خالی که حدس زده نشد: " + ", ".join(incomplete[:8]))
    lines.append("این دریافت ابزار محاسباتی اجرا نکرده و از سهمیه کم نکرده است.")
    if changed:
        lines.append("داده مرحله ۳ نسبت به دریافت قبلی تغییر کرده است. نتیجه تحلیل‌های قبلی به داده جدید نسبت داده نمی‌شود.")
        for item in changes[:8]:
            lines.append(f"{item['field']}: {item['previous']} → {item['current']}")
    return "\n".join(lines)


def validate_stage3(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate one calculator3 object. This does not store or execute anything."""
    if not isinstance(payload, dict):
        raise PanelError(422, "STAGE3_PAYLOAD_INVALID", "داده مرحله ۳ سولارسنج دریافت نشد.")
    version = payload.get("data_version")
    if version not in (None, "", SCHEMA):
        raise PanelError(422, "STAGE3_SCHEMA_UNSUPPORTED", "نسخه ساختار مرحله ۳ با قرارداد خوانده‌شده هم‌خوان نیست.")
    summary, incomplete, warnings = _summary(payload.get("summary"))
    items, item_gaps = _items(payload.get("items"))
    incomplete.extend(item_gaps)
    mapped = _mapped(summary)
    encoded = json.dumps({"summary": summary, "items": items}, ensure_ascii=False)
    if len(encoded.encode("utf-8")) > _MAX_BYTES:
        raise PanelError(413, "STAGE3_PAYLOAD_TOO_LARGE", "حجم داده مرحله ۳ بیش از حد مجاز است.")
    return {
        "source": SOURCE,
        "schema": SCHEMA,
        "summary": summary,
        "items": items,
        "mapped_inputs": mapped,
        "incomplete": incomplete,
        "warnings": warnings,
        "content_hash": _hash(summary, items),
    }


def project_inputs_for(user_id: str, conversation: dict[str, Any] | None) -> dict[str, Any] | None:
    """Mapped inputs for this conversation's own project. Another project is ignored."""
    project_id = conversation.get("project_id") if isinstance(conversation, dict) else None
    if not isinstance(project_id, str) or not project_id:
        return None
    try:
        project = records.get_project(user_id, project_id)
    except PanelError:
        return None
    snapshot = project.get("external_snapshot")
    mapped: dict[str, Any] = {}
    if isinstance(snapshot, dict) and snapshot.get("source") in {SOURCE, "solarsanj.calculator1-3.browser"}:
        raw = snapshot.get("mapped_inputs")
        if isinstance(raw, dict):
            mapped = raw
    from . import project_record

    recorded = project_record.tool_inputs(user_id, project_id)
    merged: dict[str, Any] = {}
    for tool_id in set(mapped) | set(recorded):
        base = dict(mapped.get(tool_id) or {}) if isinstance(mapped.get(tool_id), dict) else {}
        for key, value in (recorded.get(tool_id) or {}).items():
            if key not in base:
                base[key] = value
        if base:
            merged[tool_id] = base
    from .project_loads import page
    loads = page(user_id, project_id, limit=1)
    if loads.get('profile_modified'):
        merged.setdefault('system_sizing', {}).pop('peak_load_kw', None)
        merged.setdefault('bess_sizing', {}).pop('peak_power_kw', None)
        energy = loads['totals']['daily_energy_kwh']
        merged['system_sizing'].pop('required_daily_energy_kwh', None)
        if energy is not None:
            merged['system_sizing']['required_daily_energy_kwh'] = energy
        merged['_load_profile_modified'] = True
    if loads.get('energy_needs_review'):
        merged.setdefault('system_sizing', {}).pop('required_daily_energy_kwh', None)
    return merged or None


def _load_snapshot(connection, user_id: str, project_id: str) -> dict[str, Any] | None:
    row = connection.execute(
        """
        SELECT external_source, external_snapshot_json
        FROM projects
        WHERE id = ? AND user_id = ? AND archived = 0
        """,
        (project_id, user_id),
    ).fetchone()
    if row is None or not row["external_snapshot_json"]:
        return None
    if row["external_source"] not in (None, "", "solarsanj-stage3"):
        raise PanelError(409, "STAGE3_PROJECT_MISMATCH", "این پروژه داده اتصال دیگری دارد و با مرحله ۳ مخلوط نمی‌شود.")
    try:
        parsed = json.loads(row["external_snapshot_json"])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def attach_stage3(user: dict[str, Any], *, conversation_id: str, project_id: str | None, payload: dict[str, Any]) -> dict[str, Any]:
    """Store one validated snapshot on the signed-in user's own project."""
    validated = validate_stage3(payload)
    conversation = records.get_conversation(user["id"], conversation_id)
    bound = conversation.get("project_id")
    if project_id and bound and project_id != bound:
        raise PanelError(409, "STAGE3_PROJECT_MISMATCH", "این گفتگو به پروژه دیگری متصل است.")
    target = project_id or bound
    if target:
        records.get_project(user["id"], target)
    now = iso()
    with transaction() as connection:
        if target is None:
            target = new_token()
            connection.execute(
                """
                INSERT INTO projects (
                    id, user_id, name, description, location_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, '', ?, ?)
                """,
                (target, user["id"], "سولارسنج مرحله ۳", SOURCE, now, now),
            )
        previous = _load_snapshot(connection, user["id"], target)
        duplicate = bool(previous and previous.get("content_hash") == validated["content_hash"] and previous.get("source") == SOURCE)
        changes = [] if previous is None or duplicate else _changes(previous, validated["mapped_inputs"])
        changed = bool(previous and previous.get("source") == SOURCE and not duplicate)
        received_at = previous.get("received_at") if duplicate and previous else now
        if not duplicate:
            snapshot = {
                "source": SOURCE,
                "schema": SCHEMA,
                "received_at": now,
                "content_hash": validated["content_hash"],
                "summary": validated["summary"],
                "items": validated["items"],
                "mapped_inputs": validated["mapped_inputs"],
                "incomplete": validated["incomplete"],
                "warnings": validated["warnings"],
            }
            if changed and previous:
                snapshot["previous_received_at"] = previous.get("received_at")
                snapshot["previous_content_hash"] = previous.get("content_hash")
            row = connection.execute(
                "SELECT external_project_id, external_source FROM projects WHERE id = ? AND user_id = ?",
                (target, user["id"]),
            ).fetchone()
            external_id = row["external_project_id"] if row and row["external_source"] == "solarsanj-stage3" else None
            if not external_id:
                external_id = "stage3-" + validated["content_hash"][:16]
            connection.execute(
                """
                UPDATE projects
                SET external_source = 'solarsanj-stage3',
                    external_project_id = ?,
                    external_snapshot_json = ?,
                    updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    external_id,
                    json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")),
                    now,
                    target,
                    user["id"],
                ),
            )
            connection.execute(
                "UPDATE conversations SET project_id = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                (target, now, conversation_id, user["id"]),
            )
            text = _summary_text(
                received_at=now,
                mapped=validated["mapped_inputs"],
                incomplete=validated["incomplete"],
                duplicate=False,
                changed=changed,
                changes=changes,
            )
            connection.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, user_id, role, content, meta_json, created_at
                ) VALUES (?, ?, ?, 'assistant', ?, ?, ?)
                """,
                (
                    new_token(),
                    conversation_id,
                    user["id"],
                    records._clean(text, 4000, keep_lines=True),
                    json.dumps({
                        "mode": "stage3_import",
                        "source": SOURCE,
                        "schema": SCHEMA,
                        "received_at": now,
                        "quota_charged": False,
                    }, ensure_ascii=False),
                    now,
                ),
            )
            received_at = now
        else:
            text = _summary_text(
                received_at=str(received_at or now),
                mapped=validated["mapped_inputs"],
                incomplete=validated["incomplete"],
                duplicate=True,
                changed=False,
                changes=[],
            )
    from . import project_record

    recorded = project_record.sync_solarsanj(
        user["id"],
        target,
        validated["mapped_inputs"],
        validated["content_hash"],
    )
    return {
        "project_id": target,
        "conversation_id": conversation_id,
        "duplicate": duplicate,
        "changed": changed,
        "changes": changes,
        "source": SOURCE,
        "schema": SCHEMA,
        "received_at": received_at,
        "mapped_inputs": validated["mapped_inputs"],
        "incomplete": validated["incomplete"],
        "warnings": validated["warnings"],
        "summary_text": text,
        "quota_charged": False,
        "tool_executed": False,
        "record_revision": recorded["revision"],
    }
