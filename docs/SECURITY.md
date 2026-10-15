# Security

- Never commit API keys, service-account JSON, inverter passwords, serial-derived passwords, or cloud tokens.
- Put secrets in your hosting platform's environment variables.
- Set `VIDA_API_TOKEN` for a public backend.
- Restrict CORS when the consuming origin is known.
- Google Solar API keys should be restricted in Google Cloud to the required API and appropriate application/server restriction.
- The telemetry layer is read-only. No Modbus/MQTT write or inverter control endpoint is included.
- Do not expose local inverter LANs directly to the public internet for this backend.

## Local engineering platform boundary

This release candidate does not change a production connector URL, plugin,
secret or hosting service. Core workflows run offline with supplied inputs;
provider tests use mocks. Google readiness and successful LIVE requests remain
different states. Earth Engine initialization probes are serialized because the
SDK mutates global state; provider exceptions are sanitized. Google Solar and
PVGIS use fixed provider URLs, explicit positive finite timeouts and disabled
redirect following. No caller-controlled URL or arbitrary local file read is
introduced by the new platform tools.

Host and Origin validation, CORS allowlists, parent lifespan/session manager and
trusted-proxy configuration remain tested. In development, VIDA_API_TOKEN may
protect REST routes for compatibility. In production, REST and MCP both use the
OIDC resource-server boundary; MCP additionally uses per-tool scope/role/resource
authorization and RFC 9728 protected-resource metadata. CORS alone is not
authentication. Provider tools may make billable/authorized requests when
credentials are configured; local acceptance does not exercise live provider
credentials.

PVsyst ingestion accepts a safe basename and text/base64, never extracts an
archive or writes a supplied path. Text/decoded payloads are limited to 2 MiB,
base64 is validated, NULs/path traversal are rejected, and conflicting repeated
keys retain a visible warning. Numeric nonfinite/ambiguous integers are not
normalized into invented component values. Existing text decoding supports
UTF-8 BOM/UTF-8 and legacy single-byte encodings; this is not PDF/OCR ingestion.
ZIP/KMZ ingestion is not implemented, so no extraction claim is made.

New models reject unknown fields and NaN/inf. Geometry and candidate searches
are bounded; new MCP output is <=1 MiB with page limits <=100. Package input is
bounded to 16 MiB and nesting <=40; incompatible schemas/duplicate JSON fields
are rejected. CSV prefixes formula-leading string cells with an apostrophe.
Credential-shaped fields are forbidden recursively in canonical packages. No
environment credentials are copied into packages; callers must not place actual
secrets in free-text notes. Automatic recognition of arbitrary secrets is not
claimed.

Current package export rejects stale graph results. All workflows use request-
local data, with no shared project mutation or cache. No inverter/plant control,
SCADA writes, BMS setting changes, RL deployment or production automation exists.

Validated safety contracts are in test_platform_security.py, the original
test_mcp_wiring.py host/origin/CORS tests and test_platform_mcp.py. One upstream
Starlette/AnyIO deprecation warning is retained; it is not suppressed.


## OAuth/OIDC production authorization

Vida's production identity boundary is an external OAuth/OIDC authorization server plus the Vida resource server. Production must use `VIDA_AUTH_MODE=oidc`; the legacy `VIDA_API_TOKEN` path exists only for development compatibility.

Required OIDC configuration:

- `VIDA_OIDC_ISSUER`
- `VIDA_OIDC_JWKS_URL`
- `VIDA_OIDC_AUDIENCE`
- `VIDA_MCP_RESOURCE_URL`
- `VIDA_OIDC_ROLES_CLAIM` (default: `roles`)
- `VIDA_OIDC_RESOURCES_CLAIM` (default: `vida_resources`)

Only asymmetric JWT algorithms in the configured allow-list are accepted. Vida validates signature, issuer, audience, expiry and the configured MCP resource. The external authorization server must advertise Authorization Code, response type `code`, and PKCE `S256`; verify this before production promotion with `python scripts/verify_oidc_metadata.py --metadata-url https://.../.well-known/openid-configuration --issuer https://... --jwks-url https://.../jwks.json`.

Runtime roles are `viewer`, `engineer`, `manager`, and `admin`. Legacy `operator` claims normalize to `manager`. Role-derived scopes are `vida:read`, `vida:mcp:read`, `vida:engineering`, `vida:write`, and `vida:admin`.

Resource-scoped grants use the configured resources claim. Supported grant syntax is `*`, `bill:*`, `bill:<id>`, `integration_request:*`, and `integration_request:<id>`. Admin bypasses resource ownership checks.

Every exposed MCP tool must exist in `MCP_TOOL_POLICIES`. A new tool without a policy is denied by default in OIDC mode. The MCP SDK publishes RFC 9728 protected-resource metadata and challenges unauthenticated clients. Valid tokens lacking the tool scope/role/resource receive HTTP 403 with `insufficient_scope` before JSON-RPC execution, while the in-protocol middleware remains as defense in depth.

SolarSanj and Pars Energy webhook endpoints are deliberately separate from bearer/OIDC user authorization. Only their exact POST routes bypass bearer auth, and those routes must pass the existing HMAC timestamp/replay validation.

Production promotion gate: verify IdP metadata, run negative 401/403 tests, run at least one successful authorized REST call and one authorized MCP tool call, confirm no raw bearer token appears in logs, and verify the live build commit separately through release provenance.
