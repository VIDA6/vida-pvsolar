# Vida PVSolar Roadmap — RC2 Hardening → v1.2 Engineering → v1.3 BESS / Electrical

Date: 2026-10-03

This roadmap is an implementation requirement. Status labels describe the current repository truth and do not imply production readiness.

## RC2 HARDENING

### 1. Production Persistence / PostgreSQL-Supabase
Current status: FOUNDATION IMPLEMENTED; production cutover not performed

Current evidence:
- SQLite remains the active application persistence backend for equipment, loads, bills, integrations and market data.
- A provider-selection/readiness boundary is operational, and production can require durable persistence fail-closed.
- Psycopg 3 is declared and validated; a canonical PostgreSQL provider/migration runner exists.
- A generated private `vida_core` schema preserves the current 33 SQLite source tables plus migration metadata and 25 declared indexes, with explicit date/timestamptz/jsonb/boolean/numeric mappings.
- `vida_core` and reserved `vida_api` default privileges are deny-by-default; CI PostgreSQL validation is wired for migration idempotency and schema verification.
- No live Supabase project/cutover, domain-repository PostgreSQL read/write migration, real RLS deployment or rollback exercise has been performed.

Required implementation:
- repository/storage abstraction for every persistent domain;
- PostgreSQL provider with explicit transaction semantics and typed Decimal/date/jsonb handling;
- migration tooling and deterministic SQLite→PostgreSQL parity fixtures;
- private `vida_core` schema and opt-in `vida_api` exposure;
- explicit GRANT/RLS policy tests;
- health/readiness reporting and rollback/shadow-read support;
- production migration runbook and backup/restore verification.

Exit gate:
- all persistence tests pass against PostgreSQL;
- migration parity proven on deterministic fixtures;
- no production route depends on local SQLite paths;
- RLS/grants and service-role boundaries validated.

### 2. OAuth + RBAC + MCP Security
Current status: IMPLEMENTED locally; production identity-provider promotion not performed

Current evidence:
- production configuration fails closed unless OIDC is configured with HTTPS issuer/JWKS/resource URLs;
- signed JWT validation enforces configured asymmetric algorithms, issuer, audience, expiry and JWKS key selection;
- runtime roles are `VIEWER`, `ENGINEER`, `MANAGER` and `ADMIN`; legacy `operator` claims normalize to `MANAGER`;
- REST enforces scope + role and resource ownership for object-scoped bill/integration routes;
- all 53 MCP tools have an explicit deny-by-default READ/ENGINEERING/WRITE/ADMIN policy;
- MCP SDK authentication publishes RFC 9728 protected-resource metadata and validates the intended MCP resource;
- valid but underprivileged MCP tool calls receive HTTP 403 `insufficient_scope` before JSON-RPC execution, with in-protocol middleware retained as defense in depth;
- `vida_resources` grants support exact and namespace-wildcard resource authorization;
- SolarSanj/Pars Energy webhooks remain isolated HMAC-authenticated exact-route service boundaries;
- security authorization decisions emit structured audit events without logging raw tokens;
- `scripts/verify_oidc_metadata.py` verifies external authorization-server metadata for Authorization Code, `code` response type, HTTPS endpoints and PKCE `S256`.

Remaining deployment boundary:
- no production IdP metadata or live user/service claims have been verified against Render;
- IdP-side refresh-token/revocation/session policy remains provider configuration rather than Vida resource-server code;
- production promotion must run the OIDC metadata verifier and negative live authorization smoke tests.

Exit gate:
- production cannot start in insecure anonymous mode;
- all exposed MCP tools remain covered by the explicit policy matrix;
- external IdP metadata verifies Authorization Code + PKCE S256;
- live production smoke proves 401 unauthenticated, 403 insufficient scope/resource and successful authorized calls without token leakage.

### 3. Unify External Integration Core
Current status: IMPLEMENTED locally; stale worktree cleanup is housekeeping only

Current evidence:
- SolarSanj, current Pars Energy and the historical private-provider compatibility path use one canonical Integration Core model, while provider-specific translation now remains outside the public runtime;
- the public `POST /v1/integrations/pars-energy/requests` endpoint authenticates exactly once and accepts only the canonical Integration Core contract;
- provider-specific legacy translation/screening is isolated behind the private integration boundary and is not part of public Vida;
- historical compatibility behavior remains privately testable while public responses use only the canonical contract;
- incomplete intake is persisted as `NEEDS_INFORMATION` with explicit blockers rather than fabricated site/load data;
- replay and same-key/different-payload conflict behavior are shared and regression-tested.

Remaining housekeeping:
- stale provider-specific worktree/copies are not sources of truth and remain excluded from the public release.

Exit gate:
- one canonical public route, one HMAC implementation, one idempotency/persistence path and a private compatibility boundary. **Met locally.**

