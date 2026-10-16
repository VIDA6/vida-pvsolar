# Vida PVSolar Engineering Intelligence Platform — Master Audit
Audit date: 2026-10-02
Scope: D:\vida-pvsolar
Mode: local audit and development only; no deploy, no push, no merge, no deletion.

## A. Current Project Architecture
The parent repository is the source of truth. Runtime code is under `app/`, with deterministic engineering services in `app/services/` and typed engineering contracts/workflows in `app/platform/`.
The runtime exposes FastAPI routes plus **28 MCP tools** (21 original + 7 added).
The current authoritative capability registry contains **52 IMPLEMENTED, 25 FOUNDATION_ONLY and 8 NOT_IMPLEMENTED** domain features (**85 total**).

Phase state after stabilization:
- Phase 0 Audit: substantially complete.
- Phase 1 Core cleanup: in progress; research/reference caches remain outside product scope and are not deleted.
- Phase 2 pvlib Core: operational bounded adapter for solar position and POA transposition.
- Phase 3 Loss Engine: operational staged PRE_INVERTER_DC / POST_INVERTER_AC model.
- Phase 4 Equipment Database: operational local SQLite catalog v2 with read-only public REST lookup.
- Phase 5 Datasheet Intelligence: typed architecture and controlled internal ingestion foundation completed; automatic PDF/OCR ingestion remains deferred.
- Phase 6 Compatibility Engine: module↔inverter and battery↔inverter compatibility implemented with typed evidence-bearing results, deterministic status aggregation, read-only APIs and catalog/explicit input modes. Grid AC remains foundation-only.
- Phase 7 Universal Load Catalog / Load Profile / Motor Starting Engine: implemented as a separate revisioned load catalog, timezone-aware deterministic profile engine, strict measured-profile input, basic bill calibration, connected-phase summary, motor-start event engine and Phase 6 inverter/BESS surge integration. Stochastic/building-stock adapters remain foundation-only.
- Phase 8 Bill / Consumption Intelligence: implemented with native-PDF-first ingestion, optional OCR-service boundary, Persian/Solar-Hijri normalization, field-level provenance including OCR bounding boxes, independent validation, explicit SQLite persistence/corrections, duplicate/overlap-aware consumption history, Phase 7 profile calibration bridge and evidence-only tariff/cost output. Live OCR runtime and smart-meter connectors remain foundation-only.

## B. Git Status
Repository: https://github.com/VIDA6/vida-pvsolar.git
Branch: `vida-v1.1.0-rc2-hardening`
HEAD observed during stabilization: `47587a9`.
Working tree is intentionally not clean because Phase 2–8 stabilization is local and uncommitted.
No branch switch, deploy, push, merge, production DB modification, live Render change or research-repository deletion was performed.
## C–H. Inventory, Duplicates, Licenses and Integration
The audit found large local research/reference/download trees, including repeated pvlib, PyPSA, solarfactors, PVsyst and SketchUp-related sources.
External repositories remain source/reference assets and are not copied wholesale into Vida Core.
Observed license decisions remain:
- Vida: MIT.
- pvlib: BSD-3-Clause → INTEGRATE as pinned dependency + Vida adapter.
- PySAM: BSD-3-Clause → ADAPT later through an isolated validated runtime.
- PyPSA: MIT → ADAPT later for network/microgrid studies.
- solarfactors: BSD-style → optional ADAPT after explicit bifacial model selection.
- CVXPY / Calliope: Apache-2.0 → optional bounded optimization/scenario adapters.
- topo-tessellate: GPL-3.0 → REFERENCE_ONLY/HIGH_RISK for the MIT Core.
- pvsyst_tools: setup metadata declares BSD 3-clause but no standalone license file was observed → REVIEW_REQUIRED; no source copied.

