"""Validate actual connected engine contracts before persistence or quota commit."""
import json
import math

from .errors import PanelError

_STATUSES = ("FAIL", "WARNING", "NOT_CHECKED", "PASS")
_REQUIRED = {
    "system_sizing": ("required_dc_kwp", "module_count", "nominal_dc_kwp"),
    "bess_sizing": ("usable_energy_requirement_kwh", "nominal_energy_requirement_kwh"),
    "yield_estimate": ("annual_energy_kwh", "monthly_energy_kwh", "capacity_factor"),
    "string_sizing": ("voc_at_tmin_v", "valid_string_length_interval"),
    "financial_model": ("currency", "cash_flows", "npv"),
    "cable_calculation": ("resistance_per_conductor_ohm", "voltage_drop_v", "voltage_drop_fraction", "power_loss_w"),
}


def _invalid():
    raise PanelError(502, "ENGINE_OUTPUT_INVALID", "خروجی محاسبه کامل یا سازگار نبود؛ نتیجه‌ای ثبت نشد. دوباره تلاش کنید.")


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _close(left, right):
    if not _number(left) or not _number(right) or not math.isclose(left, right, rel_tol=1e-8, abs_tol=1e-8):
        _invalid()


def validate_result(tool_id, output, inputs):
    if not isinstance(output, dict):
        _invalid()
    try:
        encoded = json.dumps(output, allow_nan=False)
    except (ValueError, TypeError, OverflowError, RecursionError):
        _invalid()
    if len(encoded) > 2_000_000:
        _invalid()
    checks = output.get("checks")
    if not isinstance(checks, list) or not checks:
        _invalid()
    for check in checks:
        if (not isinstance(check, dict) or check.get("status") not in _STATUSES
                or not isinstance(check.get("category"), str) or not check["category"].strip()):
            _invalid()
    overall = next(status for status in _STATUSES if any(check["status"] == status for check in checks))
    cable = tool_id == "cable_calculation"
    if output.get("inputs" if cable else "normalized_inputs") != inputs:
        _invalid()
    # Cable's existing flat contract has checks but no overall status.
    if not cable or "status" in output:
        if output.get("status") != overall:
            _invalid()
    body = output if cable else output.get("result")
    if not isinstance(body, dict) or any(key not in body for key in _REQUIRED[tool_id]):
        _invalid()
    for key in ("assumptions", "limitations"):
        if not isinstance(output.get(key), list) or any(not isinstance(item, str) for item in output[key]):
            _invalid()
    if not output["limitations"]:
        _invalid()
    for key in _REQUIRED[tool_id]:
        value = body[key]
        if key in {"currency", "cash_flows", "monthly_energy_kwh", "valid_string_length_interval"}:
            continue
        if value is not None and not _number(value):
            _invalid()
        if overall == "PASS" and value is None:
            _invalid()
    if tool_id == "yield_estimate":
        annual, monthly = body["annual_energy_kwh"], body["monthly_energy_kwh"]
        if body.get("production_type") not in {"ESTIMATED", "SIMULATED"}:
            _invalid()
        if annual is not None and (annual < 0 or not _number(body["capacity_factor"]) or not 0 <= body["capacity_factor"] <= 1):
            _invalid()
        if monthly is not None:
            if not isinstance(monthly, list) or len(monthly) != 12 or any(not _number(x) or x < 0 for x in monthly):
                _invalid()
            _close(annual, sum(monthly))
        if annual is not None:
            _close(body["capacity_factor"], annual / (inputs["installed_dc_kwp"] * 8760))
        if annual is None and any(c["category"] == "yield_data_availability" and c["status"] == "PASS" for c in checks):
            _invalid()
    elif tool_id == "system_sizing" and body["module_count"] is not None:
        count = body["module_count"]
        if type(count) is not int or count < 0 or not inputs.get("module_power_w"):
            _invalid()
        _close(body["nominal_dc_kwp"], count * inputs["module_power_w"] / 1000)
    elif tool_id == "bess_sizing" and body["nominal_energy_requirement_kwh"] is not None:
        dod, efficiency = inputs.get("usable_dod"), inputs.get("discharge_efficiency")
        if not dod or not efficiency:
            _invalid()
        _close(body["nominal_energy_requirement_kwh"], body["usable_energy_requirement_kwh"] / (dod * efficiency))
    elif tool_id == "financial_model":
        if (body["currency"] != inputs["currency"] or not isinstance(body["currency"], str)
                or not body["currency"].strip() or not isinstance(body["cash_flows"], list) or not body["cash_flows"]):
            _invalid()
        rows = body["cash_flows"]
        if len(rows) != inputs["project_life_years"] + 1:
            _invalid()
        for year, row in enumerate(rows):
            if (not isinstance(row, dict) or type(row.get("year")) is not int or row["year"] != year
                    or not _number(row.get("net_cash_flow")) or not _number(row.get("discounted_cash_flow"))):
                _invalid()
        _close(body["npv"], math.fsum(row["discounted_cash_flow"] for row in rows))
    elif tool_id == "string_sizing" and body["valid_string_length_interval"] is not None:
        interval = body["valid_string_length_interval"]
        if (not isinstance(interval, dict) or type(interval.get("min")) is not int or type(interval.get("max")) is not int
                or interval["min"] > interval["max"] or interval["min"] <= 0):
            _invalid()
    elif cable:
        if any(not _number(body[key]) or body[key] < 0 for key in _REQUIRED[tool_id]):
            _invalid()
        _close(body["voltage_drop_fraction"], body["voltage_drop_v"] / inputs["voltage_v"])
    return {**output, "status": overall} if cable else output
