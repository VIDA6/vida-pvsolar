# Stage G — Vida Plugin Sync — 2026-10-03

## Target plugin package

Authoritative final package for this stage: `vida-pvsolar-plugin-1.0.4-websites(4).zip`

- package version: 1.0.4
- internal plugin name: `dev-6abeed03067c819186d53bd026262cac`
- App ID: `asdk_app_6abeed03067c819186d53bd026262cac`
- display name: Vida PVSystems Expert
- MCP URL: `https://vida-pvsolar.onrender.com/mcp`
- homepage / plugin website: `https://solarsanj.ir`
- corporate/author URL: `https://pars-tida.ir`
- packaged skills: 159
- package files: 230
- uploaded ZIP SHA-256: `a38375ea2a31ea14f1765e9709e2931bfb9084656f981546ff729494992039a4`
- ZIP integrity: PASS; all JSON documents parse successfully
- `.app.json` contains only the Vida app mapping and uses the valid `asdk_app_6abeed03067c819186d53bd026262cac` ID
- compared with the prior upload-fix package, only `.app.json`, `plugin.json`, and `.codex-plugin/plugin.json` changed; MCP routing and internal plugin identity are unchanged.
- final package is user-declared authoritative; no further plugin mutation is planned. Identity and MCP remain unchanged and no credentials are embedded.

The package explicitly treats website routing as workflow configuration, not proof of a live API. That boundary is retained.

## Backend MCP exposure after Stage G local changes

The backend registry now reports 49 MCP tools.

New read-only / non-destructive MCP exposure added for:
- Master Catalog health/search for modules, inverters, batteries and loads
- load taxonomy and revision-pinned selector resolution
- GIS geometry validation/metrics/usable-area
- Site Intelligence and Suitability evaluation
- SolarSanj / Pars Energy Integration Core inbox/request/project-draft reads
- persisted TSETMC market status/latest/history/report reads
- fresh public TSETMC snapshot fetch without persistence or trading action
- PVsyst PAN/OND provenance-bearing catalog-record preparation without catalog mutation

No webhook intake mutation, market refresh persistence, deployment, production scheduler, external-site write, or trading action was added to MCP.

## Capability diff

### MATCHED
- Plugin capability self-audit correctly requires a successful current probe before live claims.
- Plugin routing preserves the current MCP endpoint and existing App identity.
- `solar-geospatial-intelligence` aligns with the implemented CRS-safe GIS/site-intelligence boundary.
- `solar-equipment-selection-engine` aligns with engineering-gated catalog selection/compatibility intent.
- PVsyst skill correctly separates native desktop execution from file interoperability.
- `solarsanj.ir` and `pars-tida.com` are correctly registered as official workflow domains without claiming live connection.
- Figma and Remote Desktop Commander are correctly treated as separately enabled host capabilities.
- The 1.0.4 package adds three plugin-only routing skills without falsely promoting them to backend capabilities: `adobe-creative-workflow`, `autocad-pv-workflow`, and `writing-style`.

### MISSING_IN_PLUGIN
The 1.0.4 package does not yet name the newly exposed backend MCP tools or describe their exact schemas:
- catalog search/selectors
- GIS/site intelligence/suitability tools
- Integration Core inbox/request/project-draft MCP reads
- persisted TSETMC latest/history/report tools
- `pvsyst_prepare_catalog_record`

It should discover these at runtime instead of hard-coding assumptions, but the specialist skills should be updated to describe the real backend behavior.

### STALE_IN_PLUGIN
- `solarsanj-platform-integration` still describes a generic two-way server API model. Current implemented backend truth is one-way HMAC-secured intake into a shared Integration Core plus read-only MCP inspection; Vida -> SolarSanj write-back is not operational.
- `iran-green-electricity-market` focuses on direct public-endpoint analytics and does not document the implemented persisted daily snapshot/history/report layer.
- `pvsyst-specialist` does not document the implemented PAN/OND -> provenance record -> revision-pinned selector -> compatibility path.

### FOUNDATION_ONLY_MISREPRESENTED
No new hard misrepresentation was found in the 1.0.4 routing package because its self-audit and website skills explicitly avoid claiming live access. Existing broad workflow skills must still remain workflow guidance unless the backend feature registry says IMPLEMENTED and runtime access succeeds.

Notably:
- CRM persistence/automation remains FOUNDATION_ONLY.
- production market scheduler remains FOUNDATION_ONLY.
- Earth Engine solar-resource provider integration remains FOUNDATION_ONLY.
- native PVsyst/SketchUp/SAM GUI execution is session/tool-gated, not guaranteed by skill presence.

### PLUGIN_ONLY
Workflow/documentation capabilities with no equivalent backend operational engine include parts of:
- Figma/UI proposal routing
- Remote Desktop orchestration
- website browsing/handoff preparation
- Adobe creative routing, AutoCAD desktop routing and Writing Style adaptation
- many construction, procurement, reliability, ESG, SCADA and specialist advisory skills

These are valid plugin guidance domains but must not be reported as backend IMPLEMENTED merely because a SKILL.md exists.

## Validation

Targeted Stage G regression:
- 59 passed
- 0 failed
- 1 known Starlette/AnyIO deprecation warning

Direct smoke:
- MCP tool count: 49
- Master Catalog: 24,792 equipment records
- Universal Load Catalog: 230 records / 27 sectors
- new catalog, market and PAN/OND bridge tools present in the registry

## Safety / release boundary

This stage changed the local source only.
No Deploy, Render production change, main merge, main push, plugin publication, website modification or production DB mutation was performed.
