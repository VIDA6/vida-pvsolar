"""Formal Tool Registry for VIDA AI chat and panel engineering access.

Existing deterministic engines in ``engineering.py`` are not rewritten. This
module publishes stable metadata (schemas, auth/subscription requirements, and
execution status) and delegates execution to the connected runners.
"""
from __future__ import annotations

from typing import Any

from .engineering import TOOLS, normalize_inputs, run_tool, tool_catalog
from .errors import PanelError

# Execution statuses advertised to clients and operators.
STATUS_LIVE = "LIVE"
STATUS_REQUIRES_INPUTS = "REQUIRES_INPUTS"
STATUS_UNAVAILABLE = "UNAVAILABLE"


def _json_schema_for_fields(fields: list[dict[str, Any]]) -> dict[str, Any]:
    properties: dict[str, Any] = {}
    required: list[str] = []
    for field in fields:
        name = field["name"]
        if field.get("group"):
            name = f"{field['group']}.{name}"
        kind = field.get("type", "number")
        if kind == "text":
            schema: dict[str, Any] = {"type": "string"}
        elif kind == "select":
            schema = {"type": "string", "enum": list(field.get("options") or [])}
        else:
            schema = {"type": "number"}
        schema["title"] = field.get("label") or name
        properties[name] = schema
        if field.get("required"):
            required.append(name)
    payload: dict[str, Any] = {
        "type": "object",
        "additionalProperties": True,
        "properties": properties,
    }
    if required:
        payload["required"] = required
    return payload


def _output_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "status": {"type": "string"},
            "result": {"type": "object"},
            "assumptions": {"type": "array"},
            "limitations": {"type": "array"},
        },
        "additionalProperties": True,
    }


def list_registry() -> list[dict[str, Any]]:
    """Return registry rows for every connected panel engineering tool."""
    rows: list[dict[str, Any]] = []
    for item in tool_catalog():
        key = item["key"]
        spec = TOOLS[key]
        rows.append(
            {
                "tool_id": key,
                "tool_name": item["title"],
                "description": item["summary"],
                "input_schema": _json_schema_for_fields(item["fields"]),
                "output_schema": _output_schema(),
                "authentication_requirements": {
                    "panel_session": True,
                    "csrf_on_mutate": True,
                    "header": "X-VIDA-Panel: 1",
                },
                "subscription_requirements": {
                    "paid_plan_required": True,
                    "quota_charged": True,
                    "admin_bypass": True,
                },
                "execution_status": STATUS_LIVE,
                "fields": item["fields"],
                "connected": True,
                "source_module": spec["run"].__module__,
            }
        )
    return rows


def get_tool(tool_id: str) -> dict[str, Any]:
    for row in list_registry():
        if row["tool_id"] == tool_id:
            return row
    raise PanelError(404, "TOOL_NOT_REGISTERED", "ابزار در رجیستری VIDA ثبت نشده است.")


def execute_registered_tool(tool_id: str, inputs: dict[str, Any]) -> dict[str, Any]:
    """Secure server-side execution entry used by the orchestrator and APIs."""
    get_tool(tool_id)  # validates registration
    normalized = normalize_inputs(tool_id, inputs)
    result = run_tool(tool_id, normalized if normalized else inputs)
    return {
        "tool_id": tool_id,
        "execution_status": STATUS_LIVE,
        "inputs": normalized if normalized else inputs,
        "result": result,
    }
