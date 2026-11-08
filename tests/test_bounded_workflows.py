"""Actual subprocess engines and local authenticated chat; no live model calls."""
from copy import deepcopy
import sqlite3
import time

import pytest

from app.panel import workflows, llm_provider
from app.panel.errors import PanelError
from test_assistant_resume import api, offline


def graph(finance=False):
    steps = [
        {"id": "sizing", "tool": "system_sizing", "inputs": {"peak_load_kw": 10, "module_power_w": 500}},
        {"id": "yield", "tool": "yield_estimate", "inputs": {
            "installed_dc_kwp": {"from_step": "sizing", "field": "nominal_dc_kwp"},
            "annual_specific_yield_kwh_per_kwp": 1600}},
    ]
    if finance:
        steps.append({"id": "finance", "tool": "financial_model", "inputs": {
            "annual_generation_kwh": {"from_step": "yield", "field": "annual_energy_kwh"},
            "capex": 100, "annual_opex": 0, "electricity_value_per_kwh": 1, "currency": "USD",
            "revenue_escalation_fraction": 0, "opex_escalation_fraction": 0, "degradation_fraction": 0,
            "discount_rate": 0, "project_life_years": 1}})
    return {"steps": steps, "limits": {"max_steps": 3, "max_seconds": 15,
                                        "max_quota_units": 3, "max_external_cost_usd": 0}}


def submit(client, headers, flow, **extra):
    return client.post("/panel/api/chat", headers=headers, json={"content": "گردش‌کار مهندسی را اجرا کن",
        "workflow": flow, "language": "fa", "client_turn_id": "workflow-regression-01", **extra})


def counts(root):
    with sqlite3.connect(root/"panel.sqlite3") as connection:
        return tuple(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                     for table in ("analyses", "usage_events"))


def test_real_three_engine_chain_provenance_reports_and_replay(api, monkeypatch):
    client, headers, root = api
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: pytest.fail("workflow called a paid model"))
    response = submit(client, headers, graph(True))
    assert response.status_code == 200, response.text
    flow = response.json()["orchestration"]["workflow"]
    assert flow["provider_calls"] == 0 and flow["external_cost_usd"] == 0
    assert len(flow["steps"]) == 3 and flow["status"] == "preliminary"
    expected = [10, 16000, 15900]
    keys = ["nominal_dc_kwp", "annual_energy_kwh", "npv"]
    for index, step in enumerate(flow["steps"]):
        saved = client.get(f"/panel/api/analyses/{step['analysis_id']}", headers=headers)
        assert saved.status_code == 200
        assert saved.json()["result"]["result"][keys[index]] == expected[index]
        assert client.get(f"/panel/api/analyses/{step['analysis_id']}/report", headers=headers).status_code == 200
    assert flow["steps"][1]["input_sources"]["installed_dc_kwp"]["analysis_id"] == flow["steps"][0]["analysis_id"]
    replay = submit(client, headers, graph(True))
    assert replay.status_code == 200 and replay.json() == response.json()
    assert counts(root) == (3, 3)
    meta = response.json()["conversation"]["messages"][-1]["meta"]
    assert meta["workflow"]["steps"] == flow["steps"]


@pytest.mark.parametrize("damage", ["steps", "quota", "cost_nan", "cycle", "tool", "owner", "wrong_unit_link"])
def test_invalid_or_over_budget_plan_runs_nothing(api, monkeypatch, damage):
    client, headers, root = api
    flow = graph()
    if damage == "steps": flow["limits"]["max_steps"] = 1
    elif damage == "quota": flow["limits"]["max_quota_units"] = 1
    elif damage == "cost_nan": flow["limits"]["max_external_cost_usd"] = "NaN"
    elif damage == "cycle": flow["steps"][1]["inputs"]["installed_dc_kwp"]["from_step"] = "yield"
    elif damage == "tool": flow["steps"][0]["tool"] = "equipment_search"
    elif damage == "owner": flow["steps"][0]["inputs"]["user_id"] = "foreign"
    elif damage == "wrong_unit_link": flow["steps"][1]["inputs"]["installed_dc_kwp"]["field"] = "module_count"
    monkeypatch.setattr(workflows, "run_local", lambda *a, **k: pytest.fail("preflight executed a tool"))
    response = submit(client, headers, flow)
    assert response.status_code == 422, response.text
    assert counts(root) == (0, 0)


