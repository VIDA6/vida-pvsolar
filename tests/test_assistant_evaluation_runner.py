import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("assistant_runner", Path(__file__).resolve().parents[1]/"scripts/evaluate_assistant.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def test_usage_unknown_is_not_zero_and_boolean_counts_are_rejected():
    assert runner.usage_of({"usage": {"input_tokens": True}}) == {
        "input_tokens": None, "output_tokens": None, "cached_input_tokens": None}
    assert runner.usage_of({"usage": []})["input_tokens"] is None
    assert runner.usage_of({"usage": {"prompt_tokens": 100, "completion_tokens": 20,
        "prompt_tokens_details": {"cached_tokens": 10}}})["cached_input_tokens"] == 10


def test_cost_requires_reported_counts_and_dated_matching_prices():
    pricing = {"model": "test", "currency": "USD", "source": "operator-provided-test-fixture",
               "as_of": "2026-11-06", "input_per_million": 2, "cached_input_per_million": 1, "output_per_million": 8}
    calls = [{"usage": {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 10}}]
    assert runner.token_cost(calls, pricing, "test")["amount"] == pytest.approx(.00026)
    assert runner.token_cost(calls, pricing, "another-model") is None
    assert runner.token_cost([{"usage": None}], pricing, "test") is None
    assert runner.token_cost(calls, None, "test") is None


def test_compare_rejects_different_fixtures_or_model_and_does_not_score_fluency():
    base = {"fixture_sha256": "fixture", "model": "test", "mode": "live", "revision": "before"}
    assert "pending" in runner.compare(base, {**base, "revision": "after"})["human_quality"]
    with pytest.raises(ValueError):
        runner.compare(base, {**base, "model": "other"})


def test_live_evaluation_without_credentials_is_blocked_not_a_pass(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    monkeypatch.delenv("VIDA_AI_LLM_API_KEY", raising=False)
    args = SimpleNamespace(fixtures=str(Path(__file__).resolve().parents[1]/"evals/assistant_fa_v1.json"),
                           revision="test", mode="live")
    result = runner.evaluate(args)
    assert result["status"] == "blocked" and result["summary"]["provider_calls"] == 0
    assert result["summary"]["cost"] is None and result["human_review"] == "pending"
