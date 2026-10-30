# VIDA AI Architecture (Full-Stack Integration)

## Surfaces

| Surface | Path | Role |
|---|---|---|
| Corrected SPA | `/vida-ui`, `/login`, `/chat`, … and root on `vida-ai.solarsanj.ir` | Public product UI |
| Legacy panel | `/panel`, `/panel/app` | Existing admin/product SPA (preserved) |
| Panel APIs | `/panel/api/*` | Auth, chat, tools, subscriptions |
| Engineering REST | `/v1/*` | Deterministic engineering HTTP API |
| MCP | `/mcp` | ChatGPT / plugin tool contract |
| Commerce pricing | `/pricing` (non-panel hosts) | Existing Whop catalog (includes legacy SKUs) |

## Chat pipeline

```
User → Corrected Chat UI
    → POST /panel/api/chat (session cookie + CSRF + X-VIDA-Panel)
    → AI Orchestrator (LLM optional)
    → Tool Registry metadata
    → Subscription / quota gate
    → Existing panel engineering runners
    → Interpreted tables / charts / message history
```

## Tool Registry

`app/panel/tool_registry.py` publishes connected tools only:

- system_sizing
- string_sizing
- bess_sizing
- yield_estimate
- financial_model
- cable_calculation

Each entry includes tool id/name, description, input/output schema, auth requirements, subscription requirements, and `LIVE` execution status. Engines are not rewritten.

## Auth

Existing panel email OTP remains authoritative:

1. Enter email
2. Continue → request OTP
3. OTP fields appear only after email stage
4. Verify → HttpOnly session cookie + CSRF token

No parallel auth store is introduced.

## Subscriptions

Plan keys remain `monthly` / `annual` / `lifetime`.
UI amounts: **$9.99 / $99 / $299**.
No 7-day trial offer in the corrected UI.
Legacy `$79` one-time commerce SKU is not shown in the corrected UI and is not deleted from commerce/Whop records.

## LLM configuration

Environment only:

- `VIDA_AI_LLM_PROVIDER` = `none` | `openai` | `openai_compatible`
- `VIDA_AI_LLM_API_KEY`
- `VIDA_AI_LLM_BASE_URL`
- `VIDA_AI_LLM_MODEL`

If provider/key is absent, deterministic routing + clarifying questions remain active. Keys are never guessed or returned by APIs.
