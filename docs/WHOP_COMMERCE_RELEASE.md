# VIDA Whop commerce: release gate and operational record

Status: **DRAFT — NOT RELEASED OR ENABLED**. Based on main commit
`3842b362ee0c0bd821d1cb444d66082fa19f83b0`. Branch:
`feat/whop-three-plan-commerce`.

## Scope

Additive `vida_commerce` PostgreSQL schema; existing billing/engineering tables,
Auth0 settings, owner configuration and MCP URL are preserved. No Whop OAuth or
Whop Connect routes are added. Existing premium owner/allowlist bypass stays first.
The default feature flag is off. Free discovery and Auth0 authentication remain
independent of checkout. Existing MCP paid-tool denials supply a short-lived
billing-only handoff link when commerce is enabled; the frozen tool contract is
unchanged. The browser handoff never issues an application bearer token.

Plans (server defaults, independently overridable through Render environment):

| Key | ID | USD | Period | Trial | Environment |
| --- | --- | --- | --- | --- | --- |
| one_time | plan_V0QyqJg4uwHY9 | 79 | one payment | none | VIDA_WHOP_SINGLE_PLAN_ID |
| monthly | plan_sq5cKY5oz0NNZ | 9.99 | 30 days | 7 days | VIDA_WHOP_MONTHLY_PLAN_ID |
| annual | plan_ndfC5jqj1rIPk | 99 | 365 days | 7 days | VIDA_WHOP_ANNUAL_PLAN_ID |

The commercial meaning of a Whop 30/365-day period must be accepted explicitly;
do not silently change mismatching live billing periods or prices. Preflight also
rejects extra initial fees, adaptive FX prices, split payments or foreign accounts.

## Runtime behavior

- `GET /pricing`: responsive Persian pricing and account page.
- `POST /v1/commerce/session`: verified Auth0 principal only; returns billing link.
- `POST /v1/commerce/checkout`: verified Auth0 principal and server-selected plan.
- `GET /v1/commerce/status`: authoritative membership/payment lookup.
- `POST /v1/commerce/evaluations/{purchase_id}`: original engineering pipeline,
  one successful `REPORT_READY` evaluation per paid purchase.
- `GET /v1/commerce/reports/{report_id}`: same verified buyer only, JSON download.
- Existing `POST /v1/billing/whop/webhook`: existing raw Standard Webhooks signature
  verification precedes the new, opt-in handler.

Billing browser sessions expire after 15 minutes. The initial ticket expires after
10 minutes and is exchanged once; ticket travels in a URL fragment, is immediately
removed from browser history, and is never an application login. Cookies are Secure,
HttpOnly, SameSite=Strict, scoped to `/billing`. Mutations require the exact Render
origin. No emails, client owner flags, redirects or user-supplied plan prices grant
access. Metadata contains only an opaque server order ID. Whop user links are
unique and cannot be reassigned to another Auth0 issuer/subject.

Webhook delivery IDs and raw-body digests are committed atomically with grants.
A changed payload under an existing delivery ID conflicts; provider/storage errors
are retryable failures. Canonical objects are re-read after a transaction lock to
avoid stale event ordering. Membership validity and current period are rechecked
on each paid authorization; payment history is also read to detect refunds even
when membership remains active. Any refund/dispute revokes that checkout's access
conservatively; a new purchase requires a new checkout. Historical single-project
reports remain readable after refund, but no new evaluation can run.

A one-time purchase NEVER unlocks arbitrary advanced MCP tools. It authorizes only
the dedicated evaluation endpoint and the existing `engineering_pipeline_run` MCP
tool through the same durable quota transaction. That tool schema is unchanged. Repeating identical input returns the stored
result; different input after success returns a quota conflict. BLOCKED/incomplete
pipeline output does not consume the successful evaluation. The existing engineering
pipeline's evidence and data limitations remain; no report is invented.

## Production prerequisites (not yet satisfied)

Read-only live audit on 2026-10-27: Render `/health` returned OK at the pinned main
commit; production OIDC and MCP resource configuration were ready. Billing PostgreSQL
connectivity/TLS/query and rollback diagnostic passed. Whop API key, product/plan/company
and webhook configuration were reported absent. The general engineering persistence
still reported non-durable local SQLite; this change does not reset or migrate it.

