"""Bounded, atomic workflows of the existing deterministic engineering tools."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import engineering, project_record, records
from .db import iso, transaction
from .engine_output import validate_result
from .errors import PanelError
from .security import new_token
from .subscriptions import charge
from .tool_registry import get_tool, WORKFLOW_LOCAL_TOOLS

LOCAL_TOOLS = WORKFLOW_LOCAL_TOOLS
# Transfer only quantities with the same meaning/unit, not arbitrary output paths.
EDGES = {
    ("system_sizing", "nominal_dc_kwp", "yield_estimate", "installed_dc_kwp"): "module_count_dc_capacity",
    ("yield_estimate", "annual_energy_kwh", "financial_model", "annual_generation_kwh"): "yield_data_availability",
}


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    max_steps: int = Field(default=3, ge=1, le=3, strict=True)
    max_seconds: float = Field(default=15, ge=.05, le=20, strict=True)
    max_quota_units: int = Field(default=3, ge=0, le=3, strict=True)
    max_external_cost_usd: float = Field(default=0, ge=0, le=100, strict=True)


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,31}$")
    tool: str = Field(max_length=50)
    inputs: dict = Field(min_length=1, max_length=30)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    steps: list[Step] = Field(min_length=2, max_length=3)
    limits: Limits = Field(default_factory=Limits)
    preview: bool = Field(default=False, strict=True)


def capabilities():
    return {"max_steps": 3, "max_seconds": 20, "max_quota_units": 3,
            "external_cost_usd": 0, "provider_calls": 0,
            "cost_scope": "external model/web/service fees only; hosting excluded",
            "tools": sorted(LOCAL_TOOLS), "links": [list(edge) for edge in EDGES]}


def from_message(text, project_inputs=None):
    """A narrow real local route; free-form/model plans are not trusted as executable graphs."""
    from .ai_orchestrator import _conceptual_question, _explicit_user_inputs, _parse_labeled_inputs, _western_digits, _conflicting_statements
    from .web_sources import explicit_calculation
    folded = text.lower()
    header = folded.splitlines()[0].strip() if folded else ""
    if (not explicit_calculation(header) or _conceptual_question(header)
            or any(marker in header for marker in ("ترجمه", "متن مرجع", "نقل قول", "translate", "quoted", "«", "»", '"', "`"))
            or not any(word in header for word in ("تولید", "yield", "generation"))
            or not any(word in header for word in ("ظرفیت", "اندازه", "سامانه", "system sizing"))):
        return None
    project_inputs = project_inputs or {}
    sizing = {**project_inputs.get("system_sizing", {}), **_explicit_user_inputs("system_sizing", text)}
    labeled = _parse_labeled_inputs("system_sizing", _western_digits(text))
    for key in ("peak_load_kw", "required_daily_energy_kwh", "required_annual_energy_kwh"):
        if key not in labeled and key not in project_inputs.get("system_sizing", {}):
            sizing.pop(key, None)
    energy = {**project_inputs.get("yield_estimate", {}), **_explicit_user_inputs("yield_estimate", text)}
    if "installed_dc_kwp" in _parse_labeled_inputs("yield_estimate", _western_digits(text)):
        _error("WORKFLOW_INPUT_AMBIGUOUS", "در این گردش‌کار ظرفیتِ تولید از نتیجهٔ اندازه‌گذاری گرفته می‌شود؛ ظرفیت مستقل را هم‌زمان تعیین نکنید.")
    energy["installed_dc_kwp"] = {"from_step": "sizing", "field": "nominal_dc_kwp"}
    if "annual_specific_yield_kwh_per_kwp" not in energy and "specific_yield_kwh_per_kwp" in sizing:
        energy["annual_specific_yield_kwh_per_kwp"] = sizing["specific_yield_kwh_per_kwp"]
    steps = [{"id": "sizing", "tool": "system_sizing", "inputs": sizing},
             {"id": "yield", "tool": "yield_estimate", "inputs": energy}]
    if any(word in header for word in ("مالی", "اقتصاد", "financial")):
        finance = _explicit_user_inputs("financial_model", text)
        if "annual_generation_kwh" in finance:
            _error("WORKFLOW_INPUT_AMBIGUOUS", "در این گردش‌کار انرژیِ تحلیل مالی از مرحلهٔ تولید گرفته می‌شود؛ انرژی مستقل را هم‌زمان تعیین نکنید.")
        finance["annual_generation_kwh"] = {"from_step": "yield", "field": "annual_energy_kwh"}
        steps.append({"id": "finance", "tool": "financial_model", "inputs": finance})
    for step in steps:
        if _conflicting_statements(step["tool"], text):
            _error("WORKFLOW_INPUT_AMBIGUOUS", "برای یک ورودی چند مقدار متفاوت آمده است؛ مقدار معتبر را مشخص کنید.")
    return {"steps": steps}


def requests_execution(text):
    from .ai_orchestrator import _conceptual_question
    folded = text.lower().replace("\u200c", "")
    return (not _conceptual_question(text)
            and any(word in folded for word in ("گردشکار", "چندابزاری", "workflow"))
            and any(word in folded for word in ("اجرا", "انجام", "محاسبه", "execute", "run ")))


def _error(code, message, status=422):
    raise PanelError(status, code, message)


def compile_plan(raw):
    try:
        plan = Plan.model_validate(raw)
        if len(json.dumps(raw, allow_nan=False)) > 100_000:
            raise ValueError()
    except (ValidationError, ValueError, TypeError, RecursionError):
        _error("WORKFLOW_PLAN_INVALID", "برنامه یا سقف اجرای گردش‌کار معتبر نیست.")
    if len(plan.steps) > min(plan.limits.max_steps, plan.limits.max_quota_units):
        _error("WORKFLOW_BUDGET", "تعداد مراحل از سقف مرحله یا سهمیهٔ تعیین‌شده بیشتر است.")
    previous = {}
    for step in plan.steps:
        if step.id in previous or step.tool not in LOCAL_TOOLS:
            _error("WORKFLOW_TOOL_DENIED", "ابزار بیرونی، مرحلهٔ تکراری یا ابزار نامعتبر در برنامه پذیرفته نیست.")
        row = get_tool(step.tool)
        policy = row.get("workflow_policy") or {}
        cost = policy.get("external_cost_usd")
        if (policy.get("execution") != "local_deterministic" or type(cost) not in (int, float) or cost != 0
                or cost > plan.limits.max_external_cost_usd):
            _error("WORKFLOW_COST_UNKNOWN", "هزینه یا دامنهٔ اجرای این ابزار برای سقف تعیین‌شده معتبر نیست؛ اجرا نشد.")
        fields = {f"{f['group']}.{f['name']}" if f.get("group") else f["name"]: f for f in row["fields"]}
        for key, value in step.inputs.items():
            if key not in fields:
                _error("WORKFLOW_INPUT_DENIED", "این ورودی به ابزار انتخاب‌شده تعلق ندارد.")
            if fields[key].get("type", "number") == "number" and isinstance(value, bool):
                _error("WORKFLOW_INPUT_INVALID", "برای ورودی عددی، مقدار عددی صریح لازم است.")
            if isinstance(value, dict):
                if not isinstance(value.get("from_step"), str) or not isinstance(value.get("field"), str):
                    _error("WORKFLOW_LINK_INVALID", "مرجع مرحله معتبر نیست.")
                source = previous.get(value.get("from_step"))
                edge = (source.tool, value.get("field"), step.tool, key) if source else None
                if set(value) != {"from_step", "field"} or edge not in EDGES:
                    _error("WORKFLOW_LINK_INVALID", "ارتباط مراحل یا واحدِ مقدار انتقالی معتبر نیست.")
        required = [key for key, field in fields.items() if field.get("required")]
        if step.tool == "system_sizing":
            required += ["module_power_w"]
            if not step.inputs.get("peak_load_kw"):
                required += ["specific_yield_kwh_per_kwp"]
                if not any(step.inputs.get(k) for k in ("required_daily_energy_kwh", "required_annual_energy_kwh")):
                    required += ["required_daily_energy_kwh"]
        elif step.tool == "yield_estimate":
            required += ["annual_specific_yield_kwh_per_kwp"]
        elif step.tool == "bess_sizing":
            required += ["usable_dod", "discharge_efficiency"]
            if not step.inputs.get("required_energy_kwh"):
                required += ["peak_power_kw", "autonomy_hours"]
        missing = [fields[key].get("label") or key for key in set(required) if step.inputs.get(key) in (None, "")]
        if missing:
            _error("WORKFLOW_INPUT_REQUIRED", "برای آغاز گردش‌کار دادهٔ معتبر لازم است: " + "، ".join(sorted(missing)))
        previous[step.id] = step
    return plan


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        _error("WORKFLOW_TIMEOUT", "مهلت گردش‌کار تمام شد؛ نتیجه و سهمیه‌ای ثبت نشد.", 504)
    return remaining


def run_local(tool, inputs, deadline):
    request = json.dumps({"tool": tool, "inputs": inputs}, allow_nan=False).encode()
    if len(request) > 100_000:
        _error("WORKFLOW_INPUT_TOO_LARGE", "حجم ورودی مرحله بیش از حد مجاز است.")
    root = Path(__file__).resolve().parents[2]
    # No provider key, panel secret, user filename or DB path is passed to the worker.
    env = {"PATH": os.getenv("PATH", ""), "PYTHONPATH": str(root), "PYTHONIOENCODING": "utf-8", "LANG": "C.UTF-8"}
    try:
        process = subprocess.run([sys.executable, "-m", "app.panel.workflow_worker"], input=request,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=root, env=env, timeout=_remaining(deadline), check=True)
    except subprocess.TimeoutExpired:
        _error("WORKFLOW_TIMEOUT", "مهلت مرحله تمام شد؛ پردازش متوقف و نتیجه‌ای ثبت نشد.", 504)
    except (OSError, subprocess.CalledProcessError):
        _error("WORKFLOW_ENGINE_FAILED", "اجرای مرحله انجام نشد؛ نتیجه‌ای ثبت نشد.", 502)
    _remaining(deadline)
    try:
        if len(process.stdout) > 2_100_000:
            raise ValueError()
        response = json.loads(process.stdout)
        if not isinstance(response, dict) or type(response.get("ok")) is not bool:
            raise ValueError()
    except (ValueError, TypeError):
        _error("WORKFLOW_ENGINE_FAILED", "خروجی مرحله قابل بررسی نبود؛ نتیجه‌ای ثبت نشد.", 502)
    if not response["ok"]:
        if response.get("status") == 422:
            _error("WORKFLOW_ENGINE_REJECTED", "موتور این مرحله را نپذیرفت؛ ورودی‌ها را بررسی کنید.")
        _error("WORKFLOW_ENGINE_FAILED", "خروجی معتبر از مرحله دریافت نشد؛ نتیجه‌ای ثبت نشد.", 502)
    return response["result"]


def execute(user, conversation, project_id, raw, content, turn_id, on_activity=None, *, project_inputs=None, from_chat=False):
    from .chat_service import _message_meta, _store_receipt, _table_from_result
    plan = compile_plan(raw)
    titles = [get_tool(step.tool)["tool_name"] for step in plan.steps]
    if plan.preview:
        result = {"mode": "workflow_plan", "assistant_message": "برنامهٔ اجرا: " + " ← ".join(titles),
                  "workflow": {"status": "planned", "limits": plan.limits.model_dump(),
                               "provider_calls": 0, "external_cost_usd": 0, "quota_units_charged": 0,
                               "cost_scope": "external-service fees; hosting excluded",
                               "steps": [{"id": step.id, "tool": step.tool, "title": title, "inputs": step.inputs}
                                         for step, title in zip(plan.steps, titles)]}}
    else:
        result = None
    completed, by_id, fingerprints = [], {}, set()
    quota_units = 0
    # The deadline covers worker startup/execution, result checks and DB work after lock acquisition.
    with transaction() as connection:
        records._own_conversation(connection, user["id"], conversation["id"])
        records._own_project(connection, user["id"], project_id)
        deadline = time.monotonic() + plan.limits.max_seconds
        # Check the entire plan's permission/quota atomically before computing anything.
        connection.execute("SAVEPOINT workflow_quota")
        for step in plan.steps:
            charge(connection, user, step.tool)
        connection.execute("ROLLBACK TO workflow_quota")
        connection.execute("RELEASE workflow_quota")
        if not plan.preview:
            for index, step in enumerate(plan.steps):
                _remaining(deadline)
                values, origins = {}, {}
                for key, value in step.inputs.items():
                    if isinstance(value, dict):
                        source = by_id[value["from_step"]]
                        category = EDGES[(source["tool"], value["field"], step.tool, key)]
                        if not any(check["category"] == category and check["status"] == "PASS" for check in source["output"]["checks"]):
                            _error("WORKFLOW_RESULT_INCOMPLETE", "نتیجهٔ مرحلهٔ قبل برای ادامه تأیید نشده است.")
                        value = source["output"]["result"].get(value["field"])
                        if not isinstance(value, (int, float)) or isinstance(value, bool):
                            _error("WORKFLOW_RESULT_INCOMPLETE", "مقدار لازم در نتیجهٔ مرحلهٔ قبل موجود نیست.")
                        origins[key] = {"analysis_id": source["analysis_id"], "field": step.inputs[key]["field"]}
                    else:
                        from .ai_orchestrator import _explicit_user_inputs
                        stored = (project_inputs or {}).get(step.tool, {})
                        source = ("stored-project-input" if from_chat and key in stored and stored[key] == value
                                  and key not in _explicit_user_inputs(step.tool, content) else "explicit-workflow-input")
                        origins[key] = {"source": source}
                    values[key] = value
                normalized = engineering.normalize_inputs(step.tool, values)
                try:
                    validated = engineering.TOOLS[step.tool]["model"].model_validate(normalized).model_dump()
                except ValidationError:
                    _error("WORKFLOW_INPUT_INVALID", "ورودی این مرحله با قرارداد موتور سازگار نیست.")
                fingerprint = hashlib.sha256(json.dumps([step.tool, validated], sort_keys=True).encode()).hexdigest()
                if fingerprint in fingerprints:
                    _error("WORKFLOW_REPEAT", "اجرای دوبارهٔ همان ابزار با ورودی یکسان متوقف شد.", 409)
                fingerprints.add(fingerprint)
                if on_activity:
                    on_activity("calc", {"step": index+1, "total": len(plan.steps), "tool_name": titles[index]})
                quota_units += int(charge(connection, user, step.tool) is not None)
                output = validate_result(step.tool, run_local(step.tool, values, deadline), validated)
                _remaining(deadline)
                analysis_id = new_token()
                connection.execute("INSERT INTO analyses(id,user_id,project_id,conversation_id,tool_key,inputs_json,result_json,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (analysis_id, user["id"], project_id, conversation["id"], step.tool,
                     json.dumps(normalized, ensure_ascii=False), json.dumps(output, ensure_ascii=False), iso()))
                project_record.note_basis(connection, user["id"], project_id, analysis_id, step.tool, normalized)
                parent_refs = [origin for origin in origins.values() if "analysis_id" in origin]
                if parent_refs:
                    saved_basis = connection.execute("SELECT basis_json FROM analyses WHERE id=? AND user_id=?",
                                                     (analysis_id, user["id"])).fetchone()
                    basis = json.loads(saved_basis["basis_json"] or "[]") + parent_refs
                    connection.execute("UPDATE analyses SET basis_json=? WHERE id=? AND user_id=?",
                                       (json.dumps(basis), analysis_id, user["id"]))
                completed.append({"id": step.id, "tool": step.tool, "title": titles[index], "analysis_id": analysis_id,
                    "status": output["status"], "input_sources": origins, "collected_inputs": normalized,
                    "tables": _table_from_result(step.tool, output, "fa"), "assumptions": output["assumptions"],
                    "limitations": output["limitations"], "summary": engineering.summarize(step.tool, output)})
                by_id[step.id] = {"tool": step.tool, "output": output, "analysis_id": analysis_id}
                if output["status"] == "FAIL":
                    break
            status = ("stopped_checks" if completed[-1]["status"] == "FAIL" else
                      "preliminary" if any(step["status"] != "PASS" for step in completed) else "completed")
            message = {"stopped_checks": "گردش‌کار پس از رد کنترل مهندسی متوقف شد؛ مراحل بعد اجرا نشدند.",
                "preliminary": "مراحل محاسبه اجرا شدند؛ بعضی کنترل‌ها مقدماتی یا انجام‌نشده‌اند.",
                "completed": "مراحل محاسبه و کنترل‌های مربوط اجرا شدند؛ محدودیت‌های هر موتور پابرجاست."}[status]
            message += "\n" + "\n".join(f"{index+1}. {step['title']}: {step['summary']}" for index, step in enumerate(completed))
            result = {"mode": "workflow_result", "assistant_message": message,
                "workflow": {"status": status, "steps": completed, "planned_steps": len(plan.steps),
                    "limits": plan.limits.model_dump(), "elapsed_seconds": round(plan.limits.max_seconds-_remaining(deadline), 3),
                    "external_cost_usd": 0, "provider_calls": 0,
                    "quota_units_charged": quota_units,
                    "cost_scope": "external-service fees; hosting excluded"}}
        result.update(tool_id=None, needs_clarification=False, analysis=None, tables=[], charts=None)
        now = iso()
        connection.execute("INSERT INTO messages(id,conversation_id,user_id,role,content,meta_json,created_at) VALUES(?,?,?,?,?,?,?)",
            (new_token(), conversation["id"], user["id"], "user", content,
             json.dumps({"context_project_id": project_id}), now))
        connection.execute("INSERT INTO messages(id,conversation_id,user_id,role,content,meta_json,created_at) VALUES(?,?,?,?,?,?,?)",
            (new_token(), conversation["id"], user["id"], "assistant", result["assistant_message"],
             _message_meta(result, None, project_id), now))
        connection.execute("UPDATE conversations SET updated_at=?,project_id=? WHERE id=? AND user_id=?",
                           (now, project_id, conversation["id"], user["id"]))
        _remaining(deadline)
        # The regular chat snapshot uses the same transaction and includes the just-saved messages.
        from .chat_service import _snapshot
        payload = {"conversation": _snapshot(connection, user["id"], conversation["id"]), "orchestration": result}
        if turn_id:
            _store_receipt(connection, user["id"], conversation["id"], turn_id, payload)
    return payload
