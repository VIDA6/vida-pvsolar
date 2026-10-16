# Vida PVSolar baseline report

> **OBSOLETE_PRE_MERGE_BASELINE** — This report documents the pre-merge GitHub
> 0.3.0 checkout. It is historical evidence only and must not be used as the
> active release baseline. The current Professional RC1 baseline is recorded
> in `artifacts/pre_import/GITHUB_0_3_0_SNAPSHOT.md`; refreshed validation is
> in progress on the RC2 hardening branch.

## Baseline mismatch declaration

- `CURRENT_GITHUB_BASELINE = 0.3.0`
- `INTENDED_UPGRADE_BASELINE = 1.1.0-rc1`
- `BASELINE_MISMATCH = TRUE`

This repository checkout is the GitHub baseline at version 0.3.0 and is not the intended professional 1.1.0-rc1 codebase. The RC2 hardening workflow must stop and wait for an authoritative RC1 import.

## Environment and repository metadata

- Commit SHA: `467b17c507ef57e8c175b994193c11a8a2eb7141`
- Branch: `main`
- Python runtime: `Python 3.12.10`
- Pip: `pip 26.2.1 from C:\Users\PAVILION PLUS\AppData\Local\Programs\Python\Python312\Lib\site-packages\pip (python 3.12)`
- Operating system/runtime: `Microsoft Windows NT 10.0.26200.0`
- Repository version (from `VERSION`): `0.3.0`
- Dependency declarations: `requirements.txt`, `requirements-dev.txt`
- Docker availability: available (`Docker version 29.8.0, build 88096ef`)

## Version consistency note

The repository's active runtime metadata is internally consistent with `0.3.0` and does not advertise `1.1.0-rc1` in the live app metadata. The authoritative runtime source is `app/__init__.py` and `VERSION`, both of which resolve to `0.3.0` in the current checkout.

## Repository hygiene

The repo is already configured to ignore common local artifacts such as `.venv/`, `.pytest_cache/`, `__pycache__/`, IDE folders, and secrets. The clean environment was created as `.venv/` and did not leave tracked artifacts in the repository.

## Validation performed in a clean isolated environment

Commands executed inside `.venv`:

- `python -m pip check` -> PASS (`No broken requirements found.`)
- `python -m pytest -q -p no:cacheprovider` -> PASS (`49 passed, 1 warning in 4.20s`)
- `python -m compileall -q .` -> PASS

## MCP inventory snapshot

The live MCP server currently registers 21 tools total:

- 13 legacy tools: `get_backend_status`, `get_capabilities`, `parse_pvsyst`, `fit_roof_plane`, `pack_pv_modules`, `export_kml`, `forecast_pv_ridge`, `normalize_telemetry`, `earth_engine_status`, `earth_engine_initialize`, `google_solar_status`, `google_solar_building_insights`, `google_solar_data_layers`
- 8 engineering tools: `pv_system_sizing`, `pv_string_sizing`, `inverter_compatibility`, `bess_sizing`, `pvgis_solar_resource`, `pv_yield_estimate`, `pv_financial_model`, `validate_pv_design`

This repo does not contain an active 28-tool MCP architecture; the current source-of-truth implementation is the 21-tool server encoded in `app/mcp_server.py`.
