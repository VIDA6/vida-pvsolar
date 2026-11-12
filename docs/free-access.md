# VIDA free access

All authenticated panel users can use connected tools without buying a plan, renewing a subscription, or spending a paid quota. Existing expired, cancelled and exhausted subscriptions do not affect access. Usage is still recorded with `quota_charged=0`; historical subscription/payment rows are retained. New checkout/session creation is retired with HTTP 410 even if old live-payment credentials remain configured. Signed historical payment callbacks and audit/report access remain available.

REST and MCP no longer consult the paid entitlement gate. Authentication, scopes, roles, project ownership, disabled-account checks, CSRF, provider limits, file limits and bounded workflow execution remain in force. Registry `execution_kind` distinguishes calculations from lookups independently of `subscription_requirements.quota_charged`.

The landing page, bookmarked pricing/checkout routes and legacy panel show free-access information instead of three paid plans. Public plan catalogs are empty and require no billing database. Login never redirects to checkout based on a previously selected plan.

No production settings/data were changed. This PR does not cancel subscriptions in an external payment provider, issue refunds, or deploy the service. Operator review of any existing external recurring charges remains necessary before release.

Validation: local API/SQLite, deterministic engineering engines, workflow replay and auth/ownership regression tests; no live model, payment or production database calls. Dedicated PostgreSQL commerce tests are skipped without an isolated test database. UI templates are exercised with `node tests/frontend/free_access.mjs`; no visual-browser verification is claimed.
