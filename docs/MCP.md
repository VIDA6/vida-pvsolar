# Vida PVSolar MCP endpoint

The backend exposes a real Model Context Protocol server over Streamable HTTP at:

```text
https://vida-pvsolar.vida.blitz.cloud/mcp
```

It uses the official `mcp` Python SDK 2.2.0. The existing REST API remains available.

## Exposed tools

- `get_backend_status`
- `get_capabilities`
- `parse_pvsyst`
- `fit_roof_plane`
- `pack_pv_modules`
- `export_kml`
- `forecast_pv_ridge`
- `normalize_telemetry`
- `earth_engine_status`
- `earth_engine_initialize`
- `google_solar_status`
- `google_solar_building_insights`
- `google_solar_data_layers`

## Transport security

`MCP_ALLOWED_HOSTS` must include the public Blitz hostname. The repository defaults already include:

```text
vida-pvsolar.vida.blitz.cloud
vida-pvsolar.vida.blitz.cloud:*
```

`MCP_ALLOWED_ORIGINS` defaults to `https://chatgpt.com,https://chat.openai.com`. Server-to-server clients normally do not send an `Origin` header, but the explicit allowlist prevents accidental broad browser exposure.

The MCP endpoint is intentionally unauthenticated for the first ChatGPT connectivity test. Existing `/v1/*` routes remain protected by `VIDA_API_TOKEN` when that variable is configured. Add MCP authentication only after a successful handshake/tool-discovery test.

## Verification order

1. `GET /health` returns backend version `0.2.0`.
2. Configure ChatGPT MCP URL as `https://vida-pvsolar.vida.blitz.cloud/mcp` with `No authentication`.
3. Start a new ChatGPT conversation after enabling the MCP server.
4. Verify tool discovery.
5. Call `get_backend_status` and `get_capabilities`.
6. Only then test engineering tools such as `fit_roof_plane` or `parse_pvsyst`.
