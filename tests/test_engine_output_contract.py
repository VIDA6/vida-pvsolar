"""Corrupt outputs fail closed; real backend math and API rollback/replay run locally."""
from copy import deepcopy
import math
import sqlite3

import pytest

from app.panel import engineering
from app.panel.engine_output import validate_result
from app.panel.errors import PanelError
from test_assistant_resume import api, offline

YIELD = {"installed_dc_kwp": 30, "annual_specific_yield_kwh_per_kwp": 1600}


@pytest.mark.parametrize("damage", ["missing_body", "missing_field", "missing_checks", "unknown_status",
    "contradictory_status", "nan", "boolean_energy", "bad_capacity_factor", "wrong_monthly_sum", "wrong_monthly_count",
    "wrong_input_echo", "fake_measured_production"])
def test_invalid_results_never_escape_shared_engine_boundary(monkeypatch, damage):
    output = deepcopy(engineering.run_tool("yield_estimate", YIELD))
    body = output["result"]
    if damage == "missing_body": output.pop("result")
    elif damage == "missing_field": body.pop("annual_energy_kwh")
    elif damage == "missing_checks": output["checks"] = []
    elif damage == "unknown_status": output["status"] = "SUCCESS"
    elif damage == "contradictory_status": output["checks"][0]["status"] = "FAIL"
    elif damage == "nan": body["annual_energy_kwh"] = math.nan
    elif damage == "boolean_energy": body["annual_energy_kwh"] = True
    elif damage == "bad_capacity_factor": body["capacity_factor"] = .9
    elif damage == "wrong_monthly_sum": body["monthly_energy_kwh"] = [1] * 12
    elif damage == "wrong_monthly_count": body["monthly_energy_kwh"] = [4000] * 11
    elif damage == "wrong_input_echo": output["normalized_inputs"]["installed_dc_kwp"] = 40
    elif damage == "fake_measured_production": body["production_type"] = "MEASURED"
    monkeypatch.setitem(engineering.TOOLS["yield_estimate"], "run", lambda _: output)
    with pytest.raises(PanelError) as caught:
        engineering.run_tool("yield_estimate", YIELD)
    assert caught.value.code == "ENGINE_OUTPUT_INVALID"


def test_actual_yield_and_battery_keep_reference_values_and_partial_results():
    assert engineering.run_tool("yield_estimate", YIELD)["result"]["annual_energy_kwh"] == 48000
    battery = engineering.run_tool("bess_sizing", {
        "required_energy_kwh": 30, "usable_dod": .6, "discharge_efficiency": .9})
    assert battery["result"]["nominal_energy_requirement_kwh"] == pytest.approx(55.5555555556)
    partial = engineering.run_tool("yield_estimate", {"installed_dc_kwp": 30})
    assert partial["status"] == "NOT_CHECKED" and partial["result"]["annual_energy_kwh"] is None


def test_legitimate_failed_engineering_check_is_not_a_transport_failure():
    result = engineering.run_tool("system_sizing", {"peak_load_kw": 10, "module_power_w": 500,
        "module_area_m2": 2, "available_area_m2": 1})
    assert result["status"] == "FAIL"
    assert result["result"]["module_count"] == 20
    assert result["result"]["required_module_area_m2"] == 40
    assert "رد شدند" in engineering.summarize("system_sizing", result)


def test_financial_negative_npv_is_valid_but_wrong_cashflow_total_is_rejected():
    values = {"capex": 100, "annual_opex": 0, "annual_generation_kwh": 10,
        "electricity_value_per_kwh": 5, "currency": "USD", "revenue_escalation_fraction": 0,
        "opex_escalation_fraction": 0, "degradation_fraction": 0, "discount_rate": 0, "project_life_years": 1}
    result = engineering.run_tool("financial_model", values)
    assert result["result"]["npv"] == -50
    result["result"]["npv"] = 50
    with pytest.raises(PanelError):
        validate_result("financial_model", result, result["normalized_inputs"])


def test_cable_overall_status_comes_from_existing_checks():
    values = {"cable_id": "C1", "one_way_length_m": 10, "section_mm2": 4,
        "resistivity_ohm_mm2_per_m": .0175, "resistance_temperature_coefficient_per_c": .00393,
        "conductor_temperature_c": 20, "reference_temperature_c": 20, "current_a": 10,
        "voltage_v": 100, "circuit": "DC_TWO_WIRE", "source": "synthetic-reference"}
    result = engineering.run_tool("cable_calculation", values)
    assert result["voltage_drop_v"] == pytest.approx(.875)
    assert result["voltage_drop_fraction"] == pytest.approx(.00875)
    assert result["status"] == "NOT_CHECKED"


@pytest.mark.parametrize("stream", [False, True])
def test_invalid_output_rolls_back_charge_and_retry_runs_exactly_once(api, monkeypatch, stream):
    client, headers, root = api
    original = engineering.TOOLS["yield_estimate"]["run"]
    monkeypatch.setitem(engineering.TOOLS["yield_estimate"], "run", lambda _: {"status": "PASS"})
    payload = {"content": "محاسبه تولید", "tool": "yield_estimate", "inputs": YIELD,
               "language": "fa", "client_turn_id": "invalid-output-retry"}
    failed = client.post("/panel/api/chat", headers={**headers, **({"Accept": "text/event-stream"} if stream else {})}, json=payload)
    assert failed.status_code == (200 if stream else 502)
    assert "ENGINE_OUTPUT_INVALID" in failed.text
    if stream:
        assert "event: error" in failed.text and "event: result" not in failed.text
    with sqlite3.connect(root/"panel.sqlite3") as connection:
        assert connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0] == 0
    monkeypatch.setitem(engineering.TOOLS["yield_estimate"], "run", original)
    result = client.post("/panel/api/chat", headers=headers, json=payload)
    assert result.status_code == 200, result.text
    assert result.json()["orchestration"]["analysis"]["result"]["result"]["annual_energy_kwh"] == 48000
    replay = client.post("/panel/api/chat", headers=headers, json=payload)
    assert replay.status_code == 200 and replay.json() == result.json()
    with sqlite3.connect(root/"panel.sqlite3") as connection:
        assert connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0] == 1
