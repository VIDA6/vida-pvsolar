"""Read all saved SolarSanj loads for one owned project; no inferred energy."""

from __future__ import annotations
from . import records
from .errors import PanelError


def page(user_id: str, project_id: str, *, offset=0, limit=50) -> dict:
    if isinstance(offset, float) and offset.is_integer():
        offset = int(offset)
    if isinstance(limit, float) and limit.is_integer():
        limit = int(limit)
    if (
        isinstance(offset, bool)
        or not isinstance(offset, int)
        or offset < 0
        or isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= 100
    ):
        raise PanelError(
            422, "LOAD_PAGE_INVALID", "شمارهٔ صفحه یا تعداد ردیف‌ها معتبر نیست."
        )
    project = records.get_project(user_id, project_id)
    snapshot = project.get("external_snapshot") or {}
    if snapshot.get("source") not in {
        "solarsanj.calculator1-3.browser",
        "solarsanj.calculator3.sessionStorage",
    }:
        snapshot = {}
    stage = (snapshot.get("stages") or {}).get("step3") or snapshot
    items = stage.get("items") or []
    summary = stage.get("summary") or {}
    devices = {}
    ambiguous = set()
    for d in summary.get("devices", []):
        idx = d.get("index") if isinstance(d, dict) else None
        if (
            isinstance(idx, bool)
            or not isinstance(idx, (int, float))
            or (isinstance(idx, float) and not idx.is_integer())
        ):
            continue
        if not isinstance(idx, (int, float)) or not 0 <= idx < len(items):
            continue
        idx = int(idx)
        if idx in devices:
            ambiguous.add(idx)
        devices[idx] = d
    for idx in ambiguous:
        devices.pop(idx, None)
    rows = []
    for index, item in enumerate(items[offset : offset + limit], offset):
        row = {
            key: item.get(key)
            for key in (
                "category",
                "profile",
                "group",
                "device",
                "phase",
                "watts",
                "peak",
                "startPower",
                "count",
                "start",
                "end",
                "season",
                "period",
            )
        }
        row["row"] = index + 1
        device = devices.get(index, {})
        for source, target, scale in [
            ("totalWh", "daily_energy_kwh", 1000),
            ("dayWh", "day_energy_kwh", 1000),
            ("nightWh", "night_energy_kwh", 1000),
            ("totalHours", "hours", 1),
            ("dayHours", "day_hours", 1),
            ("nightHours", "night_hours", 1),
        ]:
            row[target] = (
                device[source] / scale
                if isinstance(device.get(source), (int, float))
                else None
            )
        row["source"] = "solarsanj-browser-input"
        rows.append(row)
    return {
        "status": "FOUND" if items else "EMPTY",
        "rows": rows,
        "total": len(items),
        "offset": offset,
        "limit": limit,
        "next_offset": offset + len(rows) if offset + len(rows) < len(items) else None,
        "units": {
            "watts": "W",
            "peak": "W",
            "startPower": "W",
            "count": "1",
            "hours": "h/day",
            "daily_energy_kwh": "kWh/day",
            "day_energy_kwh": "kWh/day",
            "night_energy_kwh": "kWh/day",
        },
        "source_hash": snapshot.get("content_hash"),
        "verification_status": "USER_INPUT_UNVERIFIED",
        "note": "مصرف هر دستگاه از خلاصهٔ خود سولارسنج خوانده شده است؛ مقدار ناموجود حدس زده نشده است.",
    }


def message(result: dict, language="fa") -> str:
    def cell(value):
        if value is None:
            return "—"
        return str(value).replace("|", "/").replace("\n", " ")[:180]

    if not result["rows"]:
        return (
            "برای این پروژه فهرست بار ذخیره‌شده‌ای موجود نیست."
            if language == "fa"
            else "No saved load list exists for this project."
        )
    fa = language == "fa"
    lines = [
        (
            f"بارهای ثبت‌شدهٔ پروژه: {result['total']} ردیف؛ ردیف‌های {result['offset']+1} تا {result['offset']+len(result['rows'])}."
            if fa
            else f"Saved project loads: {result['total']} rows."
        ),
        (
            "| ردیف | دستگاه | تعداد | توان هر دستگاه (W) | شروع | پایان | ساعات (h/day) | انرژی (kWh/day) |"
            if fa
            else "| Row | Device | Count | Unit power (W) | Start | End | Hours (h/day) | Energy (kWh/day) |"
        ),
        "|---|---|---|---|---|---|---|---|",
    ]
    for original in result["rows"]:
        r = {
            **original,
            "device": original.get("device")
            or original.get("profile")
            or original.get("group")
            or "—",
        }
        lines.append(
            "| "
            + " | ".join(
                cell(r.get(k))
                for k in [
                    "row",
                    "device",
                    "count",
                    "watts",
                    "start",
                    "end",
                    "hours",
                    "daily_energy_kwh",
                ]
            )
            + " |"
        )
    lines.append(
        "— یعنی این مقدار در خلاصهٔ دریافتی موجود نیست؛ ورودی سولارسنج هنوز تأیید مهندسی نیست."
        if fa
        else "— means unavailable in the imported summary. Source inputs are not engineering approval."
    )
    if result["next_offset"] is not None:
        lines.append(
            f"ادامهٔ فهرست از ردیف {result['next_offset']+1} در دسترس است."
            if fa
            else f"More rows available at offset {result['next_offset']}."
        )
    return "\n".join(lines)
