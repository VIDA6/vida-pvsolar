# Connecting Vida PVSolar Expert to the backend

After deployment, use the backend's live OpenAPI document:

```text
https://YOUR-APP.YOURNAME.blitz.cloud/openapi.json
```

Recommended tool actions for the plugin:

- `health`
- `capabilities`
- `plugin_context`
- `parse_pvsyst`
- `fit_plane`
- `layout_pack`
- `export_kml`
- `ridge_forecast`
- `normalize_telemetry`
- `earth_engine_status`
- `google_solar_status`

If `VIDA_API_TOKEN` is enabled, configure the connector/tool secret as an Authorization Bearer token. Do not put the token into the plugin's skill files or source repository.

The plugin must treat provider status conservatively: `READY_NOT_LIVE` is not `LIVE`.