Required Render-only secrets/settings (do not send secrets in chat or commit them):
`VIDA_WHOP_API_KEY`, `VIDA_WHOP_COMPANY_ID`, `VIDA_WHOP_WEBHOOK_SECRET`, existing
`DATABASE_URL`, existing `VIDA_OWNER_OIDC_ISSUER` and `VIDA_OWNER_OIDC_SUBJECT`.
Three plan environment variables above should be recorded explicitly. Leave
`VIDA_COMMERCE_ENABLED=false` until all release gates pass.

1. Review branch diff, complete CI including original full regression suite and
   frozen MCP contract checks. Legacy Whop Connect tests are not re-enabled.
2. With a controlled database migration role, apply
   `migrations/20261027_vida_commerce.sql` to the existing PostgreSQL database.
   It adds tables only; it contains no DROP/DELETE/TRUNCATE against application data.
   Runtime must have least-privilege CRUD on this schema, not a public client role.
3. Execute `python scripts/verify_vida_whop_catalog.py` inside Render's secret
   environment. Retain successful sanitized output as release evidence. It makes
   read-only API requests and does not modify plans. A fixture test is NOT live
   validation. Verify the actual checkout plan-id request and inherited metadata
   against the merchant account before accepting customer purchases.
4. Configure Whop signed membership/payment/refund events to the existing webhook
   URL. Confirm raw signature behavior with the actual merchant signing secret.
5. On an isolated staging service/database, test actual provider sandbox purchases,
   monthly/yearly trials, renewal, cancellation, expiry, refunds, delivery retry,
   replay/conflict and same-project quota. Never use fake completion URLs as proof.
6. Test an existing Auth0 buyer and owner, and the existing installed ChatGPT plugin
   end-to-end (discovery, OAuth login, free tool, paid denial, subscription tool).
   No Auth0 client/audience/callback or MCP URL changes are required.
7. Only then merge/deploy to the existing Render service and set the feature flag.
   Check `/health`, OIDC protected-resource discovery and real installed MCP calls.

Rollback: turn `VIDA_COMMERCE_ENABLED=false`; premium reverts to the original owner/
allowlist policy. Preserve the new tables and purchased reports. Do not reset DB,
Auth0, owner environment or MCP settings. Deploy rollback code only after checking
compatibility with any completed purchases.

## Validation record

Local: 52 tests passed (commerce policy/boundaries, existing real webhook HMAC tests,
existing owner/retired-Connect tests); 8 PostgreSQL transaction tests passed in isolated GitHub Actions PostgreSQL16
(run 40532109100, job 122287419084; total 60 tests passed). JavaScript syntax and new Python module compilation passed.
A separate GitHub Actions workflow runs those transaction tests against PostgreSQL16
without production credentials. Existing CI remains enabled; a focused commerce/OAuth/MCP check runs before the full suite.

Unverified: live Whop configuration; real financial transactions and trials;
production migration/activation; browser interaction with the real merchant;
Auth0 login/ChatGPT reinstall under a real user session; post-deployment health.
These are release blockers, not claimed successes.

## Provider references checked during implementation

- https://docs.whop.com/api-reference/beta/variants/retrieve-variant
- https://docs.whop.com/api-reference/checkout-configurations/create-checkout-configuration
- https://docs.whop.com/api-reference/memberships/retrieve-membership
- https://docs.whop.com/api-reference/payments/retrieve-payment
- https://docs.whop.com/api-reference/payments/list-payments
- https://docs.whop.com/developer/guides/webhooks

The documented v1 variants route retains `plan_` IDs. Membership/payment and
checkout v1 compatibility must be demonstrated against this merchant account
before release; there is no fallback to guessed email linking or old Whop OAuth.

### Follow-up regression fixes

Full CI caught an asyncio import shadowing issue in an intermediate commit; the
local import was removed. Route classification now lists commerce operations
explicitly and rejects unknown commerce paths. The stale retired Whop status
exception was removed without restoring the route. Subscription verification and
billing handoff creation run outside the async REST/MCP event loop. Existing
project reports are selected only for matching normalized input hashes, allowing
a new purchased credit to evaluate revised input for the same project. Separate
canonical payments from a reused checkout each receive one credit.

Latest final-head full CI and provider release prerequisites must still be checked
in the PR checks; passing fixtures never constitute a live Whop payment test.
