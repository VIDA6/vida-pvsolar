# VIDA Cloud-First Architecture Decision

Status: approved architecture, implementation tracked separately.

## Invariants
- Primary ChatGPT MCP: `https://vida-pvsolar.onrender.com/mcp`, hosted on Render.
- Auth0 remains the OAuth/OIDC provider; Whop remains the subscription authority.
- Normal engineering MCP requests must never require a local Windows computer, tunnel-client, or Remote Desktop Commander.
- Optional host integrations must not block cloud tool discovery, authorization, or ordinary engineering operations.
- Fail closed for premium authorization; do not infer paid access from checkout redirects.

## Capability classification
1. Cloud native now: engineering sizing, electrical/string validation, BESS sizing, PVGIS integrations, roof/layout geometry, KML export, forecasting, financial modelling, document processing where server dependencies are available.
2. Cloud candidate requiring verification: headless simulation, batch jobs, 3D exports, geospatial imagery processing. Check licensing, dependencies, compute budgets, timeouts and persistence before promising support.
3. Optional desktop-only: interactive PVsyst, SketchUp and native SAM GUI. Mark HOST_REQUIRED and offer cloud-native alternatives; never silently route a user to a personal PC.

## Implementation phases
1. Audit MCP tool registry and plugin routing for any implicit host dependency. Establish an automated test that exercises cloud-native tools with all desktop/tunnel endpoints absent.
2. Make cloud-only tool selection the default; publish explicit capability statuses and honest fallback messages.
3. Run server-side jobs on Render workers where needed; use durable database/object storage, idempotent job IDs, quotas, bounded execution and status polling.
4. Retain Auth0/Whop identity and entitlement contracts, with a production test of free, active, expired and revoked access.
5. Perform an end-to-end test with the owner's PC and tunnel completely offline: OAuth -> tools/list -> engineering tool -> result; separately test an optional host-required tool returns a clear nonblocking response.

## Acceptance criteria
- A clean ChatGPT connection can discover and invoke cloud engineering tools with no desktop agent running.
- No ordinary cloud engineering tool emits `Tunnel-client has not been seen for 300 seconds`.
- Desktop integrations remain explicitly optional and cannot degrade MCP availability.
- Existing MCP URL, Auth0 audience and Whop product mapping remain unchanged.
- Deploy only after CI, production readiness, and rollback validation.

## Deployment safety
No immediate replacement of desktop tools, OAuth configuration or payment links. Implement behind tests and review before merging or deploying.