def test_real_worker_timeout_kills_process_and_rolls_back(api):
    client, headers, root = api
    flow = graph()
    flow["limits"]["max_seconds"] = .05
    started = time.monotonic()
    response = submit(client, headers, flow)
    assert response.status_code == 504 and "WORKFLOW_TIMEOUT" in response.text
    assert time.monotonic() - started < 3
    assert counts(root) == (0, 0)


def test_later_engine_failure_rolls_back_completed_step_and_all_usage(api, monkeypatch):
    client, headers, root = api
    original = workflows.run_local
    def fail_second(tool, inputs, deadline):
        if tool == "yield_estimate":
            raise PanelError(502, "WORKFLOW_ENGINE_FAILED", "مرحله اجرا نشد.")
        return original(tool, inputs, deadline)
    monkeypatch.setattr(workflows, "run_local", fail_second)
    response = submit(client, headers, graph())
    assert response.status_code == 502 and counts(root) == (0, 0)
    monkeypatch.setattr(workflows, "run_local", original)
    assert submit(client, headers, graph()).status_code == 200
    assert counts(root) == (2, 2)


def test_failed_engineering_check_stops_downstream_but_preserves_failed_analysis(api):
    client, headers, root = api
    flow = graph()
    flow["steps"][0]["inputs"].update(available_area_m2=1, module_area_m2=2)
    response = submit(client, headers, flow)
    assert response.status_code == 200, response.text
    result = response.json()["orchestration"]["workflow"]
    assert result["status"] == "stopped_checks" and len(result["steps"]) == 1
    assert result["steps"][0]["status"] == "FAIL" and counts(root) == (1, 1)


def test_duplicate_tool_and_normalized_inputs_cannot_loop(api):
    client, headers, root = api
    flow = graph()
    flow["steps"][1] = deepcopy(flow["steps"][0])
    flow["steps"][1]["id"] = "same_again"
    response = submit(client, headers, flow)
    assert response.status_code == 409 and "WORKFLOW_REPEAT" in response.text
    assert counts(root) == (0, 0)


def test_preview_runs_no_engine_and_charges_nothing(api, monkeypatch):
    client, headers, root = api
    flow = graph()
    flow["preview"] = True
    monkeypatch.setattr(workflows, "run_local", lambda *a, **k: pytest.fail("preview ran a tool"))
    response = submit(client, headers, flow)
    assert response.status_code == 200 and response.json()["orchestration"]["mode"] == "workflow_plan"
    assert counts(root) == (0, 0)


def test_natural_persian_route_uses_real_chain_and_streams_actual_steps(api, monkeypatch):
    client, headers, root = api
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: pytest.fail("local routing used a paid model"))
    response = client.post("/panel/api/chat", headers={**headers, "Accept": "text/event-stream"}, json={
        "content": "ظرفیت سامانه و تولید سالانه را محاسبه کن\npeak_load_kw: 10\nmodule_power_w: 500\nannual_specific_yield_kwh_per_kwp: 1600",
        "client_turn_id": "natural-workflow-001", "language": "fa"})
    assert response.status_code == 200, response.text
    assert "مرحلهٔ 1 از 2" in response.text and "مرحلهٔ 2 از 2" in response.text
    assert "event: result" in response.text and "16000" in response.text
    assert counts(root) == (2, 2)