## I–N. Capability and Technical-Debt Findings
Current Core implements PV sizing, string/inverter checks, preliminary BESS sizing, PVGIS, roof plane fitting, packing, KML, finance, QA, deterministic PV/BESS simulation, staged loss accounting, bounded optimization, evidence/provenance, engineering packages and professional lifecycle records.
pvlib **is now an active pinned dependency** (`pvlib==0.16.1`) through `app/platform/pvlib_physics.py`; source code is not copied into Core.
The local equipment catalog is now implemented with typed PV module/inverter/battery records, immutable revisions, per-parameter provenance, schema versioning, aliases and conflict state.
Datasheet contracts now cover document SHA-256, revision/date, source priority, extraction method and page-level parameter provenance. The document pipeline enforces native text → table extraction → optional isolated OCR fallback through adapters.
Controlled equipment ingestion now records dataset source/freshness, import batch/job metrics, aliases and explicit spec conflicts. It is intentionally not a public endpoint.
Phase 6 adds temperature-aware module/string/inverter checks, battery-stack electrical/BMS/manufacturer-evidence checks, explicit blocker/warning codes, provenance-bearing results and read-only calculation endpoints. Missing critical electrical data cannot silently PASS.
Phase 7 adds a separate Universal Load Catalog, 27-sector taxonomy, 15-minute/hourly/daily/monthly deterministic profiles, exact 8760/8784 calendar axes, DST-safe time handling, measured-profile quality guards, profile aggregation, basic bill calibration, project phase/load summaries and a motor-start engine integrated with inverter surge kVA/kW/duration and optional battery peak power/current checks. ResStock is reference-only and no upstream schedule code was copied.
Phase 8 adds native-PDF-first bill ingestion, optional isolated OCR, Persian/Arabic and Solar-Hijri normalization, field-level provenance with OCR bounding boxes, independent cross-field validation, explicit audit persistence/corrections, duplicate/overlap-aware consumption history, Phase 7 calibration integration and evidence-only tariff/cost output. Parse/analyze remains read-only unless the explicit persist endpoint is used.

Major remaining gaps include automatic official-source resolution, utility-specific datasheet/bill adapters, geometric semantic table extraction, bundled live OCR runtime, current manufacturer catalog ingestion, full pvlib DC/inverter/IAM/spectral chain, stochastic load generation, ResStock/ComStock/EnergyPlus/OpenStudio runtime adapters, smart-meter/AMI connectors, regulated tariff engine/database, advanced degradation/LCOS, physical 3D shading, full bifacial/tracker engine, terrain-aware layout, cable routing optimization, SAM/PVsyst execution validation, generic microgrid EMS and complete report/rendering stack.
## Test Evidence
Pre-change stabilization baseline: **240 passed, 0 failed, 1 warning**.
Phase 5 targeted suite after changes: **20 passed, 0 failed, 1 warning**.
Full regression after Phase 5: **247 passed, 0 failed, 1 warning** in the local environment.
Phase 6 full regression: **276 passed, 0 failed, 1 warning**.
Phase 7 focused/API suite: **33 passed, 0 failed, 1 warning** before the final unit-extension pass.
Phase 7 final full regression: **310 passed, 0 failed, 1 warning**.
The remaining warning is the existing Starlette TestClient deprecation of `anyio.abc.BlockingPortal`; it is not a test failure.

## Current Implementation Order
1. Preserve the current Phase 2 pvlib adapter and benchmark/extend only through Vida-owned typed wrappers.
2. Preserve staged loss boundaries and add physical loss models without double counting.
3. Keep SQLite equipment catalog as the local MVP; do not migrate to PostgreSQL yet.
4. Complete concrete official-source/PDF/table/OCR adapters and source-specific equipment import adapters under the Phase 5 contracts.
5. Preserve the implemented Phase 6 Module↔Inverter and Battery↔Inverter compatibility engine; extend manufacturer/BMS evidence without weakening provenance or critical-spec rules.
6. Preserve the implemented Phase 7 Universal Load Catalog / Load Profile / Motor Starting Engine; extend stochastic/building-stock adapters only with explicit provenance/license boundaries.
7. Preserve the implemented Phase 8 Bill / Consumption Intelligence engine; proceed next to Phase 9 GIS / Site Intelligence / Solar Resource / Site Suitability only after final regression/hygiene remains green.
8. Continue GIS/site intelligence, 3D layout/shading/stringing/cables/BOS, BESS/reliability, optimization, finance/EPC/BOQ, external validation, SketchUp/CAD/BIM and analytics/reporting in the defined order.

## Immediate Rule
Do not copy external repositories into Vida Core. Use DEPENDENCY, ADAPTER, REIMPLEMENT or REFERENCE deliberately and keep source, license, exact function/file, reason and integration method traceable.


## Phase 8 Bill / Consumption Intelligence

Phase 8 adds native-first bill document ingestion, optional OCR service contracts, Persian/Arabic normalization, evidence-bearing field extraction, validation/confidence/review logic, separate SQLite audit storage, duplicate/overlap-aware consumption history, evidence-only tariff extraction and Phase 7 monthly load-profile calibration integration.

