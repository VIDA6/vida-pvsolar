# VIDA AI — Transfer / integration notes

This folder is the corrected VIDA AI SPA integrated into `VIDA6/vida-pvsolar`.

## Hosting

- Prefer `/vida-ui` on any host.
- On `vida-ai.solarsanj.ir`, root SPA routes (`/`, `/pricing`, `/login`, …) are served by middleware.
- On other hosts, `/pricing` remains the existing Whop commerce page; corrected pricing is `/vida-ui/pricing`.
- Legacy panel remains at `/panel`.
- API routes under `/panel/api/*` are authoritative.

## Auth

Use `auth-api.js` → `/panel/api/auth/email/request|verify`.
OTP UI appears only after email submit. Session cookie is HttpOnly; CSRF is required for mutations.

## Chat

Use `chat-api.js` → `POST /panel/api/chat`.
Server orchestrator routes to the Tool Registry and existing engineering engines.
LLM keys are server-only (`VIDA_AI_LLM_*`).

## Plans

Source of truth for UI copy: `plans.js` ($9.99 / $99 / $299).
No 7-day trial messaging. No $79 one-time SKU in this UI.
Server entitlements remain in `plan_settings` / subscriptions.