### 4. Release provenance = actual deployed commit
Current status: IMPLEMENTED locally; production promotion not performed

Current evidence:
- `app/build_info.py` resolves explicit build metadata with Render/GitHub runtime fallbacks without invoking Git in production;
- `/health` and MCP `get_backend_status` expose non-secret source commit, branch, build ID and build timestamp provenance;
- Docker accepts and embeds `VIDA_GIT_SHA`, `VIDA_GIT_BRANCH`, `VIDA_BUILD_ID` and `VIDA_BUILD_TIMESTAMP`, and carries an OCI revision label;
- GitHub Docker validation builds with `GITHUB_SHA` and asserts both HTTP and MCP report that exact commit;
- release acceptance records local, CI, GitHub and Render provenance states separately;
- `scripts/verify_live_provenance.py` fails closed when the live reported commit is missing or differs from the intended release SHA;
- generated release JSON validity is regression-tested.

Remaining deployment boundary:
- production Render still runs the older main-branch commit until a separately authorized deployment occurs;
- production is not considered promoted until live `/health` reports the exact expected commit SHA.

Exit gate:
- after an authorized deployment, run the live provenance verifier against the intended commit; any mismatch is a deployment failure.

### 5. Plugin 1.0.4 sync
Current status: CANONICAL 1.0.4 ZIP INDEPENDENTLY VERIFIED LOCALLY; backend sync contract IMPLEMENTED; live deployment separate

Verified canonical plugin baseline:
- canonical file: verified local Vida plugin 1.0.4 ZIP; private filesystem location intentionally omitted from public documentation;
- version 1.0.4;
- 159 skills;
- 230 package files;
- SHA-256 `a38375ea2a31ea14f1765e9709e2931bfb9084656f981546ff729494992039a4`;
- App ID `asdk_app_6abeed03067c819186d53bd026262cac`;
- MCP `https://vida-pvsolar.onrender.com/mcp`;
- homepage / website `https://solarsanj.ir`;
- public author/homepage metadata uses the approved public Vida web identity;
- ZIP integrity and manifest parsing PASS.

Current evidence:
- `app/plugin_compatibility.py` publishes a versioned plugin/backend compatibility contract and never treats plugin text as proof of live backend capability;
- `/v1/plugin/context` separates declared package identity, backend source compatibility and deployment verification;
- `scripts/verify_plugin_backend_sync.py` is the single canonical validator for ZIP identity plus exact backend surface;
- the canonical ZIP above independently PASSes SHA/file-count/skill-count/version/App-ID/MCP/public-web-identity checks;
- similarly named noncanonical ZIPs with 227 files / 156 skills are rejected, including one with SHA `f8bb22d2987f3a40c0dc70e4318f7019a8d216ab6ddeb056b4bafc6176f8696b` and stale private-provider author metadata;
- backend source compatibility remains tied to the exact 53-tool MCP registry and feature registry rather than plugin prose;
- runtime context correctly reports that package bytes are not verified **by the running backend itself**; local ZIP verification and runtime capability verification are separate evidence;
- release compatibility remains `deployment.verified=false` until the intended backend commit is live.

Exit gate:
- canonical plugin package identity is independently verified locally: **met**;
- deployed backend `/health`, `/capabilities`, `/v1/plugin/context` and MCP `tools/list` must still report the intended commit/capability surface after an authorized deployment.

## v1.2 ENGINEERING

### 6. 3D Layout + Shading
Current status: PARTIAL OPERATIONAL — direct 3D shading IMPLEMENTED; 3D layout optimization FOUNDATION ONLY

Current evidence:
- 2D/planar roof fitting, packing, CRS-safe GIS and obstacle/site contracts remain operational;
- `app/platform/solar_geometry_3d.py` defines typed local-metric ENU 3D mesh/module/horizon contracts and bounded workload limits;
- `app/services/shading_3d.py` evaluates caller-supplied triangle meshes with Möller–Trumbore direct-beam ray tracing, module-surface sampling and weighted shade summaries;
- polygon obstacles can be extruded into 3D meshes without fabricated heights, and horizon masking is kept separate from near-object hits;
- `app/platform/layout3d.py` projects existing metric 2D module footprints onto an explicit fitted roof plane and creates deterministic shade samples;
- shade-threshold candidate selection exists, but it is not a joint geometric/electrical optimizer;
- REST exposes bounded projection/direct-shading endpoints and MCP exposes `layout_project_3d` plus `shading_obstacle_scene_3d`;
- golden tests cover ENU sun-vector convention, full/half/clear occlusion, horizon blocking, front-face semantics, obstacle extrusion and shading-threshold selection.