The Phase 8 capability promotion is **8 IMPLEMENTED + 2 FOUNDATION_ONLY**, moving the registry to **52 IMPLEMENTED / 25 FOUNDATION_ONLY / 8 NOT_IMPLEMENTED = 85 total**.

Focused Phase 8 regression after completion of ingestion/parser/history/storage/API/interval-contract coverage: **45 passed, 0 failed, 1 known Starlette warning**.

Known Phase 8 gaps remain explicit: bundled live OCR runtime, utility-specific production parsers, exhaustive bill layouts, smart-meter connectors, tariff database, utility APIs, automatic bill retrieval, ML field extraction and human-review frontend.

Detailed evidence: docs/source_review/PHASE8_BILL_CONSUMPTION_INTELLIGENCE_2026-10-02.md.

Phase 8 final full regression: **355 passed, 0 failed, 1 warning**. `pip check`: no broken requirements. `git diff --check`: no whitespace errors; LF/CRLF notices only.

## Canonical continuation instruction — 2026-10-03

The complete continuation specification is stored at:

`docs/source_review/VIDA_PVSOLAR_DEVELOPMENT_CONTINUATION_2026-10-03.md`

This document defines the authoritative A→K continuation order, capability-truth rules, and the explicit no-deploy/no-push-main/no-merge-main/no-Render-live/no-Production-DB constraints for the current development continuation.

## Stage A — Master Catalog Search & Selection

Implemented and stabilized on 2026-10-03.

Detailed evidence:
`docs/source_review/MASTER_CATALOG_SEARCH_SELECTION_2026-10-03.md`

The local catalogs are populated and Stage A adds parameterized multi-catalog search/filtering, deterministic pagination, frontend selector contracts, provenance-aware detail, Custom/User Defined selection and revision-pinned project selection.

## Phase 9 — GIS / Site Intelligence / Solar Resource / Site Suitability

Implemented and focused-test green on 2026-10-03.

Detailed evidence:

`docs/source_review/PHASE9_GIS_SITE_INTELLIGENCE_2026-10-03.md`

Phase 9 provides CRS-safe geometry, usable-area calculation, PVGIS/user/measured solar-resource normalization, terrain/site aggregation, DesignConditions integration and transparent hard/soft site-suitability evaluation. Earth Engine solar-resource queries remain explicitly FOUNDATION_ONLY.

## Stage C — SolarSanj Integration

Implemented and focused-test green on 2026-10-03.

Detailed evidence:

`docs/source_review/STAGE_C_SOLARSANJ_INTEGRATION_2026-10-03.md`

SolarSanj now uses the shared Integration Core with HMAC authentication, replay protection, idempotent incoming-request storage, explicit engineering readiness/blockers, revision-pinned catalog mapping and ProjectIntakeDraft conversion.

## Stage D — Pars Energy Integration

Implemented and focused-test green on 2026-10-03.

Detailed evidence:

`docs/source_review/STAGE_D_PARS_ENERGY_INTEGRATION_2026-10-03.md`

Pars Energy reuses the same HMAC-authenticated idempotent Integration Core as SolarSanj, preserves cross-system correlation IDs and maps intake into ProjectIntakeDraft. CRM entities are intentionally FOUNDATION_ONLY typed contracts rather than an operational CRM claim.

## Stage E — TSETMC Market Integration

Implemented and focused-test green on 2026-10-03.

Detailed evidence:

`docs/source_review/TSETMC_MARKET_INTEGRATION_2026-10-03.md`

The HAR was reviewed read-only and sanitized. Market data uses provider-scoped instruments, Decimal-safe append-only daily snapshots, explicit stale/failure states, daily reporting and protected manual refresh. Production scheduling remains FOUNDATION_ONLY and was not deployed.

## Stage F — PVsyst PAN / OND Validation

Verified and focused-test green on 2026-10-03.

Detailed evidence:

`docs/source_review/PVSYST_PAN_OND_VALIDATION_2026-10-03.md`

PVsyst 8.1.4.48838 is installed locally. Vida's implemented capability remains the PAN/OND parser-to-catalog-to-selector-to-compatibility bridge; native PVsyst execution is intentionally not claimed. Official/PAN conflicts use the existing equipment_spec_conflict workflow and are never silently overwritten.

## Canonical Plugin Baseline Update — 2026-10-03

The previous v5.10.7 plugin baseline is superseded.

Canonical source for future Plugin Sync:

`vida-pvsolar-plugin-1.0.2.zip`

