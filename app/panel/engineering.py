"""Panel access to engineering engines that already exist in this repository.

A tool is listed only when it calls one of those functions. Nothing else is
advertised as an active VIDA capability.
"""
from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from ..engineering_models import (
    BessSizingInput,
    FinancialInput,
    StringSizingInput,
    SystemSizingInput,
    YieldInput,
)
from ..platform.models import CableInput
from ..services.bess import size_bess
from ..services.pv_electrical import size_strings
from ..services.pv_finance import financial_model
from ..services.pv_sizing import size_system
from ..services.pv_yield import estimate_yield
from ..platform.bos import cable_calculation
from .errors import PanelError

_NUMBER = "number"
_TEXT = "text"
_SELECT = "select"


def _field(name: str, label: str, kind: str = _NUMBER, *, required: bool = False, group: str | None = None, options: tuple[str, ...] = ()) -> dict:
    item = {
        "name": name,
        "label": label,
        "type": kind,
        "required": required,
        "group": group,
    }
    if options:
        item["options"] = list(options)
    return item


TOOLS: dict[str, dict[str, Any]] = {
    "system_sizing": {
        "title": "اندازه‌گذاری مقدماتی سامانه",
        "summary": "محاسبه توان DC و تعداد ماژول از انرژی، بار پیک یا بازده ویژه که خودتان وارد می‌کنید.",
        "model": SystemSizingInput,
        "run": size_system,
        "fields": [
            _field("required_daily_energy_kwh", "انرژی روزانه موردنیاز (کیلووات‌ساعت)"),
            _field("required_annual_energy_kwh", "انرژی سالانه موردنیاز (کیلووات‌ساعت)"),
            _field("peak_load_kw", "بار پیک (کیلووات)"),
            _field("module_power_w", "توان ماژول (وات)"),
            _field("available_area_m2", "مساحت در دسترس (متر مربع)"),
            _field("module_area_m2", "مساحت ماژول (متر مربع)"),
            _field("target_dc_ac_ratio", "نسبت هدف DC/AC"),
            _field("specific_yield_kwh_per_kwp", "بازده ویژه (کیلووات‌ساعت بر کیلووات‌پیک)"),
            _field("reserve_fraction", "کسری ذخیره"),
        ],
    },
    "string_sizing": {
        "title": "آرایش رشته ماژول و اینورتر",
        "summary": "بررسی محدوده ولتاژ و جریان رشته با داده‌های الکتریکی واردشده.",
        "model": StringSizingInput,
        "run": size_strings,
        "fields": [
            _field("voc_v", "ولتاژ مدار باز ماژول (ولت)", group="module"),
            _field("vmp_v", "ولتاژ نقطه بیشینه توان ماژول (ولت)", group="module"),
            _field("isc_a", "جریان اتصال کوتاه ماژول (آمپر)", group="module"),
            _field("imp_a", "جریان نقطه بیشینه توان ماژول (آمپر)", group="module"),
            _field("power_w", "توان ماژول (وات)", group="module"),
            _field("max_dc_voltage_v", "بیشینه ولتاژ DC اینورتر (ولت)", group="inverter"),
            _field("mppt_min_voltage_v", "کمینه ولتاژ MPPT (ولت)", group="inverter"),
            _field("mppt_max_voltage_v", "بیشینه ولتاژ MPPT (ولت)", group="inverter"),
            _field("max_input_current_a", "بیشینه جریان ورودی (آمپر)", group="inverter"),
            _field("ac_nominal_power_kw", "توان نامی AC اینورتر (کیلووات)", group="inverter"),
            _field("minimum_cell_temperature_c", "کمینه دمای سلول (سلسیوس)"),
            _field("maximum_cell_temperature_c", "بیشینه دمای سلول (سلسیوس)"),
            _field("modules_per_string", "تعداد ماژول در هر رشته"),
            _field("parallel_strings", "تعداد رشته موازی"),
        ],
    },
    "bess_sizing": {
        "title": "اندازه‌گذاری مقدماتی باتری",
        "summary": "برآورد انرژی نامی و تعداد ماژول ذخیره‌ساز از ورودی‌های صریح.",
        "model": BessSizingInput,
        "run": size_bess,
        "fields": [
            _field("required_energy_kwh", "انرژی موردنیاز (کیلووات‌ساعت)"),
            _field("peak_power_kw", "توان پیک (کیلووات)"),
            _field("autonomy_hours", "ساعت خوداتکایی"),
            _field("usable_dod", "عمق تخلیه قابل استفاده"),
            _field("discharge_efficiency", "بازده دشارژ"),
            _field("battery_module_energy_kwh", "انرژی هر ماژول (کیلووات‌ساعت)"),
            _field("battery_module_voltage_v", "ولتاژ هر ماژول (ولت)"),
            _field("nominal_system_voltage_v", "ولتاژ نامی سامانه (ولت)"),
            _field("module_max_continuous_power_kw", "توان پیوسته ماژول (کیلووات)"),
            _field("max_c_rate", "بیشینه نرخ C"),
            _field("reserve_fraction", "کسری ذخیره"),
        ],
    },
    "yield_estimate": {
        "title": "برآورد تولید انرژی",
        "summary": "انرژی سالانه از بازده ویژه، تابش صفحه یا نتیجه PVGIS که خودتان تأمین کرده‌اید.",
        "model": YieldInput,
        "run": estimate_yield,
        "fields": [
            _field("installed_dc_kwp", "توان نصب‌شده DC (کیلووات‌پیک)", required=True),
            _field("annual_specific_yield_kwh_per_kwp", "بازده ویژه سالانه (کیلووات‌ساعت بر کیلووات‌پیک)"),
            _field("degradation_fraction", "کسری افت سالانه"),
            _field("operating_year", "سال بهره‌برداری"),
        ],
    },
    "financial_model": {
        "title": "مدل مالی بدون اهرم",
        "summary": "جریان نقد، NPV، IRR و بازگشت سرمایه با فرض‌های مالی واردشده. نرخ و تعرفه از بیرون خوانده نمی‌شود.",
        "model": FinancialInput,
        "run": financial_model,
        "fields": [
            _field("capex", "سرمایه‌گذاری اولیه", required=True),
            _field("annual_opex", "هزینه بهره‌برداری سال اول", required=True),
            _field("annual_generation_kwh", "تولید سالانه (کیلووات‌ساعت)", required=True),
            _field("electricity_value_per_kwh", "ارزش هر کیلووات‌ساعت", required=True),
            _field("currency", "واحد پول", _TEXT, required=True),
            _field("revenue_escalation_fraction", "رشد ارزش انرژی", required=True),
            _field("opex_escalation_fraction", "رشد هزینه بهره‌برداری", required=True),
            _field("degradation_fraction", "کسری افت تولید", required=True),
            _field("discount_rate", "نرخ تنزیل", required=True),
            _field("project_life_years", "عمر پروژه (سال)", required=True),
            _field("replacement_cost", "هزینه جایگزینی"),
            _field("replacement_year", "سال جایگزینی"),
            _field("tax_fraction", "کسری مالیات"),
            _field("residual_value", "ارزش باقیمانده"),
        ],
    },
    "cable_calculation": {
        "title": "افت ولتاژ مقاومتی کابل",
        "summary": "محاسبه افت ولتاژ و تلفات با مقاومت و جریان واردشده. طراحی حرارتی و حفاظت انجام نمی‌شود.",
        "model": CableInput,
        "run": cable_calculation,
        "fields": [
            _field("cable_id", "شناسه کابل (لاتین)", _TEXT, required=True),
            _field("one_way_length_m", "طول یک‌طرفه (متر)", required=True),
            _field("section_mm2", "سطح مقطع (میلی‌متر مربع)", required=True),
            _field("resistivity_ohm_mm2_per_m", "مقاومت ویژه (اهم میلی‌متر مربع بر متر)", required=True),
            _field("resistance_temperature_coefficient_per_c", "ضریب دمایی مقاومت", required=True),
            _field("conductor_temperature_c", "دمای هادی (سلسیوس)", required=True),
            _field("reference_temperature_c", "دمای مرجع (سلسیوس)", required=True),
            _field("current_a", "جریان (آمپر)", required=True),
            _field("voltage_v", "ولتاژ (ولت)", required=True),
            _field(
                "circuit",
                "نوع مدار",
                _SELECT,
                required=True,
                options=("DC_TWO_WIRE", "AC_SINGLE_PHASE_RESISTIVE", "AC_THREE_PHASE_RESISTIVE"),
            ),
            _field("operating_hours", "ساعت کارکرد"),
            _field("allowable_voltage_drop_fraction", "سقف مجاز افت ولتاژ"),
            _field("source", "منبع داده", _TEXT, required=True),
        ],
    },
}


