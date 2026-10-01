# Vida PVSolar Cloud Backend v0.2.0 — MCP Runtime Fix

## Goal
Make the existing Blitz-hosted FastAPI backend expose a real Model Context Protocol (MCP) Streamable HTTP endpoint at `/mcp`, matching the Vida PVSolar Expert plugin configuration.

## Implemented
- Added official MCP Python SDK `mcp==2.2.0`.
- Added `app/mcp_server.py` with 13 read-only/design-assist tools.
- Mounted the MCP ASGI app at `/mcp` while preserving all existing REST/OpenAPI routes.
- Added parent FastAPI lifespan handling for `mcp.session_manager.run()`.
- Added DNS-rebinding/Host allowlist for `vida-pvsolar.vida.blitz.cloud` plus local development hosts.
- Added ChatGPT-specific allowed browser origins without using wildcard CORS.
- Fixed blank `HTTP_TIMEOUT_SECONDS` handling.
- Fixed blank MCP/CORS environment values so Blitz empty variables fall back to safe defaults.
- Added `Mcp-Session-Id` exposure and MCP-compatible HTTP methods/headers.
- Added proxy-header handling in Uvicorn for TLS-terminating reverse proxies such as Blitz.
- Bumped backend version from `0.1.0` to `0.2.0`.
- Added MCP documentation and wiring tests.

## Exposed MCP tools
1. `get_backend_status`
2. `get_capabilities`
3. `parse_pvsyst`
4. `fit_roof_plane`
5. `pack_pv_modules`
6. `export_kml`
7. `forecast_pv_ridge`
8. `normalize_telemetry`
9. `earth_engine_status`
10. `earth_engine_initialize`
11. `google_solar_status`
12. `google_solar_building_insights`
13. `google_solar_data_layers`

## Verification completed in build environment
- Python syntax/bytecode compilation: PASS
- Existing service tests + new MCP wiring tests: **8 passed**
- Official MCP SDK API/ASGI wiring was cross-checked against the MCP Python SDK v2.2.0 documentation/source.

## Verification that requires redeploy
The build environment cannot install external PyPI packages or reach the user's Blitz runtime directly. After replacing the GitHub repository and redeploying, verify:

1. `https://vida-pvsolar.vida.blitz.cloud/health` reports version `0.2.0`.
2. ChatGPT custom MCP remains configured as `https://vida-pvsolar.vida.blitz.cloud/mcp` with **No authentication** for the initial test.
3. A new ChatGPT session discovers the MCP tools.
4. Call `get_backend_status`, then `get_capabilities`.

## Important
Do not publish another plugin release merely to fix tool discovery. Plugin v5.8.1 already points to `/mcp`. The backend must be redeployed first; then the MCP handshake/tool discovery can be verified.
