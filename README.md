# Vida PVSolar Cloud Backend

Current backend version: **0.3.0**. The release version is exposed through
`/health`, `/openapi.json`, `/v1/plugin/context`, and the MCP `get_backend_status` tool.

A deployable FastAPI + MCP backend for **Vida PVSolar Expert**. Deploy on Render, Railway, Northflank, or similar Docker hosts using the included `Dockerfile`.

This repository was assembled from the user's uploaded solar-engineering source collection. Only source material that is useful to the architecture and safe to redistribute under an identified permissive license is copied into `upstream_reference/`. Unlicensed, GPL/AGPL, oversized datasets, and obsolete demo code are **not** copied into the runtime. Their ideas and interfaces are documented in `docs/SOURCE_REGISTER.md` instead.

## What works without paid Google Solar API

- PVsyst text-file parsing for `.PAN`, `.OND`, `.PRJ`, `.SIT`, `.MET`, `.VC0/.VCx` style files.
- Roof-plane fitting from XYZ points.
- True-scale module packing inside a polygon with exclusions and setbacks.
- KML export for Google Earth.
- Stateless PV forecast baseline using ridge regression implemented with NumPy.
- Read-only telemetry normalization into a vendor-neutral schema.
- Optional Google Earth Engine initialization when credentials are provided.
- Optional Google Solar API proxy endpoints when a valid billing-enabled key is provided later.
- Native Model Context Protocol (MCP) Streamable HTTP endpoint at `/mcp` for ChatGPT tool discovery and calls.

## Safety and engineering boundary

This backend is **design-assist software**, not a substitute for site survey, structural engineering, protection studies, licensed design approval, or commissioning measurements. Telemetry support is read-only by design. No inverter control/write endpoint is included.

## Deploy on Docker hosts

1. Upload this repository to GitHub.
2. Create a Docker service on Render, Railway, Northflank, or another Docker host and connect the repository.
3. The included root `Dockerfile` is detected automatically.
4. The app listens on `PORT` (default `8080`).
5. Set environment variables and secrets in your hosting dashboard. Follow [the deployment guide](docs/DEPLOYMENT.md).

Recommended environment variables:

```env
VIDA_API_TOKEN=replace-with-a-long-random-secret
CORS_ORIGINS=https://chatgpt.com,https://chat.openai.com
EARTH_ENGINE_PROJECT=
GOOGLE_SERVICE_ACCOUNT_JSON=
GOOGLE_MAPS_SOLAR_API_KEY=
HTTP_TIMEOUT_SECONDS=25
MCP_ALLOWED_HOSTS=solar.example.com,solar.example.com:*
MCP_ALLOWED_ORIGINS=https://chatgpt.com,https://chat.openai.com
```

`VIDA_API_TOKEN` is optional but strongly recommended for a public deployment. When set, all `/v1/*` endpoints require `Authorization: Bearer <token>`.

## Important URLs after deploy

- `/health`
- `/capabilities`
- `/docs` - interactive OpenAPI UI
- `/openapi.json` - connector/tool schema
- `/v1/plugin/context`
- `/mcp` - MCP Streamable HTTP endpoint

## Quick local run

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.run
```

## Main API groups

- `POST /v1/pvsyst/parse-text`
- `POST /v1/roof/fit-plane`
- `POST /v1/layout/pack`
- `POST /v1/export/kml`
- `POST /v1/forecast/ridge`
- `POST /v1/telemetry/normalize`
- `GET /v1/earth-engine/status`
- `POST /v1/earth-engine/initialize`
- `GET /v1/google-solar/status`
- `POST /v1/google-solar/building-insights`
- `POST /v1/google-solar/data-layers`

See `docs/API.md` for payload examples and `docs/MCP.md` for ChatGPT/MCP verification.