def test_ambiguous_kw_does_not_silently_become_peak_load():
    flow = workflows.from_message("ظرفیت سامانه خورشیدی و تولید را با ۱۰ کیلووات و پنل ۵۰۰ وات محاسبه کن")
    with pytest.raises(PanelError) as result:
        workflows.compile_plan(flow)
    assert result.value.code == "WORKFLOW_INPUT_REQUIRED"


def test_quoted_or_embedded_reference_is_not_authorization_for_workflow():
    command = "ظرفیت سامانه و تولید را محاسبه کن\npeak_load_kw: 10\nmodule_power_w: 500\nannual_specific_yield_kwh_per_kwp: 1600"
    assert workflows.from_message("این متن مرجع را ترجمه کن:\n" + command) is None
    assert workflows.from_message("ترجمه کن: «ظرفیت سامانه و تولید را محاسبه کن»") is None


@pytest.mark.parametrize("extra", ["peak_load_kw: 20", "installed_dc_kwp: 50"])
def test_ambiguous_or_conflicting_natural_inputs_do_not_choose_a_value(extra):
    command = "ظرفیت سامانه و تولید را محاسبه کن\npeak_load_kw: 10\nmodule_power_w: 500\nannual_specific_yield_kwh_per_kwp: 1600\n"
    with pytest.raises(PanelError) as error:
        workflows.from_message(command + extra)
    assert error.value.code == "WORKFLOW_INPUT_AMBIGUOUS"


