# Phase 21 — Final Test Program

Date: 2026-10-05

## Environment health

Main environment:
- Python 3.12.10
- `.venv-pc06`
- `pip check`: No broken requirements found.

Pandapipes environment:
- Python 3.12.10
- `.venv-pandapipes`
- `pip check`: No broken requirements found.

The isolated pandapipes environment was not merged into the main environment.

## Targeted regression program

Required Phase 21 targeted groups were executed across:
- capability registry
- feature semantics
- MCP wiring
- security policy matrix
- Phase 17 input boundaries
- platform security
- geospatial facade
- site intelligence
- rooftop intelligence
- layout/shading/tracker/bifacial
- equipment catalog
- catalog selection
- evidence/confidence normalization
- document intelligence
- datasheet parameter extraction
- diagram API
- engineering pipeline
- reproducibility contract
- capacity expansion foundation
- oemof storage/transfer investment
- M&V
- Phase 18 goldens
- plugin/backend synchronization

Final targeted result:
- 287 passed
- 0 failed
- 9 warnings
- 141.18s

One stale public-error expectation was discovered during the first targeted pass:
- Earth Engine solar resource correctly raises `EARTH_ENGINE_SOLAR_RESOURCE_NOT_IMPLEMENTED`.
- Phase 17 public-error sanitization originally hid that safe machine-readable code.
- The code was added to the explicit public error-code whitelist.
- Sanitization remained whitelist-based; it was not loosened.

## Generated artifact determinism

The canonical release generator was executed twice.

Hash comparison for generated release/document artifacts returned:

`GENERATOR_DRIFT=`

Meaning: no generated artifact changed between the two canonical runs.

Source-usage and implementation registers were present and nonempty.

Registry/plugin/policy parity after generator:
- 21 passed
- 0 failed
- 1 warning

## Full project regression

A clean full-suite execution on the current working-tree snapshot completed:

- **1161 passed**
- **0 failed**
- **18 warnings**
- **412.36s**

This becomes the official full-regression baseline for the current working tree.

Previous official baseline before Phase 21:
- 962 passed
- 0 failed
- 14 warnings

Suite-size change versus that baseline:
- +199 collected/passed tests
- no new failures

The earlier 932-pass baseline remains historical only.

## Warning classification

18 warnings:
- 1 Starlette TestClient / anyio BlockingPortal deprecation warning
- 17 oemof.solph FutureWarnings related to backward-compatible `max` versus `maximum` behavior

No warning was treated as a correctness pass/fail substitute.

## Final registry state

Domain features:
- total: 172
- IMPLEMENTED: 119
- FOUNDATION_ONLY: 39
- HOST_REQUIRED: 3
- EXTERNAL_CREDENTIAL_REQUIRED: 2
- NOT_IMPLEMENTED: 9

MCP:
- tools: 64
- policies: 64
- missing policies: 0
- extra policies: 0

## Repository safety review

Branch:
`vida-v1.1.0-rc2-hardening`

HEAD:
`2e24c479a37716cb4de8f7fa9e942bf28c1948aa`

Working tree intentionally remains dirty:
- status entries: 335
- tracked modified: 68
- untracked: 267

No destructive cleanup was performed.

Not performed:
- no `git clean`
- no `git reset --hard`
- no push
- no merge
- no deploy
- no plugin publish
- no production DB/Supabase mutation
- no secret rotation
- no billing/account mutation

## Phase 21 conclusion

Phase 21 is COMPLETE.

The current backend working tree has:
- healthy main and pandapipes dependency environments;
- zero targeted failures;
- zero full-suite failures;
- deterministic generated release assets;
- exact MCP tool/policy parity;
- explicit preserved WIP state.
