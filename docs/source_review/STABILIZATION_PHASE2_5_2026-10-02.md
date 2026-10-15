# Vida PVSolar — Phase 2–5 Stabilization Review
Date: 2026-10-02
Scope: local working tree only
Branch: `vida-v1.1.0-rc2-hardening`
Rule: no deploy, no push/merge to main, no production DB modification, no research-repository deletion.

## Baseline and regression
- Starting baseline rechecked before changes: **240 passed, 0 failed, 1 warning**.
- Phase 5 targeted suite after stabilization: **20 passed, 0 failed, 1 warning**.
- Full suite after Phase 5 work: **247 passed, 0 failed, 1 warning**.
- Remaining warning is the existing Starlette TestClient / anyio BlockingPortal deprecation.

## Classification
| Area / files | Decision | Reason |
|---|---|---|
| `app/platform/pvlib_physics.py`, pvlib pin, solar-physics selector | **KEEP** | Clean Vida-owned adapter over pinned pvlib; no upstream source copied into Core. |
| `app/platform/solar_physics.py` pvlib path | **KEEP** | Explicit engine choice and provenance; downstream Vida power/loss contract preserved. |
| `app/platform/losses.py` and staged loss integration | **KEEP** | PRE_INVERTER_DC / POST_INVERTER_AC boundaries prevent obvious double counting and preserve clipping interaction. |
| `app/platform/models.py` loss boundary fields | **KEEP** | Backward-compatible default AUTO with explicit boundary override for unknown categories. |
| `app/platform/equipment.py` | **KEEP + EXTEND** | Typed module/inverter/battery records and parameter provenance are sound; Phase 5 added missing catalog/spec metadata. |
| `app/services/equipment_catalog.py` | **KEEP + FIX** | SQLite catalog is appropriate for local MVP; schema/version/alias/conflict metadata and migration columns were added. |
| `app/sql/equipment_catalog.sql` | **KEEP + EXTEND** | Revisioned normalized schema retained; v2 adds schema/migration version, dataset/import jobs, aliases, verification history and spec conflicts. |
| `app/main.py` read-only equipment routes | **KEEP** | Public catalog remains read-only; no ingestion endpoint was opened. |
| `app/platform/datasheets.py` | **REFACTOR/EXTEND completed** | Initial contract was too small; now carries document revision/hash/source priority/extraction/conflict metadata without binding to heavy OCR libraries. |
| `app/services/datasheet_pipeline.py` | **KEEP** | Enforces native text → table parser → isolated OCR fallback through adapters; no OCR package added to Core. |
| `app/services/equipment_ingestion.py` | **KEEP as internal foundation** | Controlled dataset/batch/job ingestion, immutable newer revisions, conflict recording/resolution, aliases, and freshness metadata; intentionally not public API. |
| generated feature/proof assets | **FIX completed** | They were stale against the authoritative registry; regenerated after capability changes. |
| research/download repositories | **KEEP OUTSIDE PRODUCT** | Source/reference material only; no code moved into runtime package. |
| current unknown temp/research files | **DO NOT REMOVE** | No deletion authorized and ownership/history is not fully established. |

## Phase 5 capability boundary
Implemented now as architecture/internal services:
- Datasheet document model with SHA-256, revision/date, parser metadata and source priority.
- Adapter contracts for native PDF text, table extraction, OCR fallback and structured parameter extraction.
- Equipment schema v2 metadata for effective/superseded revisions, ingestion timestamp and conflict state.
- Dataset source, import batch/job, manufacturer/model alias, verification-history and spec-conflict tables.
- Controlled internal ingestion with explicit `LEGACY_VERIFIED_SOURCE` support.
- Conflict resolution never upgrades a record directly to VERIFIED; it returns the record to UNVERIFIED pending independent verification.

Still **not implemented**:
- Automatic official manufacturer source resolver.
- Concrete PDF downloader/parser.
- Concrete table extraction engine.
- PaddleOCR or any other OCR runtime adapter.
- Source-specific CEC/SAM/PAN/OND/manufacturer bulk import adapters.
- Automatic current-catalog truth claims.
## Technical debt / next phase boundary
1. SQLite v2 is a local/catalog MVP, not an enterprise MDM system.
2. Existing source-type CHECK constraints from any hypothetical pre-v2 external DB would require an explicit table rebuild migration before accepting newly introduced source types; no production DB exists at the default local path in this audit.
3. Datasheet parsers must preserve page-level provenance and never silently overwrite conflicting specifications.
4. OCR should remain an optional service/adapter and should not become a transitive Core dependency.
5. Phase 6 should build Module↔Inverter and Battery↔Inverter compatibility on the catalog/provenance layer only after Phase 5 source adapters are sufficiently validated.

## Stop condition
Local stabilization and Phase 5 architecture/controlled-ingestion work completed. No deployment, push, merge, live Render change, production database change or repository cleanup was performed.