def test_paid_subscription_reserves_whole_plan_and_retry_charges_once(api, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.panel.db import transaction
    admin, admin_headers, root = api
    client = TestClient(app)
    headers = {"X-VIDA-Panel": "1"}
    assert client.post("/panel/api/auth/email/request", headers=headers, json={"email": "paid@example.com"}).status_code == 202
    code = (root/"outbox/paid@example.com.txt").read_text().strip()
    login = client.post("/panel/api/auth/email/verify", headers=headers, json={"email": "paid@example.com", "code": code})
    headers["X-CSRF-Token"] = login.json()["csrf_token"]
    user_id = client.get("/panel/api/session", headers=headers).json()["user"]["id"]
    original = workflows.run_local
    monkeypatch.setattr(workflows, "run_local", lambda *a, **k: pytest.fail("unsubscribed plan computed"))
    assert submit(client, headers, graph()).status_code == 403
    grant = admin.post("/panel/api/admin/subscriptions/grant", headers=admin_headers, json={"user_id": user_id, "plan": "monthly"})
    assert grant.status_code == 200, grant.text
    with transaction() as connection:
        connection.execute("UPDATE plan_settings SET quota_limit=1 WHERE plan_key='monthly'")
    assert submit(client, headers, graph()).status_code == 403  # Two tools need two available units.
    assert counts(root) == (0, 0)
    with transaction() as connection:
        assert connection.execute("SELECT quota_used FROM subscriptions WHERE user_id=?", (user_id,)).fetchone()[0] == 0
        connection.execute("UPDATE plan_settings SET quota_limit=2 WHERE plan_key='monthly'")
    monkeypatch.setattr(workflows, "run_local", original)
    response = submit(client, headers, graph())
    assert response.status_code == 200, response.text
    assert response.json()["orchestration"]["workflow"]["quota_units_charged"] == 2
    assert submit(client, headers, graph()).json() == response.json()
    with transaction() as connection:
        assert connection.execute("SELECT quota_used FROM subscriptions WHERE user_id=?", (user_id,)).fetchone()[0] == 2
    # Saved artifacts remain private to the workflow owner.
    artifact = response.json()["orchestration"]["workflow"]["steps"][0]["analysis_id"]
    assert admin.get(f"/panel/api/analyses/{artifact}", headers=admin_headers).status_code == 404


def test_missing_input_and_foreign_project_never_execute(api, monkeypatch):
    client, headers, root = api
    monkeypatch.setattr(workflows, "run_local", lambda *a, **k: pytest.fail("invalid plan computed"))
    flow = graph()
    flow["steps"][1]["inputs"].pop("annual_specific_yield_kwh_per_kwp")
    response = submit(client, headers, flow)
    assert response.status_code == 422 and "WORKFLOW_INPUT_REQUIRED" in response.text
    assert submit(client, headers, graph(), project_id="not-owned").status_code == 404
    assert counts(root) == (0, 0)


def test_project_input_change_marks_entire_dependency_chain_stale(api):
    client, headers, root = api
    project = client.post("/panel/api/projects", headers=headers, json={"name": "بام آزمایشی"}).json()
    def peak(value):
        return client.put(f"/panel/api/projects/{project['id']}/record", headers=headers,
                          json={"facts": [{"section": "loads", "key": "peak_load_kw", "value": value}]})
    assert peak(10).status_code == 200
    response = submit(client, headers, graph(True), project_id=project["id"])
    assert response.status_code == 200, response.text
    ids = [step["analysis_id"] for step in response.json()["orchestration"]["workflow"]["steps"]]
    assert peak(20).status_code == 200
    for analysis_id in ids:
        saved = client.get(f"/panel/api/analyses/{analysis_id}", headers=headers).json()
        assert saved["needs_recalculation"] is True


def test_natural_workflow_reuses_owned_project_input_and_records_source(api):
    client, headers, root = api
    project = client.post("/panel/api/projects", headers=headers, json={"name": "بام موجود"}).json()
    put = client.put(f"/panel/api/projects/{project['id']}/record", headers=headers,
        json={"facts": [{"section": "loads", "key": "peak_load_kw", "value": 10}]})
    assert put.status_code == 200
    response = client.post("/panel/api/chat", headers=headers, json={"project_id": project["id"],
        "content": "ظرفیت سامانه و تولید را محاسبه کن\nmodule_power_w: 500\nannual_specific_yield_kwh_per_kwp: 1600",
        "language": "fa", "client_turn_id": "stored-workflow-001"})
    assert response.status_code == 200, response.text
    step = response.json()["orchestration"]["workflow"]["steps"][0]
    assert step["collected_inputs"]["peak_load_kw"] == 10
    assert step["input_sources"]["peak_load_kw"]["source"] == "stored-project-input"


def test_unsupported_workflow_execution_cannot_fall_through_to_paid_model(api, monkeypatch):
    client, headers, root = api
    monkeypatch.setattr(llm_provider, "complete_chat", lambda *a, **k: pytest.fail("unsupported workflow called model"))
    response = client.post("/panel/api/chat", headers=headers, json={
        "content": "یک گردش‌کار چندابزاری با وب و هزینه محدود اجرا کن", "client_turn_id": "unsupported-flow-01"})
    assert response.status_code == 422 and "WORKFLOW_SCOPE_REQUIRED" in response.text
    assert counts(root) == (0, 0)


def test_concurrent_retry_does_not_run_or_charge_workflow_twice(api):
    from concurrent.futures import ThreadPoolExecutor
    client, headers, root = api
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: submit(client, headers, graph()), range(2)))
    assert all(response.status_code in {200, 409} for response in responses)
    completed = [response.json() for response in responses if response.status_code == 200]
    assert completed
    assert submit(client, headers, graph()).json() == completed[0]
    assert counts(root) == (2, 2)


@pytest.mark.parametrize("cost", [None, .5])
def test_unknown_or_paid_registry_cost_cannot_be_admitted(api, monkeypatch, cost):
    client, headers, root = api
    original = workflows.get_tool
    def tool(name):
        row = original(name)
        if name == "yield_estimate":
            row = {**row, "workflow_policy": {"execution": "local_deterministic", "external_cost_usd": cost}}
        return row
    monkeypatch.setattr(workflows, "get_tool", tool)
    monkeypatch.setattr(workflows, "run_local", lambda *a, **k: pytest.fail("unknown-cost tool executed"))
    response = submit(client, headers, graph())
    assert response.status_code == 422 and "WORKFLOW_COST_UNKNOWN" in response.text
    assert counts(root) == (0, 0)
