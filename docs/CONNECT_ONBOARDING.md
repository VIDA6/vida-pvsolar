# VIDA Connect onboarding

Status: implemented and tested offline; not activated or tested against production
Auth0, Whop or Render. This is an optional Auth0 Post Login redirect Action, not
a replacement OAuth authorization server. Existing MCP issuer, resource URL,
client registration, PKCE, token verification and ChatGPT redirect URI stay under
their existing Auth0 configuration.

## Flow and acceptance criteria

1. ChatGPT starts its normal Auth0 authorization request. The targeted Post Login
   Action sends a 60-second signed identity proof to `/connect/start`. Auth0 adds
   its own opaque continuation state; do not substitute ChatGPT's OAuth state.
2. VIDA validates the signature, issuer, audience, purpose, subject and expiration,
   then saves a 30-minute signed Secure/HttpOnly/SameSite=Lax host-only cookie.
   It redirects to `https://vida-energy-expert.whop.site` without identity or state
   in the storefront URL. This cookie is not an access token or entitlement.
3. The storefront's **I purchased; continue connection** button opens
   `https://vida-pvsolar.onrender.com/connect/continue` in the same browser.
   Existing subscribers may use this button without buying again. Public fixed
   checkout links can keep their existing plugin-page return destination; after
   buying the user must use this continue button or return to the original tab.
4. Explicit confirmation with same-origin POST and CSRF token starts Whop PKCE.
   `/connect/whop/callback` exchanges the code, reads Whop userinfo and persists a
   one-to-one link to the signed Auth0 subject. Its state must match a one-time
   transaction and secure browser cookie, and its subject must match onboarding.
5. The existing premium gate checks live access for the configured Expert product
   with the server's company API key. Inactive access returns purchase/retry UI;
   outages return retry UI with no request to pay again. No query parameter,
   payment-success URL, storefront metadata or webhook status alone grants access.
6. On verified access, VIDA renders a POST form to the fixed Auth0 `/continue`
   endpoint with a 60-second signed proof containing the original Action state.
   The user clicks **Complete connection to ChatGPT**. Auth0 validates the proof,
   state and same user, then finishes its original ChatGPT OAuth transaction.
   The plugin listing URL is not an OAuth callback.

## Deployment order

Deploy backend with `VIDA_CONNECT_ENABLED=false` first. Register the new Whop
callback, configure secrets and storefront continuation, then test a dedicated
Auth0 client before binding the Action to the production client. Finally enable
the backend feature and attach the deployed Action in Auth0's Login flow.

Auth0 Action file: `deploy/auth0/vida-connect-action.js`. Add these Action secrets:

| Name | Value |
| --- | --- |
| `VIDA_CHATGPT_CLIENT_ID` | Existing Auth0 OAuth client ID used by ChatGPT; not Whop app ID |
| `VIDA_CONNECT_ACTION_SECRET` | Random secret of at least 32 characters, shared only with VIDA backend |

Render settings (names reflect the actual backend, not generic `WHOP_*` aliases):

| Name | Value |
| --- | --- |
| `VIDA_CONNECT_ENABLED` | `true` after coordinated setup |
| `VIDA_CONNECT_ACTION_SECRET` | Same secure value as the Action |
| `VIDA_OIDC_ISSUER` | Existing Auth0 issuer; retain current setting |
| `VIDA_WHOP_OAUTH_CLIENT_ID` | `app_YjVVYWVL4e8pW0` |
| `VIDA_WHOP_OAUTH_SCOPES` | Existing linking flows may use this; Connect explicitly requests `openid profile email` |
| `VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD` | `client_secret_post` for the supplied confidential-app contract; verify in live test |
| `VIDA_WHOP_OAUTH_CLIENT_SECRET` | Whop confidential app secret from Developer dashboard; required by Connect |
| `VIDA_WHOP_PRODUCT_ID` | `prod_XmqLVW2UqjUuL` |
| `VIDA_WHOP_COMPANY_ID` | `biz_11lExgLDVNfMIf` |
| `VIDA_WHOP_API_KEY` | Company key permitted to check Expert access; never commit it |
| `VIDA_WHOP_WEBHOOK_SECRET` | Existing signed-webhook secret; do not use only `WHOP_WEBHOOK_SECRET` |
| `DATABASE_URL` | Existing durable shared PostgreSQL connection; retain TLS settings |

In production use shared PostgreSQL. Without `DATABASE_URL`, the existing
`VIDA_WHOP_OAUTH_STATE_DB_PATH` and `VIDA_WHOP_DB_PATH` SQLite paths are required;
those are for local/single-instance testing, not ephemeral Render storage.
Keep the existing `VIDA_WHOP_OAUTH_REDIRECT_URI` unchanged for old account-link
flows. Add this extra exact Whop redirect URI:

`https://vida-pvsolar.onrender.com/connect/whop/callback`

The submitted Expert plan IDs are monthly `plan_3zh51NvmKQeXy`, annual
`plan_CO2Ast0kuW43P`, and one-time `plan_L2EdG7jPn3n3C`. Live access is checked at
the Expert product level, covering all three; Assessment is a separate product.
No paid-through period or membership is fabricated from plan labels.

Webhook mapping and dashboard webhook creation are outside this change. The
existing handler keeps signature verification and reconciliation settings.
This flow deliberately uses the authoritative product-access API at completion
and retains the existing MCP per-operation premium check after login.

## Verification

`python -m pytest -q tests/test_connect_onboarding.py tests/test_whop_oauth_client_auth.py`

`node --test tests/test_connect_action.cjs`

Tests cover valid state-bound completion, expired/forged/wrong-purpose tokens,
CSRF, cross-origin confirmation, wrong subject, Whop callback replay, inactive
access, access-provider outage, confidential-client options, refresh and other
Auth0 clients. Provider APIs are mocked; there is no real purchase test or full
application-suite result. Test Python packages include FastAPI 0.118.0 and
PyJWT 2.15.1; no production dependency is added.

Before enabling production, perform a real login with an existing subscriber,
an unpaid account, each Expert plan and an Assessment-only account. Verify
revoked/expired access, replay rejection and final ChatGPT tool invocation.
Configure access logs/proxies to redact query parameters for `/connect/start`
and OAuth callback routes; never log session tokens, codes, cookies or secrets.
If a transaction expires, restart Connect; do not request another payment.

Rollback: detach the new Auth0 Action and set `VIDA_CONNECT_ENABLED=false`.
Existing standalone account-link endpoints remain available.

Whop-side update supplied by the user: the continuation button and both callbacks
are configured. Separate Connect checkout links return to `/connect/continue`:
monthly `ch_ZbwXeDqsLJ5FuqS`, annual `ch_vh8ijC9lK5VpMoK`, one-time
`ch_QHTZzhbssCzX0lH`. Backend onboarding pages use only these links. Public
subscription guidance retains the original three public checkout links.
The user reports the OAuth app is confidential; Connect therefore refuses to
start without a configured confidential token method and client secret. The
shared legacy client still supports `none` for existing public PKCE use cases.

## References

- https://auth0.com/docs/customize/actions/redirect-with-actions
- https://docs.whop.com/developer/guides/oauth
- https://developers.openai.com/plugins/build/auth
