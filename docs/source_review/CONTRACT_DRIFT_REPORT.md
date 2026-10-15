# API / MCP / Plugin Contract Drift Report

Generated: 2026-10-04T06:56:28.125930+00:00

## Current authoritative local truth

- REST route rows: 99; OpenAPI paths: 95.
- MCP tools: 53; callable symbols missing: 0.
- Capability registry: {'IMPLEMENTED': 70, 'FOUNDATION_ONLY': 27, 'NOT_IMPLEMENTED': 8}.
- PC-06 extracted plugin 1.0.4 tree: 227 files / 156 skills; immutable ZIP unavailable on this host.
- Legacy plugin_overlay: 16 skills.

## Drift register

| Surface | Item | Classification | Evidence / impact | Required action |
|---|---|---|---|---|
| REST/OpenAPI | API path set | **MATCHED** | 95 OpenAPI paths; 95 public API route paths; missing OpenAPI=[]; OpenAPI without route=[] Impact: No backend/OpenAPI path drift detected. | Keep generated OpenAPI derived from runtime app. |
| MCP | Registry vs callable surface | **MATCHED** | 53 registry tools; callable missing=[]; required-tool drift={'registry_not_required': [], 'required_not_registry': []} Impact: Current backend MCP registry and callable symbols agree. | Keep exact-set regression tests. |
| Plugin 1.0.4 | Extracted package identity | **STALE_PLUGIN** | PC-06 extracted tree=227 files/156 skills; declared immutable baseline=230 files/159 skills; ZIP bytes unavailable on PC-06. Impact: Extracted tree cannot attest the immutable package and may omit current skills. | Do not publish/use extracted tree as canonical. Validate immutable ZIP before release/plugin publication. |
| Plugin 1.0.4 | MCP tool wording coverage | **BACKEND_ONLY** | Exact backend tool-name mentions in SKILL.md: 0/53. Unmentioned exact names: ['get_backend_status', 'get_capabilities', 'parse_pvsyst', 'fit_roof_plane', 'pack_pv_modules', 'export_kml', 'forecast_pv_ridge', 'normalize_telemetry', 'earth_engine_status', 'earth_engine_initialize', 'google_solar_status', 'google_solar_building_insights', 'google_solar_data_layers', 'pv_system_sizing', 'pv_string_sizing', 'inverter_compatibility', 'bess_sizing', 'pvgis_solar_resource', 'pv_yield_estimate', 'pv_financial_model']... Impact: A skill need not expose one tool per file, so lack of exact tool name is not automatically a breaking change; it is a review queue. | Map capabilities/skills to MCP tools semantically during plugin release sync; do not infer support from marketing text. |
| Legacy plugin_overlay | Legacy plugin identity | **STALE_PLUGIN** | overlay skills=16; backend-tool exact mentions=0; overlay manifest declares older solar-engineer-advisor v5.9.0 identity. Impact: Maintaining two current plugin identities would create support and capability drift. | Keep overlay historical/legacy; document replacement and safe-removal criteria. Do not delete during audit. |
| Docs/Release | Historical numeric/capability claims | **STALE_DOC** | 22 stale-pattern hits found. Examples: docs\ROADMAP_RC2_TO_V1_3.md:118 - similarly named noncanonical ZIPs with 227 files / 156 skills are rejected, including on; docs\source_review\FINAL_CHECKPOINT_2026-10-03.md:49 - IMPLEMENTED: 64; docs\source_review\FINAL_CHECKPOINT_2026-10-03.md:50 - FOUNDATION_ONLY: 26; docs\source_review\FINAL_CHECKPOINT_2026-10-03.md:51 - NOT_IMPLEMENTED: 8; docs\source_review\PAUSE_CHECKPOINT_2026-10-03.md:55 Do NOT claim that the live Render service already exposes these 49 tools until an authoriz; docs\source_review\PHASE8_BILL_CONSUMPTION_INTELLIGENCE_2026-10-02.md:224 - NOT_IMPLEMENTED: 8; docs\source_review\PRE_UPGRADE_BASELINE.md:54 - Extracted `vida-pvsolar-plugin-1.0.4-websites`: **227 files / 156 skills**, version **1.; docs\source_review\PRE_UPGRADE_BASELINE.md:81 3. PC-06 extracted plugin tree is 227 files / 156 skills and must not be confused with any; docs\source_review\REPOSITORY_TRUTH_AUDIT.md:16 / D:/vida-pvsolar/vida-pvsolar-plugin-1.0.4-websites / PLUGIN_SOURCE_CANDIDATE / Extracted; docs\source_review\REPOSITORY_TRUTH_AUDIT.md:37 2. Local extracted plugin 1.0.4 tree is 227 files / 156 skills and is not silently equival Impact: Readers can mistake historical evidence for current runtime truth. | Mark historical reports as historical or regenerate active release/docs after audit; do not rewrite evidence logs as if they were never true. |
| Capability Registry | direct_3d_shading | **MATCHED** | Registry status IMPLEMENTED; module=app/platform/solar_geometry_3d.py; app/services/shading_3d.py; app/platform/shading3d.py; app/shading_api.py Impact: Registry reflects current local implementation boundary. | A4 must still cross-check behavior/runtime/provenance before accepting final maturity. |
| Capability Registry | layout_3d_shading | **MATCHED** | Registry status FOUNDATION_ONLY with limitation: Projection and shade-based candidate filtering are operational, but no automatic roof/terrain reconstruction, joint geometric/electrical 3D layout optimizer, row-spacing optimizer or full-year scheduling engine is implemented. Impact: No implemented claim detected at registry level. | Retain until exit criteria are met. |
| Capability Registry | tracker_bifacial | **MATCHED** | Registry status IMPLEMENTED; module=app/platform/tracker_bifacial.py; app/services/tracker_bifacial.py; app/shading_api.py; app/platform/equipment.py Impact: Registry reflects current local implementation boundary. | A4 must still cross-check behavior/runtime/provenance before accepting final maturity. |
| Test fixtures | MCP contract fixtures | **MATCHED** | Backend tool names absent from key fixture files: [] Impact: Current full regression passed 580 tests; exact contract tests are present for current surface. | Keep exact-set MCP fixture regression. |
| Plugin 1.0.4 | Fault/protection guidance wording | **MATCHED** | Manual review of edraw-ai-design-workflow, solar-fault-protection-engine and solar-project-engineering: wording requires verified network inputs/qualified review or explicitly denies inferring protection coordination from diagrams. Impact: No native short-circuit/protection solver claim was established by the reviewed wording. | Keep guidance/external-study wording explicit; do not promote grid studies to IMPLEMENTED until a validated native/external solver path exists. |

