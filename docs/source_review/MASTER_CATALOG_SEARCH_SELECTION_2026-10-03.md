# Stage A — Master Catalog Search & Selection

Date: 2026-10-03
Repository: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`

## Baseline

Repository-wide baseline before Stage A search work:

- 355 passed
- 0 failed
- 1 known Starlette/anyio warning

Stage A does not deploy, push main, merge main, mutate Render live, or mutate a Production database.

## Populated Master Catalogs

The local development catalogs are no longer schema-only.

Equipment catalog:

- PV modules: 21,536
- Inverters: 3,245
- Batteries/BESS: 11
- Total equipment records: 24,792

Universal Load Catalog:

- 230 load records
- 27 supported sectors

Legacy/reference records remain distinct from current VERIFIED records.
## Source and Status Semantics

Catalog status values:

- VERIFIED
- LEGACY_VERIFIED_SOURCE
- UNVERIFIED
- CONFLICTED
- DISCONTINUED
- OBSOLETE
- UNKNOWN

`verified_only=true` requires both current catalog status VERIFIED and verification status VERIFIED.

It does not silently include LEGACY_VERIFIED_SOURCE.

Generic engineering load/battery templates remain UNVERIFIED where stronger source evidence is absent.

No missing specification is synthesized. Unknown source values remain NULL/UNKNOWN.

## Ingestion

Operational internal ingestion support includes:

- CSV
- JSON
- Excel/XLSX
- PAN
- OND
- bundled SAM/CEC population
- official/manual seed records
- explicit field mapping
- immutable revision writes

PAN/OND readers intentionally retain raw keys/values. Unit/parameter semantics must be mapped explicitly rather than guessed.
## Search Contract

Shared search controls:

- query
- manufacturer
- model
- status
- verified_only
- source_type
- sort_by
- sort_direction
- limit
- offset

Module filters include:

- series
- power range
- technology/cell type
- efficiency range
- bifacial
- Voc/Vmp/Isc range
- max system voltage

Inverter filters include:

- series
- inverter type
- AC power range
- DC voltage
- phase
- MPPT count
- battery support
- grid-tied/off-grid/hybrid

Battery filters include:

- series
- chemistry
- nominal/usable kWh
- voltage architecture/range
- continuous power
- BMS protocol

Load filters include:

- sector/category/subcategory/device
- generic name/load type
- power range
- voltage/phase
- motor-only
- critical-only
## Search Safety and Normalization

Search is SQL-parameterized.

Literal wildcard characters are escaped before LIKE matching.

SQL-injection-like query text is treated as data.

Unicode text is NFKC-normalized, case-folded, and repeated separators/whitespace are normalized.

Manufacturer/model aliases are used only when an explicit alias record exists. No alias is invented.

Power expressions such as `620 W`, `50 kW`, and `15 kW` are parsed into engineering filters.

Battery expressions such as `10 kWh` are parsed into energy filters.

## Frontend Selector Contract

Every search response includes:

- id/catalog_id
- revision
- kind
- label
- subtitle
- badges
- key_specs
- verification
- catalog status
- source_type
- last_verified
- total/limit/offset/has_more

Every result set also includes the permanent:

`Custom / User Defined`

option.
## API

New API layer:

- GET /v1/catalog/health
- GET /v1/catalog/modules/search
- GET /v1/catalog/inverters/search
- GET /v1/catalog/batteries/search
- GET /v1/catalog/loads/search
- GET /v1/catalog/loads/taxonomy
- GET /v1/catalog/modules/{catalog_id}
- GET /v1/catalog/inverters/{catalog_id}
- GET /v1/catalog/batteries/{catalog_id}
- GET /v1/catalog/loads/{catalog_id}
- POST /v1/catalog/selection/pin
- POST /v1/catalog/custom/validate

Legacy /v1/equipment/* and /v1/loads/* routes remain present for backward compatibility.

Detail endpoints return the underlying catalog record including source/provenance structures.

## Project Selection

Catalog records and project selections remain separate.

A catalog selection is pinned by:

- kind
- catalog_id
- revision
- source_type
- verification
- selected_at
- snapshot

A later catalog revision does not silently rewrite an earlier project selection.

Custom/User Defined selections are validated as project-local input and do not mutate the master catalog.
## Example Runtime Queries

Validated against the populated local database:

- `Jinko 620 W` -> JinkoSolar JKM620N-66HL4M-BDV
- `Sungrow 50 kW` -> Sungrow SG50CX-P2
- `Deye 12 kW` -> Deye SUN-12K-SG05LP3-EU-SM2
- `3-phase pump 15 kW` -> Centrifugal Pump 15 kW 3-Phase
- `BYD HVM 10 kWh` -> BYD HVM 11.0 (11.04 kWh)

The BYD example uses an energy tolerance window rather than pretending that a 10.00 kWh model exists.

## Performance

Benchmark: 20 runs per case on the populated local SQLite databases.

After search indexes:

- Jinko 620 W module query: p50 157.82 ms, p95 185.73 ms
- Sungrow 50 kW inverter: p50 46.32 ms, p95 65.75 ms
- Deye 12 kW inverter: p50 44.59 ms, p95 59.38 ms
- BYD HVM 10 kWh battery: p50 18.94 ms, p95 32.51 ms
- 15 kW pump load: p50 10.20 ms, p95 12.63 ms
- module page, limit 50 offset 1000 sorted by power: p50 356.63 ms, p95 410.41 ms

PV-module free-text search remains the slowest local operation because partial text matching spans ~21.5k module rows. No FTS/ML-ranking claim is made.
## Tests

Focused Stage A coverage:

- normalized text search
- natural power/energy query parsing
- type-specific filters
- verified-only legacy exclusion
- pagination and deterministic sorting
- registered alias use
- wildcard literal handling
- SQL-injection text safety
- provenance-aware detail resolve
- Custom/User Defined no-mutation behavior
- revision pinning
- load taxonomy cascade
- API routes
- CSV/JSON/XLSX/PAN/OND source readers
- unknown values remain missing
- read-only import preview

Focused result:

**18 passed, 0 failed, 1 known warning**

Final repository-wide regression after Stage A:

**373 passed, 0 failed, 1 known warning**

`pip check`: no broken requirements.
`git diff --check`: no whitespace errors; only Windows LF→CRLF notices.

## Known Limitations

- no fuzzy/semantic ML ranking
- no FTS5 search index yet
- alias tables are explicit and may be sparsely populated
- SQLite is the local catalog/search implementation, not an enterprise MDM claim
- PAN/OND arbitrary external imports require explicit mapping
- generic engineering templates are not promoted to VERIFIED without evidence
