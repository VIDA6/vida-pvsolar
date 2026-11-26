"""Explicit, versioned load-duration corrections; never invent a time interval."""

from __future__ import annotations
import hashlib
import json
import math
import re
from .errors import PanelError
from . import project_record, records


def fingerprint(snapshot):
    return hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def digest(document):
    return hashlib.sha256(
        json.dumps(document.get("load_profile") or {}, sort_keys=True).encode()
    ).hexdigest()


def apply(rows, snapshot, document):
    profile = document.get("load_profile") or {}
    if profile.get("source_hash") != fingerprint(snapshot):
        return False
    changed = False
    for row in rows:
        override = profile.get("rows", {}).get(str(row["row"]))
        if not override:
            continue
        day, night = override["day_hours"], override["night_hours"]
        power = row["watts"] * row["count"] / 1000
        row.update(
            day_hours=day,
            night_hours=night,
            hours=day + night,
            day_energy_kwh=power * day,
            night_energy_kwh=power * night,
            daily_energy_kwh=power * (day + night),
            start=None,
            end=None,
            source="user-duration-correction",
            schedule_status="CLOCK_TIMES_UNKNOWN",
        )
        changed = True
    return changed


def request(text, loads):
    """Only explicit short edit commands; quotations/questions do not mutate data."""
    if not loads or len(text) > 350:
        return None
    text = text.translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789.")
    )
    if not re.search(r"اصلاح کن|تغییر بده|ثبت کن|در نظر بگیر", text) or re.search(
        r'اگر|آیا|چقدر|فرض|سناریو|مقایسه|مثال|[؟?]|[«»"]', text
    ):
        return None
    matches = re.findall(r"(\d+(?:\.\d+)?)\s*ساعت\s*(روز|شب)", text)
    if len(matches) != 2 or {x[1] for x in matches} != {"روز", "شب"}:
        return None
    hours = {part: float(value) for value, part in matches}
    row = re.search(r"ردیف\s*(\d+)", text)
    if row:
        selected = [{"row": int(row[1])}] if 1 <= int(row[1]) <= loads["total"] else []
    elif loads["total"] > len(loads["rows"]):
        return {
            "clarify": "شمارهٔ ردیف بار را مشخص کنید تا اصلاح روی وسیلهٔ درست ثبت شود."
        }
    else:
        # Resolve a named device only when it identifies one saved row.
        selected = [
            r
            for r in loads["rows"]
            if r.get("device")
            and any(
                len(word) >= 3 and word in text
                for word in str(r["device"]).split(" / ")[0].split()
            )
        ]
    if len(selected) != 1:
        return {
            "clarify": "شمارهٔ ردیف بار را مشخص کنید تا اصلاح روی وسیلهٔ درست ثبت شود."
        }
    return {
        "row": selected[0]["row"],
        "day_hours": hours["روز"],
        "night_hours": hours["شب"],
        "revision": loads["revision"],
        "source_hash": loads["source_hash"],
    }


def save(connection, user_id, project_id, change):
    from .project_loads import page

    project = records.get_project(user_id, project_id)
    snapshot = project.get("external_snapshot") or {}
    document, revision = project_record._load(connection, user_id, project_id)
    if revision != change["revision"] or fingerprint(snapshot) != change["source_hash"]:
        raise PanelError(
            409,
            "LOAD_PROFILE_CHANGED",
            "دادهٔ پروژه تغییر کرده است؛ فهرست بار را دوباره بخوانید.",
        )
    row_number = change["row"]
    if (
        isinstance(row_number, bool)
        or not isinstance(row_number, int)
        or row_number < 1
    ):
        raise PanelError(422, "LOAD_ROW_INVALID", "شمارهٔ ردیف بار معتبر نیست.")
    rows = page(user_id, project_id, offset=row_number - 1, limit=1)["rows"]
    if not rows:
        raise PanelError(422, "LOAD_ROW_INVALID", "این ردیف بار موجود نیست.")
    row = rows[0]
    for key in ["day_hours", "night_hours"]:
        value = change[key]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not 0 <= value <= 24
        ):
            raise PanelError(
                422, "LOAD_HOURS_INVALID", "ساعات کار باید عددی بین صفر و ۲۴ باشد."
            )
    day, night = change["day_hours"], change["night_hours"]
    if day + night > 24:
        raise PanelError(
            422, "LOAD_HOURS_INVALID", "جمع ساعات روز و شب نباید از ۲۴ بیشتر باشد."
        )
    if any(
        isinstance(row.get(k), bool)
        or not isinstance(row.get(k), (int, float))
        or not math.isfinite(row[k])
        or row[k] <= 0
        for k in ["watts", "count"]
    ):
        raise PanelError(
            422,
            "LOAD_POWER_REQUIRED",
            "توان و تعداد معتبر برای محاسبهٔ انرژی این بار لازم است.",
        )
    profile = document.get("load_profile") or {}
    if profile.get("source_hash") != fingerprint(snapshot):
        profile = {"source_hash": fingerprint(snapshot), "rows": {}}
    profile["rows"][str(row_number)] = {"day_hours": day, "night_hours": night}
    document["load_profile"] = profile
    project_record._write(connection, user_id, project_id, document, revision + 1)
    connection.execute(
        "UPDATE analyses SET stale=1 WHERE user_id=? AND project_id=?",
        (user_id, project_id),
    )
    power = row["watts"] * row["count"] / 1000
    return (
        f"اصلاح ردیف {row_number} ثبت شد: {day:g} ساعت روز و {night:g} ساعت شب. "
        f"با توان ثبت‌شده و تعداد فعلی، انرژی روز {power*day:g}، شب {power*night:g} و مجموع {power*(day+night):g} کیلووات‌ساعت در روز است.\n"
        "این اعداد محاسبهٔ انرژی بر اساس ورودی شما هستند. زمان دقیق روشن‌شدن مشخص نشده؛ پیک هم‌زمانی و تحلیل‌های قبلی نیازمند محاسبهٔ مجددند. زمان کار یک وسیله، مدت پشتیبانی کل خانه نیست."
    )
