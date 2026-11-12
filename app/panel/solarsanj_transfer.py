"""Authenticated intake of user-sent SolarSanj stages 1–3, without calculations.

Browser data is unverified project input, never a grant of identity or access.
No customer data is put in a redirect URL, audit log or external request.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

from . import project_record, stage3_import
from .db import iso, transaction
from .errors import PanelError
from .security import new_token

SCHEMA = "solarsanj.project.v1"
SOURCE = "solarsanj.calculator1-3.browser"
MAX_BYTES = 100_000
STEP1_TEXT = ("fullname", "phone", "email", "country", "city", "usage", "install_location",
              "roof_slope", "map_country_text", "map_city_text", "description")
STEP2_TEXT = ("grid_possible", "service_phase", "system_type", "sell_to_grid", "emergency",
              "emergency_text", "bill_name")


def _invalid(field: str):
    return PanelError(422, "SOLARSANJ_TRANSFER_INVALID", f"دادهٔ {field} برای انتقال پروژه معتبر نیست.")


def _number(value: Any, field: str, minimum=0, maximum=1e12):
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise _invalid(field)
    try:
        n = float(str(value).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789.")).replace(",", ""))
    except ValueError:
        raise _invalid(field) from None
    if not math.isfinite(n) or not minimum <= n <= maximum:
        raise _invalid(field)
    return n


def _stage(raw, names, numeric):
    if not isinstance(raw, dict):
        raise _invalid("مرحله")
    result = {}
    for key in names:
        if raw.get(key) in (None, ""):
            continue
        value = raw[key]
        if not isinstance(value, str) or len(value) > 2000 or any(ord(c) < 32 and c not in '\n\t\r' for c in value):
            raise _invalid(key)
        result[key] = value.strip()
    for key, limits in numeric.items():
        n = _number(raw.get(key), key, *limits)
        if n is not None:
            result[key] = n
    return result


def _snapshot_value(value, depth=0):
    """Bounded JSON, retained as unverified source output rather than engine input."""
    if depth > 8:
        raise _invalid("عمق ساختار")
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise _invalid("عدد")
        return value
    if isinstance(value, str):
        if len(value) > 2000:
            raise _invalid("متن")
        return value
    if isinstance(value, list) and len(value) <= 500:
        return [_snapshot_value(v, depth + 1) for v in value]
    if isinstance(value, dict) and len(value) <= 100:
        return {str(k): _snapshot_value(v, depth + 1) for k, v in value.items()}
    raise _invalid("ساختار خروجی")


def validate(payload: dict) -> dict:
    if payload.get("schema") != SCHEMA or not re.fullmatch(r"[a-f0-9]{32}", payload.get("transfer_id", "")):
        raise _invalid("نسخه یا شناسه")
    try:
        size = len(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode())
    except (TypeError, ValueError):
        raise _invalid("ساختار") from None
    if size > MAX_BYTES:
        raise PanelError(413, "SOLARSANJ_TRANSFER_TOO_LARGE", "حجم اطلاعات پروژه برای انتقال بیش از حد مجاز است.")
    step1 = _stage(payload.get("step1"), STEP1_TEXT, {"area": (0, 1e10), "lat": (-90, 90), "lng": (-180, 180)})
    step2 = _stage(payload.get("step2"), STEP2_TEXT, {"demand_watts": (0, 1e12), "total_kwh": (0, 1e12)})
    if not step1 or not step2:
        raise _invalid("مراحل ۱ و ۲")
    step3 = stage3_import.validate_stage3(payload.get("step3"))
    if step3["incomplete"] or not step3["items"] or not step3["summary"].get("totalWh"):
        raise _invalid("خلاصه و تجهیزات مرحلهٔ ۳")
    stages = {"step1": step1, "step2": step2, "step3": {
        "data_version": step3["schema"], "summary": step3["summary"], "items": step3["items"]}}
    for key in ("output", "hourly_production"):
        if key in payload["step3"]:
            stages["step3"][key] = _snapshot_value(payload["step3"][key])
    content_hash = hashlib.sha256(json.dumps(stages, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"stages": stages, "mapped_inputs": step3["mapped_inputs"], "content_hash": content_hash,
            "warnings": step3["warnings"] + ["browser_input_unverified"] + (["bill_file_not_transferred"] if step2.get("bill_name") else [])}


def _facts(data):
    stages = data["stages"]
    one, two = stages["step1"], stages["step2"]
    facts = []
    site = "، ".join(str(one[k]) for k in ("country", "city", "lat", "lng") if k in one)
    if site:
        facts.append({"section": "site", "key": "note", "value": site[:500]})
    if one.get("usage"):
        facts.append({"section": "client", "key": "need", "value": one["usage"][:500]})
    if one.get("install_location"):
        facts.append({"section": "system", "key": "installation", "value": one["install_location"][:500]})
    details = []
    for source, labels in [(one, {"area": "مساحت (مترمربع)", "roof_slope": "شیب بام", "description": "توضیحات محل"}),
                           (two, {"grid_possible": "امکان شبکه", "service_phase": "فاز", "system_type": "نوع سیستم",
                                  "demand_watts": "دیماند (وات)", "sell_to_grid": "فروش به شبکه", "emergency": "برق اضطراری",
                                  "emergency_text": "بار ضروری", "total_kwh": "مصرف قبض (کیلووات‌ساعت؛ دوره نامشخص)"})]:
        details += [f"{label}: {source[key]}" for key, label in labels.items() if key in source]
    if details:
        facts.append({"section": "constraints", "key": "note", "value": "؛ ".join(details)[:500]})
    for key, value in data["mapped_inputs"].get("system_sizing", {}).items():
        facts.append({"section": "loads", "key": key, "value": value})
    return facts


def receive(user, payload: dict) -> dict:
    if payload.get("account_id") != user["id"]:
        raise PanelError(409, "SOLARSANJ_ACCOUNT_CHANGED", "حساب دریافت‌کننده تغییر کرده است؛ انتقال را دوباره شروع کنید.")
    data = validate(payload)
    uid, tid, now = user["id"], payload["transfer_id"], iso()
    with transaction() as c:
        existing = c.execute("SELECT * FROM solarsanj_project_transfers WHERE user_id=? AND transfer_id=?", (uid, tid)).fetchone()
        if existing and existing["content_hash"] != data["content_hash"]:
            raise PanelError(409, "SOLARSANJ_TRANSFER_CONFLICT", "اطلاعات این شناسهٔ انتقال تغییر کرده است. از سولارسنج انتقال تازه‌ای شروع کنید.")
        if not existing:
            existing = c.execute("SELECT * FROM solarsanj_project_transfers WHERE user_id=? AND content_hash=?", (uid, data["content_hash"])).fetchone()
        if existing:
            # Never resurrect a deleted conversation or overwrite an archived project.
            row = c.execute("SELECT p.id FROM projects p JOIN conversations v ON v.project_id=p.id WHERE p.id=? AND p.user_id=? AND p.archived=0 AND v.id=? AND v.user_id=?", (existing["project_id"], uid, existing["conversation_id"], uid)).fetchone()
            if not row:
                raise PanelError(409, "SOLARSANJ_TRANSFER_ARCHIVED", "پروژهٔ این انتقال حذف یا بایگانی شده است؛ از فهرست پروژه‌ها بررسی کنید.")
            return {"project_id": existing["project_id"], "conversation_id": existing["conversation_id"], "duplicate": True,
                    "source": SOURCE, "quota_charged": False, "tool_executed": False}
        pid, cid = new_token(), new_token()
        one = data["stages"]["step1"]
        location = "، ".join(one[k] for k in ("country", "city") if one.get(k))[:500]
        title = ("پروژه سولارسنج" + (" — " + location if location else ""))[:160]
        snapshot = {"source": SOURCE, "schema": SCHEMA, "received_at": now, **data}
        c.execute("INSERT INTO projects (id,user_id,name,description,location_note,external_source,external_project_id,external_snapshot_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (pid, uid, title, "اطلاعات ارسالی کاربر از مراحل ۱ تا ۳ سولارسنج", location, "solarsanj-transfer", tid, json.dumps(snapshot, ensure_ascii=False), now, now))
        c.execute("INSERT INTO conversations (id,user_id,project_id,title,created_at,updated_at) VALUES (?,?,?,?,?,?)", (cid, uid, pid, title, now, now))
        document = project_record._apply(project_record._blank(), _facts(data), source="solarsanj", source_ref=data["content_hash"], replace_solarsanj=True)
        project_record._write(c, uid, pid, document, 1)
        text = "پروژهٔ شما از مراحل ۱ تا ۳ سولارسنج بارگذاری شد. اطلاعات محل، نوع سیستم و فهرست بارها در همین پروژه ثبت شده‌اند. این اطلاعات ورودی کاربر هستند و هنوز بررسی مهندسی نشده‌اند؛ محاسبهٔ تازه‌ای اجرا نشده است."
        if "bill_file_not_transferred" in data["warnings"]:
            text += " نام قبض ثبت شد، اما خود فایل قبض منتقل نشده است؛ برای خواندن آن فایل را در ویدا پیوست کنید."
        c.execute("INSERT INTO messages (id,conversation_id,user_id,role,content,meta_json,created_at) VALUES (?,?,?,'assistant',?,?,?)", (new_token(), cid, uid, text, json.dumps({"mode": "solarsanj_transfer", "source": SOURCE, "quota_charged": False}), now))
        c.execute("INSERT INTO solarsanj_project_transfers (user_id,transfer_id,content_hash,project_id,conversation_id,created_at) VALUES (?,?,?,?,?,?)", (uid, tid, data["content_hash"], pid, cid, now))
    return {"project_id": pid, "conversation_id": cid, "duplicate": False, "source": SOURCE,
            "quota_charged": False, "tool_executed": False, "warnings": data["warnings"]}