Remaining implementation:
- automatic roof/terrain mesh reconstruction from DEM/DSM/SketchUp sources;
- diffuse-sky obstruction and ground-view-factor treatment for arbitrary 3D scenes;
- full-year sampling scheduler and loss integration;
- shading-constrained 3D layout/row-spacing optimizer tied to setbacks, access paths and string/electrical rules;
- SketchUp import/export adapter remains a separate host-assisted integration;
- broader benchmark corpus against surveyed scenes / trusted engineering tools.

### 7. Tracker + Bifacial
Current status: IMPLEMENTED within bounded model scope

Current evidence:
- `app/platform/tracker_bifacial.py` owns typed tracker/bifacial contracts and explicit provenance inputs such as albedo source;
- `app/services/tracker_bifacial.py` wraps `pvlib.tracking.singleaxis` with explicit axis tilt/azimuth, max angle, GCR, cross-axis tilt and backtracking;
- below-horizon state is explicit rather than returning fabricated orientation;
- bifacial irradiance uses `pvlib.bifacial.infinite_sheds.get_irradiance` with front/rear POA, adjacent-row shading, albedo, IAM, bifaciality and rear structure/transmission factors;
- `poa_global_w_m2` is validated as front plus effective rear contribution, and the near-shading adapter rejects `ARRAY_ROW` to prevent applying adjacent-row shading twice;
- REST exposes `/v1/tracker/orientation` and `/v1/bifacial/infinite-sheds`; MCP exposes `tracker_singleaxis` and `bifacial_infinite_sheds`;
- tests cover backtracking, night state, effective rear identity, Hay-Davies basis, tracker/bifacial angle alignment and double-count rejection.

Remaining boundaries:
- tracker stow, wind protection, slew-rate and manufacturer controller constraints are not modeled;
- infinite-sheds assumes parallel infinitely long rows on level ground and is not a substitute for arbitrary 3D terrain/obstacle shading;
- electrical mismatch from nonuniform front/rear shading remains separate;
- full annual yield/loss integration and a larger cross-tool validation dataset remain future work.

### 8. Automatic Datasheet Intelligence
Current status: NOT IMPLEMENTED end-to-end

Current evidence:
- typed datasheet document/extraction/provenance models exist;
- native PDF text and optional isolated OCR orchestration exist;
- controlled CSV/JSON/XLSX/PAN/OND ingestion exists;
- no automatic official-source resolver/fetcher/table extraction/OCR-backed equipment ingestion pipeline.

Required implementation:
- manufacturer/source resolver with domain allowlists and provenance;
- safe PDF fetch and immutable document hashing;
- native text/table extraction and OCR fallback;
- equipment-type schema mapping;
- confidence/conflict workflow;
- automatic comparison against existing catalog revisions;
- human review gate for ambiguous/conflicting fields.

## v1.3 BESS / ELECTRICAL

### 9. Battery Degradation + LCOS
Current status: NOT IMPLEMENTED

Required implementation:
- calendar and cycle degradation models;
- temperature/DoD/C-rate dependent throughput accounting where supported by evidence;
- SOH evolution and replacement thresholds;
- lifecycle replacement schedule;
- LCOS with explicit CAPEX/OPEX/replacement/residual assumptions;
- sensitivity and uncertainty outputs.

### 10. DC-coupled / Multi-bank BESS
Current status: NOT IMPLEMENTED

Required implementation:
- explicit AC-coupled and DC-coupled topology models;
- multiple independent storage banks;
- per-bank SOC/power/efficiency/availability constraints;
- DC/DC and hybrid-inverter limits;
- dispatch energy-balance identities and regression tests.

### 11. Microgrid EMS
Current status: NOT IMPLEMENTED

Required implementation:
- source/load/storage/generator topology;
- deterministic rule-based EMS baseline;
- grid-connected/islanded state machine;
- reserve/black-start/load-shed priorities;
- generator constraints and fuel model;
- forecast-aware optimization adapter later, without replacing deterministic safety logic;
- command architecture must remain simulation-only until explicit plant-control security is designed.

### 12. Grid / Short-circuit / Protection Studies
Current status: FOUNDATION ONLY

Current evidence:
- typed StudyRequest/StudyResult/Topology/Transformer/ProtectionDevice contracts exist.
- tests explicitly require study results to remain NOT_CHECKED without a validated solver.

Required implementation:
- network model and per-unit/base handling;
- load flow / voltage rise;
- short-circuit calculation;
- protection-device and coordination model;
- reactive power / PF / grid-code checks;
- harmonics architecture and validated solver adapter;
- grounding/lightning kept separate unless a validated domain model is added;
- PyPSA or another solver must be isolated behind typed adapters and validated before promotion.

## Release order and hard gates

RC2 hardening items 1–5 are prerequisites for production promotion.
v1.2 items 6–8 may be developed after hardening is green.
v1.3 items 9–12 follow with explicit regression and model-validation evidence.

No item may be promoted to IMPLEMENTED solely because a data model, research repository, desktop installation or documentation exists.
