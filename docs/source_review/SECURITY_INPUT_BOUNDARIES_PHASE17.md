# Phase 17 — Security / Input Boundaries

Date: 2026-10-05

## Scope

Phase 17 hardens the public REST/MCP surfaces added in Phase 16 without changing engineering equations.

Primary runtime:
- `app/security.py`
- `app/auth.py`
- `app/platform/models.py`
- `app/services/gis.py`
- `app/services/document_intelligence.py`
- `app/engineering_api.py`
- `app/site_api.py`

Primary tests:
- `tests/test_phase17_input_boundaries.py`
- `tests/test_security_policy_matrix.py`
- `tests/test_mcp_wiring.py`
- `tests/test_api.py`
- `tests/test_platform_security.py`

## Request-size boundary

`RequestSizeLimitMiddleware` applies to HTTP/MCP request bodies.

It rejects:
- declared Content-Length above the configured limit;
- streamed/chunked request bodies that cross the limit even without a valid Content-Length;
- invalid/negative Content-Length.

Default:
- `VIDA_REQUEST_MAX_BODY_BYTES = 32 MiB`

Configured limits are themselves validated.

## Geometry bounds

The GIS service validates untrusted geometry before Shapely processing.

It:
- recursively counts coordinate positions;
- enforces `VIDA_GIS_MAX_COORDINATES`;
- rejects unsupported geometry types;
- rejects non-finite bounds;
- rejects invalid geographic coordinate ranges;
- rejects secret-like metadata keys through `safe_tree()`;
- fails closed on invalid CRS/transform errors.

The coordinate cap applies before expensive geometry processing.

## Numeric safety

Vida's canonical Pydantic `Model` uses:

`allow_inf_nan=False`

Public typed numeric requests therefore reject:
- NaN;
- +Inf;
- -Inf.

Additional geometry/roof point validators explicitly require finite coordinates.

## Document bounds

Document Intelligence v2 enforces:
- supported MIME types only;
- bounded raw file bytes;
- bounded page count;
- bounded public base64 field size;
- basename-only filename;
- no NUL filename;
- no directory separators/path traversal;
- no arbitrary server-local path field;
- OCR only through the configured adapter boundary.

Default document limits:
- file bytes: configured by `VIDA_DOCUMENT_MAX_FILE_BYTES`;
- pages: configured by `VIDA_DOCUMENT_MAX_PAGES`.

## No arbitrary local file access / command surface

Phase 16 document input accepts content bytes as base64, not a server-local path.

Public request models use `extra='forbid'`, so undeclared fields such as:
- `path`
- `command`
are rejected by typed validation.

Diagram generation accepts only declared source models/references and has no command-execution field.

## Credential / secret boundary

Provider/service credentials remain in configuration.

Status/capability surfaces report readiness/configured booleans and metadata only; they do not return:
- API tokens;
- Google Solar key;
- Google service-account JSON;
- OCR service token.

Tests inject sentinel secrets and verify that security/provider/capability status serialization does not contain them.

Geometry/package metadata also rejects common secret-key forms through `safe_tree()`.

## Public exception redaction

A real Phase 17 gap was found:

`app/engineering_api.py` and `app/site_api.py` previously returned raw `str(ValueError)` for some controlled failures.

This could leak internal filesystem/provider detail if a future lower-level exception included it.

Hardening:
- `app/security.py::safe_public_error_detail()`
- only explicitly approved compact error codes are returned;
- arbitrary exception strings fall back to generic public messages;
- internal path/token/credential text is not returned.

Current approved public site/GIS codes include:
- INVALID_GEOMETRY
- INVALID_GEOMETRY_TYPE
- INVALID_COORDINATE
- UNSUPPORTED_CRS
- CRS_TRANSFORM_FAILED
- SITE_AREA_TOO_SMALL
- SITE_GEOMETRY_EMPTY
- GEOMETRY_VERTEX_LIMIT_EXCEEDED
- UNSAFE_GEOMETRY_METADATA
- GEOCODE_PROVIDER_UNCONFIGURED
- EARTH_ENGINE_SOLAR_RESOURCE_NOT_IMPLEMENTED

## Authorization

Phase 16's 64 MCP tools still have an exact 64-policy mapping.

New mature engineering tools remain ENGINEERING-scope tools.

Geocode/reverse-geocode remain intentionally absent from MCP while the provider contract is FOUNDATION_ONLY.

No unauthenticated mutation endpoint was added.

## Validation

Focused Phase 17 hardening suite:
- 23 passed
- 0 failed
- 1 warning

Combined API/MCP/security/GIS/document regression:
- 110 passed
- 0 failed
- 1 warning
- 42.92s

The warning is the existing Starlette TestClient / anyio deprecation warning.

## Remaining deployment/security boundaries

Still require deployment-specific verification:
- production IdP metadata;
- real OIDC user/service claims;
- token revocation/session policy;
- live Render authorization;
- real provider credential entitlement;
- webhook HMAC remains a separate exact-route boundary.

Phase 17 does not claim those deployment checks are complete.
