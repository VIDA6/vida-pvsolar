"""Regression evidence from PR 63 review; no live provider calls."""
import pytest
from app.panel import ai_orchestrator as assistant


@pytest.mark.parametrize("tool,field,text,value", [
    ("financial_model", "annual_generation_kwh", "تولید سالانه ۳۰ kWh", 30),
    ("string_sizing", "module.power_w", "توان پنل ۴۰۰ W", 400),
])
def test_other_tools_unit_aliases_do_not_remove_valid_fields(tool, field, text, value):
    assert assistant._filter_model_inputs(tool, {field: value}, text, {}) == {field: value}


@pytest.mark.parametrize("text", [
    "No, this is a different battery setup: 30 kWh",
    "نه، یک باتری جدید با انرژی ۳۰ کیلووات‌ساعت طراحی کن",
    "نه، سیستم متفاوت با انرژی ۳۰ کیلووات‌ساعت می‌خواهم",
    "نه، ۳۰",  # A number without a field does not identify a completed-run correction.
])
def test_new_setup_or_unidentified_correction_does_not_inherit_old_assumptions(text):
    history = [{"role": "assistant", "meta": {"mode": "engineering_result", "tool_id": "bess_sizing",
        "collected_inputs": {"required_energy_kwh": 20, "usable_dod": .6, "discharge_efficiency": .9}}}]
    assert assistant._revision_inputs(history, text, "bess_sizing") == {}


def test_known_unit_still_cannot_be_assigned_to_wrong_field():
    assert assistant._filter_model_inputs("yield_estimate", {"installed_dc_kwp": 3}, "۳ ساعت", {}) == {}


@pytest.mark.parametrize("text", ["installed_dc_kwp: 30; installed_dc_kwp: 40",
                                  "ظرفیت ۳۰ کیلووات‌پیک یا ۴۰ کیلووات‌پیک است"])
def test_repeated_conflicting_values_are_not_silently_chosen(monkeypatch, text):
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    result = assistant.orchestrate(message=text, preferred_tool="yield_estimate", execute=False, language_hint="fa")
    assert result["needs_clarification"] and result["analysis"] is None
    assert result["missing_parameters"] == ["installed_dc_kwp"]
    assert "installed_dc_kwp" not in result["collected_inputs"]
    assert "installed_dc_kwp" not in result["assistant_message"]


def test_repeating_same_value_and_distinct_units_is_not_a_conflict():
    assert assistant._conflicting_statements("yield_estimate", "installed_dc_kwp: 30; installed_dc_kwp: ۳۰") == []
    assert assistant._conflicting_statements("bess_sizing", "۳۰ کیلووات‌ساعت و ۳ ساعت") == []
