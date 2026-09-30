# Build report

- Package: Vida PVSolar Cloud Backend
- Version: 0.1.0
- Plugin overlay included: Vida PVSolar Expert v5.9.0 (not published)
- Runtime stack: FastAPI + NumPy + Shapely + pyproj + httpx + optional Earth Engine client
- Unit/API tests: 6 passed
- Google Solar API: adapter included but not live without a billing-enabled key
- Earth Engine: adapter included but not live until Google authorization succeeds
- Telemetry: read-only normalization only; no inverter write/control endpoint
- Unlicensed/GPL/AGPL upstream code: not incorporated into runtime

This build is intended to be pushed to GitHub and deployed through the root Dockerfile.
