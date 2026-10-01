# Architecture

```text
Vida PVSolar Expert
        |
        | HTTPS + Bearer token
        v
Vida PVSolar Cloud Backend (FastAPI on Docker hosts)
        |
        +-- PVsyst native-text intelligence
        +-- Roof plane / true-scale layout engine
        +-- KML export
        +-- Stateless forecast baseline
        +-- Read-only telemetry normalizer
        +-- Earth Engine adapter (optional auth)
        +-- Google Solar API adapter (optional billing-enabled key)
```

The runtime intentionally avoids bundling large neural-network weights, proprietary weather datasets, or GPL/AGPL inverter projects. Those can be separate workers later. This keeps the public API small enough for reliable cloud deployment and prevents the core backend from inheriting avoidable copyleft or redistribution uncertainty.

## Data states

- `LIVE`: only after a successful current provider request.
- `READY_NOT_LIVE`: dependency and configuration exist, but no successful current provider request has been proven.
- `UNAVAILABLE`: credentials/dependency are missing.

## Accuracy

- Coordinates and image-derived geometry are screening/design-assist unless independently tied to survey/CAD/BIM control.
- DSM/remote sensing does not prove structural capacity.
- PVsyst file parsing does not execute the PVsyst engine.