## Stale documentation/evidence hits
- old_skills_156: docs\ROADMAP_RC2_TO_V1_3.md:118 — - similarly named noncanonical ZIPs with 227 files / 156 skills are rejected, including one with SHA `f8bb22d2987f3a40c0dc70e4318f7019a8d216ab6ddeb056b4bafc6176f8696b` and stale `pars-tida.com` author metadata;
- old_caps_64_26_8: docs\source_review\FINAL_CHECKPOINT_2026-10-03.md:49 — - IMPLEMENTED: 64
- old_caps_64_26_8: docs\source_review\FINAL_CHECKPOINT_2026-10-03.md:50 — - FOUNDATION_ONLY: 26
- old_caps_64_26_8: docs\source_review\FINAL_CHECKPOINT_2026-10-03.md:51 — - NOT_IMPLEMENTED: 8
- old_mcp_49: docs\source_review\PAUSE_CHECKPOINT_2026-10-03.md:55 — Do NOT claim that the live Render service already exposes these 49 tools until an authorized deployment is performed and live tools/list is re-verified.
- old_caps_64_26_8: docs\source_review\PHASE8_BILL_CONSUMPTION_INTELLIGENCE_2026-10-02.md:224 — - NOT_IMPLEMENTED: 8
- old_skills_156: docs\source_review\PRE_UPGRADE_BASELINE.md:54 — - Extracted `vida-pvsolar-plugin-1.0.4-websites`: **227 files / 156 skills**, version **1.0.4**
- old_skills_156: docs\source_review\PRE_UPGRADE_BASELINE.md:81 — 3. PC-06 extracted plugin tree is 227 files / 156 skills and must not be confused with any separately verified package baseline.
- old_skills_156: docs\source_review\REPOSITORY_TRUTH_AUDIT.md:16 — | D:/vida-pvsolar/vida-pvsolar-plugin-1.0.4-websites | PLUGIN_SOURCE_CANDIDATE | Extracted 1.0.4 tree; 227 files / 156 skills on PC-06. Same version does not prove canonical package bytes. |
- old_skills_156: docs\source_review\REPOSITORY_TRUTH_AUDIT.md:37 — 2. Local extracted plugin 1.0.4 tree is 227 files / 156 skills and is not silently equivalent to the previously verified 230 / 159 ZIP package.
- old_mcp_49: docs\source_review\STAGE_G_PLUGIN_SYNC_2026-10-03.md:26 — The backend registry now reports 49 MCP tools.
- old_caps_64_26_8: docs\source_review\STAGE_J_CAPABILITY_RELEASE_SYNC_2026-10-03.md:16 — - IMPLEMENTED: 64
- old_caps_64_26_8: docs\source_review\STAGE_J_CAPABILITY_RELEASE_SYNC_2026-10-03.md:17 — - FOUNDATION_ONLY: 26
- old_caps_64_26_8: docs\source_review\STAGE_J_CAPABILITY_RELEASE_SYNC_2026-10-03.md:18 — - NOT_IMPLEMENTED: 8
- old_caps_64_26_8: docs\source_review\STAGE_J_CAPABILITY_RELEASE_SYNC_2026-10-03.md:77 — All 64 IMPLEMENTED features have:
- old_caps_64_26_8: docs\source_review\STAGE_L_RELEASE_COMMIT_PREP_2026-10-03.md:91 — - IMPLEMENTED: 64
- old_caps_64_26_8: docs\source_review\STAGE_L_RELEASE_COMMIT_PREP_2026-10-03.md:92 — - FOUNDATION_ONLY: 26
- old_caps_64_26_8: docs\source_review\STAGE_L_RELEASE_COMMIT_PREP_2026-10-03.md:93 — - NOT_IMPLEMENTED: 8
- old_mcp_49: release\acceptance.json:62 —       "output": "Generated registry documentation: 103 domain features, 317 numbered items, 145 master-engineering items, 256 professional-maturity items, 49 tools\n",
- old_no_3d: release\acceptance.json:1633 —       "limitations": "No physical 3D scene solver, terrain mesh ray tracing, module-level near-shading time series or shading-constrained layout optimizer is operational.",
- old_mcp_49: release\ACCEPTANCE_REPORT.md:89 — Static authoritative surface: **49 tools**, including **21/21 legacy tools**.
- old_mcp_49: release\ACCEPTANCE_REPORT.md:110 — | release_assets | PASS | Generated registry documentation: 103 domain features, 317 numbered items, 145 master-engineering items, 256 professional-maturity items, 49 tools  |

## Contract conclusions

- Runtime REST and generated OpenAPI are structurally matched in the current application.
- Runtime MCP registry, callable surface and current test fixtures are matched at 53 tools.
- The extracted PC-06 plugin tree is not a canonical package attestation and is classified STALE_PLUGIN until the immutable ZIP is independently verified.
- plugin_overlay is legacy/historical and must not be maintained as a second current plugin identity.
- Historical reports are retained as evidence, but active docs/release material must clearly distinguish historical counts from current truth.
- FOUNDATION_ONLY/NOT_IMPLEMENTED plugin wording must remain guidance-only and must not imply an operational native backend solver.

No plugin was published or mutated during this audit.
