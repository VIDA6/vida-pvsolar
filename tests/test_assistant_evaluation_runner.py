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
    base = {"fixture_sha256": "fixture", "model": "test", "mode": "live", "revision": "before",
            "budget": {"max_calls": 16, "max_seconds": 180}}
    assert "pending" in runner.compare(base, {**base, "revision": "after"})["human_quality"]
    with pytest.raises(ValueError):
        runner.compare(base, {**base, "model": "other"})
    with pytest.raises(ValueError):
        runner.compare(base, {**base, "budget": {"max_calls": 2, "max_seconds": 180}})


def test_live_evaluation_without_credentials_is_blocked_not_a_pass(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "none")
    monkeypatch.delenv("VIDA_AI_LLM_API_KEY", raising=False)
    args = SimpleNamespace(fixtures=str(Path(__file__).resolve().parents[1]/"evals/assistant_fa_v1.json"),
                           revision="test", mode="live", max_calls=16, max_seconds=180)
    result = runner.evaluate(args)
    assert result["status"] == "blocked" and result["summary"]["provider_calls"] == 0
    assert result["summary"]["cost"] is None and result["human_review"] == "pending"


@pytest.mark.parametrize("failure", ["file", "first_turn"])
def test_failed_file_or_setup_turn_fails_real_local_evaluation(monkeypatch, tmp_path, failure):
    import json
    from types import SimpleNamespace
    import httpx
    import fastapi.testclient
    from contextlib import asynccontextmanager
    from app.main import app
    @asynccontextmanager
    async def panel_only_lifespan(_):
        yield
    # Each standalone runner normally owns a fresh process. These two API
    # regressions share a process, so don't restart the unrelated MCP manager.
    monkeypatch.setattr(app.router, "lifespan_context", panel_only_lifespan)
    original = fastapi.testclient.TestClient
    for key in ("VIDA_PANEL_DB_PATH", "VIDA_PANEL_SECRET", "VIDA_PANEL_DEV_OUTBOX", "VIDA_PANEL_OUTBOX_DIR",
                "VIDA_ENVIRONMENT", "VIDA_PANEL_ADMIN_EMAILS", "VIDA_AI_LLM_PROVIDER", "VIDA_AI_WEB_SEARCH"):
        monkeypatch.setenv(key, "development" if key == "VIDA_ENVIRONMENT" else "")
    monkeypatch.delenv("RENDER", raising=False)
    class Client:
        def __init__(self, app):
            self.client = original(app)
            self.turn = 0
        def __enter__(self):
            self.client.__enter__()
            return self
        def __exit__(self, *args):
            return self.client.__exit__(*args)
        def post(self, url, **kwargs):
            if url == "/panel/api/files" and failure == "file":
                return httpx.Response(503, json={"error": "upload_failed"})
            if url == "/panel/api/chat":
                self.turn += 1
                if failure == "first_turn" and self.turn == 1:
                    return httpx.Response(503, json={"error": "setup_failed"})
            return self.client.post(url, **kwargs)
    monkeypatch.setattr(fastapi.testclient, "TestClient", Client)
    case = {"id": "regression", "turns": ["هدف: بار ضروری", "مفهوم انرژی چیست؟"], "modes": ["conversation"]}
    if failure == "file":
        case["csv"] = "value,unit\n580,W\n"
    fixture = tmp_path/"fixture.json"
    fixture.write_text(json.dumps({"rubric": [], "cases": [case]}))
    result = runner.evaluate(SimpleNamespace(fixtures=str(fixture), revision="test", mode="offline",
                                            max_calls=16, max_seconds=180, pricing=None))
    assert result["summary"]["contract_fail"] == 1
