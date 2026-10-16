# Public post-checkout continuation

`GET /connect/continue` starts confidential Whop OAuth with PKCE, nonce and
server-side one-use state when no Auth0 Action session is present. It ignores
payment/status query parameters. It does not require VIDA_CONNECT_ENABLED or
VIDA_CONNECT_ACTION_SECRET; those settings remain specific to the optional
Auth0 Action flow described in CONNECT_ONBOARDING.md.

Use the existing VIDA_WHOP_OAUTH_CLIENT_ID app_YjVVYWVL4e8pW0, its secret,
VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD=client_secret_post, and durable DATABASE_URL
(or local-only VIDA_WHOP_OAUTH_STATE_DB_PATH). The dedicated redirect URI is
https://vida-pvsolar.onrender.com/connect/whop/callback. Keep the existing
VIDA_WHOP_OAUTH_REDIRECT_URI unchanged.

The public callback verifies userinfo and Expert product access via the company
API key. A normal checkout visitor has no verified ChatGPT/Auth0 subject; the
success page therefore directs them to the existing authenticated account-link
flow. A server-issued one-use handoff ticket can bind the flow to a verified
VIDA subject and return to the plugin. Never derive a subject from browser
payment, status, email or user_id parameters.

In PostgreSQL mode the verified webhook boundary records Expert active/trialing
and inactive/refund product events in the durable inbox. Assessment events are
ignored. Re-delivery does not advance the event's processing timestamp. An
Expert deactivation/refund denies premium until a later active event. Active
events never bypass the verified account link and live Whop product-access API.
Missing membership/product fields retain the existing API reconciliation path.
The handler reports access_authority=whop_product_api rather than claiming that
a webhook alone linked a ChatGPT identity. Unsigned payloads remain HTTP 400.

GET /v1/plugin/context now requires premium in production, using the same gate
as paid MCP operations. Public discovery tools keep their existing free policy.

Local verification uses mocked provider APIs; it does not demonstrate a real
purchase, production database write, or complete ChatGPT OAuth transaction.
