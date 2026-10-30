# VIDA AI Deployment Guide (no production deploy from this branch)

This branch prepares the integrated stack. Do **not** deploy to the production Render service without an explicit approval.

## Local run

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
export VIDA_ENVIRONMENT=development
export VIDA_PANEL_SECRET=change-me
export VIDA_PANEL_DEV_OUTBOX=true
export VIDA_PANEL_ADMIN_EMAILS=owner@example.com
# Optional LLM — leave unset to use deterministic orchestrator
# export VIDA_AI_LLM_PROVIDER=openai
# export VIDA_AI_LLM_API_KEY=...
python -m app.run
```

Open:

- Corrected UI: `http://127.0.0.1:8080/vida-ui`
- Legacy panel: `http://127.0.0.1:8080/panel`
- Health: `http://127.0.0.1:8080/health`
- MCP: `http://127.0.0.1:8080/mcp`

OTP codes in development are written under the panel outbox directory when `VIDA_PANEL_DEV_OUTBOX=true`.

## Database safety

Before any production migration:

1. Inspect `VIDA_PANEL_DB_PATH` / Postgres target.
2. Take a filesystem or managed snapshot backup.
3. Apply only additive migrations in `app/panel/db.py` (`price_usd`, `messages.meta_json`).
4. Do not DROP tables or reset databases.

A local backup helper is documented in `scripts/backup_panel_db.py`.

## DNS / domain

`vida-ai.solarsanj.ir` should CNAME to the Render service. On that host, root and SPA routes serve the corrected UI. Other hosts keep commerce `/pricing` and MCP root mount behavior.

## Payments

Keep `VIDA_PANEL_PAYMENT_MODE=disabled` until merchant credentials are confirmed. Checkout in the corrected UI remains informational.

## Verification

```bash
.venv/bin/pytest -q tests/test_vida_panel.py tests/test_vida_ai_fullstack_integration.py
.venv/bin/python -c "from app.main import app; print('app-ok', app.title)"
```