Verified metadata:

- version: 1.0.2
- display name: Vida PVSystems Expert
- app ID: asdk_app_6abeed03067c819186d53bd026262cac
- internal name: dev-6abeed03067c819186d53bd026262cac
- skills: 156
- MCP: https://vida-pvsolar.onrender.com/mcp
- ZIP SHA-256: 08402b0b2d78090411b1c4fe81b32ed60575bdb2c000e470eefed45d1dbfca73
- canonical icon: assets/vida-pvsolar-logo-v5101.png

Detailed evidence:

`docs/source_review/PLUGIN_BASELINE_1.0.2_2026-10-03.md`

If source changes during Stage G, bump the plugin version and generate a new hash.


## Stage G — Plugin Sync / MCP Truth Alignment — 2026-10-03

Reviewed plugin baseline is now the user-supplied final package `vida-pvsolar-plugin-1.0.4-websites(4).zip`.

Verified package facts:
- version: 1.0.4
- display name: Vida PVSystems Expert
- internal name: dev-6abeed03067c819186d53bd026262cac
- App ID: asdk_app_6abeed03067c819186d53bd026262cac
- skills: 159
- newly added plugin-only routing skills: adobe-creative-workflow, autocad-pv-workflow, writing-style
- MCP: https://vida-pvsolar.onrender.com/mcp
- homepage / websiteURL: https://solarsanj.ir
- corporate URL: https://pars-tida.ir
- ZIP SHA-256: a38375ea2a31ea14f1765e9709e2931bfb9084656f981546ff729494992039a4
- final package validation: 230 files, 159 skills, all JSON documents parse, ZIP integrity passes
- `.app.json` is intentionally minimal and contains only the Vida app mapping to `asdk_app_6abeed03067c819186d53bd026262cac`
- compared with the previous upload-fix baseline, only `.app.json`, `plugin.json`, and `.codex-plugin/plugin.json` changed; MCP endpoint and internal plugin identity remain unchanged
- author URL in the final manifest is `https://pars-tida.ir`; website/homepage remains `https://solarsanj.ir`

The final plugin package preserves identity and MCP routing. Its high-level SolarSanj/TSETMC/PVsyst wording remains advisory and must continue to be runtime-gated against the backend capability registry. The earlier non-published 1.0.5 truth-sync candidate is historical/superseded and is not the current baseline. No plugin publication occurred.

Backend MCP exposure was expanded locally from 28 to 49 registered tools. New exposure covers bounded Master Catalog read/select, CRS-safe GIS/site analysis, Integration Core read paths, persisted TSETMC reads/fetch and read-only PAN/OND catalog-record preparation.

Targeted Stage G regression: 59 passed, 0 failed, 1 known Starlette/AnyIO deprecation warning.

Detailed evidence:
`docs/source_review/STAGE_G_PLUGIN_SYNC_2026-10-03.md`

## Stage H — GitHub / Render Inspection — 2026-10-03

Inspection only; no push/deploy/config mutation.

- development branch: `vida-v1.1.0-rc2-hardening`, HEAD `47587a9`, ahead of its remote by 2
- Render service: `vida-pvsolar`
- Render branch: `main`
- auto-deploy: enabled on commit
- live commit: `99ac22e6f668159787efc2f51677ecb0eb3dfb03`
- latest health logs repeatedly return `GET /health 200 OK`
- current local A-G tree is not the deployed production tree
- no tracked file >10 MB; several large plugin audit archives are untracked and must not be staged accidentally
- no embedded literal credential was identified in the changed/new source set

Detailed evidence:
`docs/source_review/STAGE_H_GITHUB_RENDER_INSPECTION_2026-10-03.md`

## Stage I — Supabase / PostgreSQL Architecture — 2026-10-03

Supabase connector returned no projects. No project or database was created or modified.

A migration architecture was prepared for equipment, loads, bills, integrations and TSETMC data with:
- immutable composite revision keys preserved
- JSON text -> jsonb
- timestamps/dates normalized
- Decimal market values -> numeric
- explicit FK/index/delete behavior
- private `vida_core` system-of-record schema
- future opt-in `vida_api` surface
- explicit GRANT + RLS for any exposed Data API object
- shadow-read, validation and rollback phases
- SQLite remains the default active backend until a verified PostgreSQL provider exists

Detailed evidence:
`docs/source_review/STAGE_I_SUPABASE_POSTGRES_ARCHITECTURE_2026-10-03.md`
