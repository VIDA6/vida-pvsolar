# VIDA AI Full-Stack Integration Plan

Status: active implementation on `feature/vida-ai-fullstack-integration`.
Rule: upgrade the existing platform; do not replace or delete production surfaces without review.

## Current architecture (discovered)

| Layer | Location | Notes |
|---|---|---|
| FastAPI app | `app/main.py` | REST `/v1/*`, health, capabilities; mounts MCP last at `/` |
| MCP tools | `app/mcp_server.py` | Large `@mcp.tool()` surface; live host requires auth token |
| VIDA AI panel | `app/panel/*` | Independent product surface at `/panel` + `/panel/api/*` |
| Panel auth | email OTP + optional Google | HttpOnly session cookie + CSRF; header `X-VIDA-Panel: 1` |
| Panel DB | SQLite `VIDA_PANEL_DB_PATH` | users, sessions, email_codes, plans, subscriptions, conversations, analyses |
| Panel engineering | `app/panel/engineering.py` | 6 live tools calling deterministic engines (not rewritten) |
| Chat today | `records.reply_without_tool` | Returns `NO_LANGUAGE_MODEL` when no tool is selected |
| Plans today | monthly / annual / lifetime | Seeded as €9.99 / €99 / €299; amounts match new USD list |
| Commerce page | `app/commerce_pricing.html` | Separate Whop surface with $79 one-time + 7-day trial copy — **not** the new UI |
| New UI ZIP | `frontend/vida-ui/` | Static SPA: 3D scene, pricing, auth, dashboard/chat demos |

Live probe (`https://vida-pvsolar.onrender.com`): `/health` OK; `/panel/api/status` OK with six engineering tools; payments disabled; MCP initialize requires auth.

## Structure gap

- New UI is a root-relative SPA (`/`, `/pricing`, `/login`, …) with demo auth (`123456`) and demo chat.
- Existing panel is a separate SPA under `/panel` with real APIs but older visuals.
- MCP remains the ChatGPT/plugin contract and must stay mounted.
- No LLM provider/env is configured today; API keys must not be guessed.

## Integration strategy

1. **Preserve** `app/panel/static` (legacy panel), MCP, `/v1/*`, commerce/Whop, payment history, and DB rows.
2. **Add** corrected UI under `frontend/vida-ui/` and serve it as the public VIDA AI site on `vida-ai.solarsanj.ir` (root SPA routes + assets).
3. **Keep** legacy panel at `/panel` and `/panel/app` for rollback and admin workflows already covered by tests.
4. **Wire** UI auth to `/panel/api/auth/email/request|verify` (email → OTP → session cookie).
5. **Add** Tool Registry + AI Orchestrator server-side; chat goes through authenticated panel APIs only.
6. **Subscriptions**: keep three plan keys; expose USD display for the new UI without deleting EUR/IRR columns or payment ids. No live payment activation.
7. **Database**: additive migrations only (backup first). No DROP/reset.
8. **LLM**: configurable provider interface (`VIDA_AI_LLM_*`). Without a key, use deterministic routing + clarifying questions + real tool execution when inputs are complete.

## Target chat flow

`User → VIDA Chat UI → /panel/api/chat → AI Orchestrator → Tool Registry → existing engineering engines → interpreted result (tables/charts)`

## Non-goals for this branch

- No Render production deploy
- No PR merge
- No destructive DB migration
- No parallel auth system
- No 7-day trial messaging in the new UI
- No display of the $79 one-time commerce plan in the new UI
