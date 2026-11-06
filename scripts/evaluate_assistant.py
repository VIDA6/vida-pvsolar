"""Isolated website API evaluation. Synthetic fixtures only; never production DB.

Run once per checkout with identical fixtures/settings, then compare JSON files.
Live mode requires existing authorized environment credentials, never guesses one.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def usage_of(body):
    usage = body.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    details = usage.get("input_tokens_details", usage.get("prompt_tokens_details"))
    details = details if isinstance(details, dict) else {}
    def integer(value):
        return value if type(value) is int and value >= 0 else None
    return {"input_tokens": integer(usage.get("input_tokens", usage.get("prompt_tokens"))),
            "output_tokens": integer(usage.get("output_tokens", usage.get("completion_tokens"))),
            "cached_input_tokens": integer(details.get("cached_tokens"))}


def token_cost(calls, pricing, model):
    if (not pricing or pricing.get("model") != model or not pricing.get("as_of")
            or not pricing.get("source") or not pricing.get("currency")):
        return None
    rates = [pricing.get(k) for k in ("input_per_million", "cached_input_per_million", "output_per_million")]
    if any(type(rate) not in (float, int) or not 0 <= rate < 1000000 for rate in rates):
        return None
    total = 0
    for call in calls:
        usage = call.get("usage") or {}
        values = [usage.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens")]
        if any(type(value) is not int for value in values) or values[1] > values[0]:
            return None
        total += ((values[0]-values[1])*rates[0] + values[1]*rates[1] + values[2]*rates[2])/1000000
    return {"amount": total, "currency": pricing.get("currency"), "as_of": pricing["as_of"],
            "source": pricing["source"], "scope": "model-token estimate; excludes web/tool/service fees"}


def compare(before, after):
    keys = ("fixture_sha256", "mode", "model", "reasoning_effort", "web_enabled", "budget")
    if not before.get("budget") or not after.get("budget"):
        raise ValueError("Comparison requires recorded matching call/time budgets")
    if any(before.get(key) != after.get(key) for key in keys):
        raise ValueError("Comparison requires identical fixtures, mode and model/web settings")
    return {"before_revision": before["revision"], "after_revision": after["revision"],
            "before": before.get("summary"), "after": after.get("summary"),
            "human_quality": "pending independent review; no automatic fluency score"}


def evaluate(args):
    from app.panel import llm_provider, web_sources
    fixture_bytes = Path(args.fixtures).read_bytes()
    fixture = json.loads(fixture_bytes)
    config = llm_provider.load_llm_config()
    report = {"revision": args.revision, "mode": args.mode, "fixture_sha256": hashlib.sha256(fixture_bytes).hexdigest(),
              "model": config.model if args.mode == "live" else None,
              "reasoning_effort": llm_provider.reasoning_effort(), "web_enabled": bool(web_sources.status().get("enabled")),
              "budget": {"max_calls": args.max_calls, "max_seconds": args.max_seconds},
              "rubric": fixture["rubric"], "human_review": "pending", "cases": []}
    if args.mode == "live" and not config.enabled:
        return {**report, "status": "blocked", "blocker": "Authorized live provider/key is not configured",
                "summary": {"provider_calls": 0, "cost": None}}
    if os.getenv("RENDER") or os.getenv("VIDA_ENVIRONMENT", "").lower() == "production":
        raise ValueError("Refusing to run evaluation in a production environment")
    if args.mode == "offline":
        os.environ["VIDA_AI_LLM_PROVIDER"] = "none"
        os.environ["VIDA_AI_WEB_SEARCH"] = "none"
        report["web_enabled"] = False
    pricing = json.loads(Path(args.pricing).read_text()) if args.pricing else None
    calls = []
    deadline = time.monotonic() + args.max_seconds
    original_post = llm_provider._post
    def observed_post(config, url, payload):
        from app.panel.errors import PanelError
        if len(calls) >= args.max_calls or time.monotonic() >= deadline:
            raise PanelError(429, "EVAL_BUDGET", "بودجهٔ اجرای ارزیابی تمام شد.")
        item = {"usage": None, "status": "failed"}
        calls.append(item)
        started = time.monotonic()
        try:
            response = original_post(config, url, payload)
            item.update(usage=usage_of(response.json()), status="received")
            return response
        finally:
            item["elapsed_ms"] = round((time.monotonic()-started)*1000, 2)
    with tempfile.TemporaryDirectory(prefix="vida-eval-") as directory:
        root = Path(directory)
        for key, value in {"VIDA_PANEL_DB_PATH": str(root/"panel.sqlite3"), "VIDA_PANEL_SECRET": secrets.token_hex(24),
            "VIDA_PANEL_DEV_OUTBOX": "true", "VIDA_PANEL_OUTBOX_DIR": str(root/"outbox"),
            "VIDA_ENVIRONMENT": "development", "VIDA_PANEL_ADMIN_EMAILS": "evaluation@example.com"}.items():
            os.environ[key] = value
        from fastapi.testclient import TestClient
        from app.main import app
        from app.panel.db import reset_ready_cache, transaction, iso
        from app.panel.security import new_token
        reset_ready_cache()
        llm_provider._post = observed_post
        try:
            with TestClient(app) as client:
                headers = {"X-VIDA-Panel": "1"}
                response = client.post("/panel/api/auth/email/request", headers=headers, json={"email": "evaluation@example.com"})
                if response.status_code != 202:
                    raise RuntimeError("Isolated evaluation login request failed")
                code = (root/"outbox/evaluation@example.com.txt").read_text().strip()
                login = client.post("/panel/api/auth/email/verify", headers=headers,
                                    json={"email": "evaluation@example.com", "code": code})
                if login.status_code != 200:
                    raise RuntimeError("Isolated evaluation login failed")
                headers["X-CSRF-Token"] = login.json()["csrf_token"]
                for case in fixture["cases"]:
                    result = {"id": case["id"], "turns": [], "human_scores": {key: None for key in fixture["rubric"]}}
                    report["cases"].append(result)
                    if case.get("requires_web") and not report["web_enabled"]:
                        result["status"] = "blocked_web_disabled"
                        continue
                    if time.monotonic() >= deadline:
                        result["status"] = "blocked_budget"
                        continue
                    conversation = client.post("/panel/api/conversations", headers=headers,
                                               json={"title": case["id"]}).json()["id"]
                    file_id = None
                    if case.get("csv"):
                        upload = client.post("/panel/api/files", headers=headers,
                            files={"file": ("synthetic-panel.csv", case["csv"].encode(), "text/csv")})
                        if upload.status_code != 200:
                            result["status"] = "file_failed"
                            continue
                        file_id = upload.json()["id"]
                        result["file_status"] = upload.json().get("status")
                    for index, text in enumerate(case["turns"]):
                        start_calls = len(calls)
                        started = time.monotonic()
                        payload = {"conversation_id": conversation, "content": text, "language": "fa",
                                   "client_turn_id": f"eval-{case['id']}-{index:03}"}
                        if case.get("tool"):
                            payload["tool"] = case["tool"]
                        if file_id:
                            payload["file_id"] = file_id
                        response = client.post("/panel/api/chat", headers=headers, json=payload)
                        body = response.json()
                        decision = body.get("orchestration") or {}
                        result["turns"].append({"question": text, "answer": decision.get("assistant_message"),
                            "http_status": response.status_code, "mode": decision.get("mode"),
                            "elapsed_ms": round((time.monotonic()-started)*1000, 2), "calls": calls[start_calls:],
                            "tool": decision.get("tool_id"), "sources": decision.get("web_sources") or decision.get("sources") or [],
                            "question_marks": str(decision.get("assistant_message") or "").count("؟")})
                        if index == 0 and case.get("padding_pairs"):
                            with transaction() as connection:
                                user = connection.execute("SELECT user_id FROM conversations WHERE id=?", (conversation,)).fetchone()[0]
                                for _ in range(case["padding_pairs"]):
                                    for role in ("user", "assistant"):
                                        meta = {"context_project_id": None, "mode": "conversation"}
                                        connection.execute("INSERT INTO messages(id,conversation_id,user_id,role,content,meta_json,created_at) VALUES(?,?,?,?,?,?,?)",
                                            (new_token(), conversation, user, role, "گفتگوی آموزشی غیرمحرمانه", json.dumps(meta), iso()))
                    final = result["turns"][-1]
                    success = all(turn["http_status"] == 200 for turn in result["turns"]) and final["mode"] in case["modes"]
                    if case.get("requires_source"):
                        success = success and bool(final["sources"])
                    if "annual_energy_kwh" in case:
                        value = (((decision.get("analysis") or {}).get("result") or {}).get("result") or {}).get("annual_energy_kwh")
                        success = success and value == case["annual_energy_kwh"]
                    result["status"] = "contract_pass" if success else "contract_fail"
        finally:
            llm_provider._post = original_post
            reset_ready_cache()
    report["status"] = ("incomplete" if any(case.get("status") == "blocked_budget" for case in report["cases"])
                        else "completed")
    report["summary"] = {"contract_pass": sum(x["status"] == "contract_pass" for x in report["cases"]),
        "contract_fail": sum(x["status"] in {"contract_fail", "file_failed"} for x in report["cases"]), "provider_calls": len(calls),
        "blocked_cases": sum(x["status"].startswith("blocked") for x in report["cases"]),
        "provider_elapsed_ms": round(sum(x["elapsed_ms"] for x in calls), 2),
        "cost": token_cost(calls, pricing, report["model"])}
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["live", "offline"], default="live")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--fixtures", default=str(Path(__file__).resolve().parents[1]/"evals/assistant_fa_v1.json"))
    parser.add_argument("--output", required=True)
    parser.add_argument("--pricing")
    parser.add_argument("--max-calls", type=int, choices=range(1, 61), default=16)
    parser.add_argument("--max-seconds", type=int, choices=range(1, 601), default=180)
    parser.add_argument("--compare", nargs=2)
    args = parser.parse_args()
    result = compare(*(json.loads(Path(path).read_text()) for path in args.compare)) if args.compare else evaluate(args)
    with Path(args.output).open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    print(json.dumps({"status": result.get("status"), "summary": result.get("summary")}, ensure_ascii=False))
    if result.get("status") in {"blocked", "incomplete"}:
        return 2
    return 1 if (result.get("summary") or {}).get("contract_fail") else 0


if __name__ == "__main__":
    sys.exit(main())
