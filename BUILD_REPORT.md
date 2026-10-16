# Vida PVSolar Cloud Backend v0.2.0 — Deployment Review

> **OBSOLETE_PRE_MERGE_BASELINE** — This report describes the historical 0.2.0
> backend. Professional RC1 is the active baseline; use `release/` evidence and
> current source for release conclusions.

## Changes

- Kept `/health`, version `0.2.0`, every existing solar REST endpoint, and all 13 MCP tools at `/mcp`.
- Replaced the shell command and unconditional forwarded-header trust with `python -m app.run`: direct process startup, bind to `0.0.0.0`, validated `PORT`, and configurable `FORWARDED_ALLOW_IPS`.
- Removed provider-specific hostnames from configuration and documentation. MCP retains DNS-rebinding protection with explicit environment-configured Host and Origin allowlists.
- Read environment defaults per Settings instance. Explicitly empty origin lists disable browser access, and MCP origins inherit CORS origins when unset.
- Defaulted MCP to stateless HTTP for replica portability; retained stateful sessions through `MCP_STATELESS_HTTP=false`.
- Preserved the correct parent FastAPI lifespan ownership of the MCP session manager and made the `/mcp` transport path explicit.
- Excluded local environment secrets from the Docker build context.
- Added platform-independent deployment instructions and actual transport/configuration regression tests.

## Validation

- Python 3.12 isolated environment: installation from `requirements-dev.txt` succeeded.
- `python -m pip check`: no broken requirements. `requirements.txt` was reviewed and left unchanged; `mcp==2.2.0` supports the APIs used here.
- `python -m pytest -q`: **18 passed**. Includes service tests, both MCP session modes, all 13 discovered tools, a status tool call, session deletion, host/origin rejection, CORS preflight, proxy trust, and startup configuration.
- One upstream Starlette/AnyIO TestClient deprecation warning remains.
- Live subprocess smoke check: a custom `PORT` was used, Uvicorn bound to `0.0.0.0`, MCP session-manager startup completed, and `/health` returned HTTP 200 with version `0.2.0`.
- `git diff --check`: passed.
- Docker is not installed in the review environment, so an image build, Linux signal handling, and hosting-provider deployment were not executed.

## Deployment settings

Follow [DEPLOYMENT.md](docs/DEPLOYMENT.md). Set the real `MCP_ALLOWED_HOSTS` and trusted ingress addresses before deployment. The existing authentication contract remains: `VIDA_API_TOKEN` protects `/v1/*`, while `/mcp` is unauthenticated. Stateful deployments require sticky routing or a single worker/replica.

SDK lifecycle behavior was verified against the installed 2.2.0 source and the [official ASGI documentation](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/run/asgi.md). Proxy trust follows the [Uvicorn settings documentation](https://www.uvicorn.org/settings/).