def tool_catalog() -> list[dict]:
    items = []
    for key, spec in TOOLS.items():
        items.append(
            {
                "key": key,
                "title": spec["title"],
                "summary": spec["summary"],
                "connected": True,
                "paid": True,
                "fields": spec["fields"],
            }
        )
    return items


def normalize_inputs(tool_key: str, raw: dict) -> dict:
    spec = TOOLS.get(tool_key)
    if spec is None:
        raise PanelError(404, "TOOL_NOT_CONNECTED", "این قابلیت به موتور VIDA متصل نیست.")
    nested: dict[str, Any] = {}
    grouped: dict[str, dict] = {}
    for field in spec["fields"]:
        group = field["group"]
        name = field["name"]
        if group:
            value = raw.get(f"{group}.{name}", raw.get(group, {}).get(name) if isinstance(raw.get(group), dict) else None)
            if value not in (None, ""):
                grouped.setdefault(group, {})[name] = value
        elif name in raw and raw[name] not in (None, ""):
            nested[name] = raw[name]
    nested.update(grouped)
    return nested


def run_tool(tool_key: str, raw_inputs: dict) -> dict:
    spec = TOOLS.get(tool_key)
    if spec is None:
        raise PanelError(404, "TOOL_NOT_CONNECTED", "این قابلیت به موتور VIDA متصل نیست.")
    if not isinstance(raw_inputs, dict):
        raise PanelError(422, "INPUT_INVALID", "ورودی تحلیل باید یک شیء باشد.")
    encoded = json.dumps(raw_inputs, ensure_ascii=False)
    if len(encoded) > 100_000:
        raise PanelError(413, "INPUT_TOO_LARGE", "حجم ورودی تحلیل بیش از حد مجاز است.")
    payload = normalize_inputs(tool_key, raw_inputs)
    try:
        model = spec["model"].model_validate(payload)
        result = spec["run"](model)
    except ValidationError as exc:
        raise PanelError(422, "INPUT_INVALID", "ورودی با قرارداد موتور مهندسی سازگار نیست.") from exc
    except (ValueError, TypeError) as exc:
        raise PanelError(422, "ENGINE_REJECTED", "موتور مهندسی ورودی را نپذیرفت.") from exc
    if not isinstance(result, dict):
        raise PanelError(500, "ENGINE_INVALID", "خروجی موتور مهندسی قابل ذخیره نبود.")
    return result


