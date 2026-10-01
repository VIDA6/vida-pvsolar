# Deploy on a Docker host

Build the root `Dockerfile` on Render, Railway, Northflank, or another Docker host. No provider-specific build service or hostname is required.

1. Connect this repository and select Docker deployment.
2. Keep the image's default command (`python -m app.run`). It binds to `0.0.0.0` and reads `PORT` (default `8080`). Configure the host's target port to match; Docker's `EXPOSE 8080` is only metadata.
3. Configure the health check as `GET /health` (HTTP 200, version `0.2.0`).
4. Set `MCP_ALLOWED_HOSTS` to the actual Host header values reaching the container, including custom domains. Use comma-separated hostnames, without schemes or paths, for example `solar.example.com,solar.example.com:*`. Defaults permit loopback hosts only. An explicitly empty list denies all MCP hosts. Do not use a bare `*`; the SDK supports exact hosts and `hostname:*` port patterns.
5. Configure browser origins and proxy trust below, then restart after environment changes.
6. Verify `/health`, `/capabilities`, `/openapi.json`, and an MCP initialize / tools-list / tool-call exchange at `/mcp` (no trailing slash required).

## Environment

`.env.example` documents the settings. Supply them through the host's environment settings, or use `docker run --env-file .env -p 8080:8080 IMAGE`. The application does not automatically load a local `.env` file.

- `CORS_ORIGINS`: comma-separated browser origins, including scheme and optional port, without trailing paths/slashes. Unset defaults to `https://chatgpt.com,https://chat.openai.com`; explicitly empty disables CORS origins. Credentials are disabled. Authorization and MCP headers are accepted, and `Mcp-Session-Id` is exposed.
- `MCP_ALLOWED_ORIGINS`: separate SDK Origin validation. Unset inherits `CORS_ORIGINS`; explicitly empty rejects requests carrying an Origin. Requests without an Origin still work. Use explicit origins for MCP: the SDK does not treat a bare `*` as a wildcard, even if REST CORS uses it.
- `FORWARDED_ALLOW_IPS`: trusted ingress IPs/CIDRs for Uvicorn's `X-Forwarded-For` and `X-Forwarded-Proto` handling. Default is `127.0.0.1`. Configure your hosting network; use `*` only when the container is reachable exclusively through a trusted ingress that overwrites these headers. The proxy must preserve Host, or its actual upstream Host must be explicitly allowed. `X-Forwarded-Host` does not bypass validation.
- `MCP_STATELESS_HTTP`: defaults to `true` so requests can reach different workers/replicas without an in-memory session lookup. Set `false` for stateful sessions; use one replica/worker or sticky routing. Sessions are lost on restart, so clients must reinitialize. The FastAPI lifespan starts and stops the MCP manager once per server process.
- `VIDA_API_TOKEN`: protects `/v1/*` only, preserving the existing authentication contract. `/mcp` remains unauthenticated and includes provider-backed tools; configure ingress authentication if public access is unsuitable.
- Google credentials and `HTTP_TIMEOUT_SECONDS` retain their existing behavior. Store secrets in the hosting dashboard, never in the repository. Google providers can remain unconfigured for local engineering tools.

Allow streaming responses at the ingress and disable response buffering for `/mcp`; set ingress timeouts appropriate for long-lived SSE connections.

## Local verification

```sh
pip install -r requirements-dev.txt
python -m pytest -q
python -m pip check
python -m app.run
```

The runtime dependency versions remain in `requirements.txt`. Docker runs as the unprivileged `vida` user and starts Python directly so the server receives container shutdown signals.
