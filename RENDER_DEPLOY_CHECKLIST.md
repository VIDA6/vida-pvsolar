# Render deployment checklist

Target service: `vida-pvsolar`
Target URL: `https://vida-pvsolar.onrender.com`
Runtime: Docker
Health check: `GET /health`
MCP endpoint: `/mcp`
Package version: `1.1.0-rc2`
Target final version after runtime acceptance: `1.1.0`

## Before deployment

1. Keep the existing Render environment variables and secrets. This archive intentionally contains no credentials.
2. Do not replace production secrets with `.env.example` values.
3. Confirm the repository root contains `Dockerfile`, `render.yaml`, `requirements.txt`, `VERSION`, `app/`, and this checklist.
4. Keep Render's Docker deployment configuration and health path `/health`. `render.yaml` is included for Blueprint-based setup/sync.
5. The container command is already defined by the Dockerfile as `python -m app.run`; do not add a conflicting start command.
6. `PORT` is read from the environment and defaults to 8080 for local/container use.

## Required production configuration

Preserve the current values where already configured. At minimum the public MCP deployment needs values equivalent to:

- `MCP_ALLOWED_HOSTS=vida-pvsolar.onrender.com`
- `MCP_ALLOWED_ORIGINS=https://chatgpt.com,https://chat.openai.com`
- `CORS_ORIGINS=https://chatgpt.com,https://chat.openai.com`
- `MCP_STATELESS_HTTP=true`

Keep existing values for these when used by the current service:

- `VIDA_API_TOKEN`
- `EARTH_ENGINE_PROJECT`
- `GOOGLE_SERVICE_ACCOUNT_JSON`
- `GOOGLE_MAPS_SOLAR_API_KEY`
- `HTTP_TIMEOUT_SECONDS`
- `FORWARDED_ALLOW_IPS`

Do not put any secret into Git or this ZIP.

## Deployment

The existing Render service is connected to the Git repository `VIDA6/vida-pvsolar` and currently uses Docker. Replace the repository source with the contents of this archive at repository root, then deploy through the existing Render service. A commit to the service's configured auto-deploy branch may trigger deployment automatically.

For a safer evaluation, deploy this RC from a dedicated branch first if your Render workflow allows it. Do not promote the version to `1.1.0` until the runtime acceptance checks below pass.

## Required post-deploy smoke checks

1. `GET https://vida-pvsolar.onrender.com/health`
   - HTTP 200
   - version must be `1.1.0-rc2`
2. `GET https://vida-pvsolar.onrender.com/capabilities`
   - response should reflect the authoritative feature registry
3. MCP initialize against `https://vida-pvsolar.onrender.com/mcp`
4. MCP `tools/list`
   - exactly 28 unique tools for this consolidated RC
   - all original 21 legacy tools must be present
5. Execute representative read-only MCP calls.
6. Review Render startup/runtime logs for import, dependency, host/origin, or lifespan errors.

Only after these checks pass should the release be considered a candidate for promotion from `1.1.0-rc2` to `1.1.0`.

## Important engineering boundaries

This release does not claim structural approval, grid approval, short-circuit/protection/harmonics/grounding/lightning approval, full 3D shading, tracker/backtracking, validated bifacial modeling, or manufacturer-specific BMS/PCS compatibility without evidence.
