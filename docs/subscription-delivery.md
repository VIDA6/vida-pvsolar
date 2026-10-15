# Durable subscriptions and MCP purchase guidance

Acceptance: authenticated users without an active subscription receive an MCP
tool result with Persian purchase/renewal guidance. Paid handlers never execute
before authorization. Verified Whop identity links and browser-bound, single-use
PKCE transactions use PostgreSQL when DATABASE_URL is set, with no SQLite
fallback after a PostgreSQL error. Provider failures request retry, not payment.

The billing model is a subscription, not a credit wallet. Engineering catalogs,
bills, integrations and market storage continue to use their existing provider;
this change migrates billing identity/OAuth state only.

## Flow

1. OIDC authenticates the VIDA user.
2. A denied paid MCP request returns isError=true in a JSON-RPC result (HTTP 200),
   with purchase_url, renewal_url, and a short-lived account_link_url when ready.
3. The browser shows explicit account-link consent, consumes the handoff once,
   sets a Secure/HttpOnly/SameSite=Lax cookie and starts Whop OAuth with PKCE.
4. A successful provider code/userinfo exchange binds the verified Whop user to
   the original VIDA issuer/subject. Linking alone never grants access.
5. Each paid operation checks authoritative Whop product access. Revocation
   takes effect on the next check. Errors fail closed with retry guidance.
6. Signed v1 membership webhooks are recorded and reconciled with Whop. The
   configured product's authoritative company is used if company ID is unset.

## Configuration and verification

- DATABASE_URL uses the dedicated billing runtime role and sslmode=require.
- VIDA_WHOP_API_KEY (or WHOP_API_KEY), VIDA_WHOP_PRODUCT_ID,
  VIDA_WHOP_PLAN_ID and VIDA_WHOP_WEBHOOK_SECRET are existing deployment secrets.
- VIDA_WHOP_OAUTH_CLIENT_ID and VIDA_WHOP_OAUTH_REDIRECT_URI must match the Whop
  OAuth app; callback is https://vida-pvsolar.onrender.com/v1/auth/whop/callback.
- VIDA_WHOP_RECONCILE_ENABLED=true enables authoritative webhook reconciliation.
- /diagnostics/subscription reports client-side libpq TLS, SELECT 1, a rolled-back
  identity/OAuth write probe and authoritative product configuration readiness.
  It returns no API keys, passwords, tokens or user identities.
- GET /v1/auth/whop/status reports access to the authenticated user.

126 focused tests passed before the readiness/storage probe deployment, including
the actual MCP HTTP guard, free→linked→paid→revoked provider simulation, signed
webhook verification, tampering, cookie/PKCE, handoff replay and TLS reporting.
This is not a real card payment or a live end-user OAuth acceptance test. Those
require a real authorized test user's browser session/provider checkout.

Source references: app/auth.py, app/security.py, app/whop_oauth_api.py,
app/services/whop_postgres.py and tests/test_subscription_journey.py.
