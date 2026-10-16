# MCP inventory

> **OBSOLETE_PRE_MERGE_BASELINE** — This inventory describes the pre-merge
> 0.3.0 server and is retained as historical evidence. See the current RC1
> runtime inventory in the baseline report created for this hardening branch.

## Live registration summary

The current runtime source-of-truth for MCP registration is `app.mcp_server.py` and it exposes a total of 21 tools in the active server instance.

### Legacy tools (13)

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

### Engineering tools (8)

- `pv_system_sizing`
- `pv_string_sizing`
- `inverter_compatibility`
- `bess_sizing`
- `pvgis_solar_resource`
- `pv_yield_estimate`
- `pv_financial_model`
- `validate_pv_design`

## Source-to-service mapping

- `parse_pvsyst` -> `app.services.pvsyst`
- `fit_roof_plane` / `pack_pv_modules` -> `app.services.roof`
- `export_kml` -> `app.services.kml`
- `forecast_pv_ridge` -> `app.services.forecast`
- `normalize_telemetry` -> `app.services.telemetry`
- `earth_engine_status` / `earth_engine_initialize` -> `app.services.earth_engine`
- `google_solar_status` / `google_solar_building_insights` / `google_solar_data_layers` -> `app.services.google_solar`
- `pv_system_sizing` -> `app.services.pv_sizing`
- `pv_string_sizing` / `inverter_compatibility` -> `app.services.pv_electrical`
- `bess_sizing` -> `app.services.bess`
- `pvgis_solar_resource` -> `app.services.pvgis`
- `pv_yield_estimate` -> `app.services.pv_yield`
- `pv_financial_model` -> `app.services.pv_finance`
- `validate_pv_design` -> `app.services.design_qa`

## Current interpretation

The repository currently implements a 21-tool MCP server rather than the 28-tool architecture described in the broader release prompt. The active code is the authoritative source, and the inventory above reflects the actual runtime registration enforced by the tests and `app.mcp_server` imports.
