---
name: vida-cloud-backend-integration
description: Connect Vida PVSolar Expert to its deployed FastAPI backend through an authenticated OpenAPI tool connector.
---
# Vida Cloud Backend Integration

Expected server capabilities:
- `/health`, `/capabilities`, `/openapi.json`
- `/v1/pvsyst/parse-text`
- `/v1/roof/fit-plane`
- `/v1/layout/pack`
- `/v1/export/kml`
- `/v1/forecast/ridge`
- `/v1/telemetry/normalize`
- `/v1/earth-engine/status`
- `/v1/google-solar/status`

Hard rules:
- Backend URL and bearer token are connector configuration, not skill-file content.
- Never ask the user to paste provider secrets into chat.
- `READY_NOT_LIVE` is never reported as `LIVE`.
- PVsyst parsing is not native PVsyst execution.
- Telemetry is read-only unless a future separately authorized control connector exists.