def chart_for(tool_key: str, result: dict) -> dict | None:
    body = result.get("result") if isinstance(result.get("result"), dict) else result
    if tool_key == "financial_model":
        rows = body.get("cash_flows")
        if not isinstance(rows, list) or not rows:
            return None
        points = []
        for row in rows:
            if isinstance(row, dict) and isinstance(row.get("net_cash_flow"), (int, float)):
                points.append({"label": str(row.get("year")), "value": row["net_cash_flow"]})
        if len(points) < 2:
            return None
        return {"title": "جریان نقد خالص", "unit": body.get("currency") or "", "points": points}
    if tool_key == "yield_estimate":
        monthly = body.get("monthly_energy_kwh")
        if not isinstance(monthly, list) or not monthly:
            return None
        points = [
            {"label": str(index + 1), "value": value}
            for index, value in enumerate(monthly)
            if isinstance(value, (int, float))
        ]
        if len(points) < 2:
            return None
        return {"title": "انرژی ماهانه", "unit": "kWh", "points": points}
    return None


def _scalar_lines(body: dict) -> list[str]:
    labels = {
        "required_dc_kwp": "توان DC موردنیاز",
        "module_count": "تعداد ماژول",
        "nominal_dc_kwp": "توان نامی DC",
        "annual_energy_kwh": "انرژی سالانه",
        "npv": "ارزش خالص فعلی",
        "irr": "نرخ بازده داخلی",
        "simple_payback_years": "بازگشت سرمایه ساده (سال)",
        "lcoe_per_kwh": "هزینه همتراز انرژی",
        "voltage_drop_v": "افت ولتاژ (ولت)",
        "voltage_drop_fraction": "کسری افت ولتاژ",
        "power_loss_w": "تلفات توان (وات)",
        "status": "وضعیت",
    }
    lines = []
    for key, label in labels.items():
        value = body.get(key)
        if isinstance(value, (int, float, str)) and value != "":
            lines.append(f"{label}: {value}")
    return lines


def summarize(tool_key: str, result: dict) -> str:
    spec = TOOLS[tool_key]
    status = result.get("status", "NOT_CHECKED")
    body = result.get("result") if isinstance(result.get("result"), dict) else result
    lines = [
        f"موتور «{spec['title']}» روی همین سرور اجرا شد.",
        f"وضعیت جمع‌بندی موتور: {status}.",
    ]
    lines.extend(_scalar_lines(body))
    missing = body.get("missing_inputs")
    if isinstance(missing, list) and missing:
        lines.append("ورودی‌های ناقص: " + "، ".join(str(item) for item in missing))
    limitations = result.get("limitations")
    if isinstance(limitations, list) and limitations:
        lines.append("محدودیت: " + str(limitations[0]))
    lines.append("عددها فقط از خروجی همین موتور آمده‌اند و تأیید اجرایی یا مجوز ساخت نیستند.")
    return "\n".join(lines)


def markdown_report(analysis: dict) -> str:
    result = analysis["result"]
    lines = [
        f"# گزارش VIDA AI — {analysis['tool_title']}",
        "",
        f"- شناسه: `{analysis['id']}`",
        f"- زمان: {analysis['created_at']}",
        f"- وضعیت موتور: {result.get('status', 'NOT_CHECKED')}",
        "",
        "## جمع‌بندی",
        "",
        analysis["summary"],
        "",
        "## نتیجه ساختاریافته",
        "",
        "```json",
        json.dumps(result.get("result", result), ensure_ascii=False, indent=2),
        "```",
        "",
        "## محدودیت",
        "",
        "این گزارش خروجی موتور قطعی مخزن VIDA است و جایگزین طراحی تفصیلی، تأیید مهندس مسئول یا مجوز اجرا نیست.",
        "",
    ]
    return "\n".join(lines)
