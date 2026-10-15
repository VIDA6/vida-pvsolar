# Phase 21 — Final Test Program

Date: 2026-10-05

## Environment health

Main environment:
- Python 3.12.10
- `.venv-pc06\Scripts\python.exe -m pip check`
- result: No broken requirements found

Isolated pandapipes environment:
- Python 3.12.10
- `.venv-pandapipes\Scripts\python.exe -m pip check`
- result: No broken requirements found

The pandapipes environment remains isolated and was not merged into the main environment.

## Required targeted regression

The final required targeted engineering/security/API/registry set completed with:

- 287 passed
- 0 failed
- 9 warnings
- 141.18s

Warnings were existing non-failing deprecations:
- Starlette TestClient / anyio BlockingPortal alias;
- oemof.solph legacy `max` versus `maximum` FutureWarnings.

## Generated-artifact drift validation

The canonical release generator was executed twice against the same working tree.

Validated generated artifacts remained hash-stable between runs.

Result:
- generated-artifact drift: zero
- registry/plugin/security parity: 21 passed / 0 failed / 1 warning

After the Phase 21 GIS packing fix, release assets were regenerated again and the affected
registry/plugin/GIS/rooftop/golden regression group completed with:

- 41 passed
- 0 failed
- 1 warning

## Phase 21 regression found and fixed

The complete-suite gate exposed a real numerical layout issue.

### Symptom

A known metric roof with exact setback/exclusion geometry could lose valid module rows/columns after
the true-scale layout path performed a projected-CRS -> WGS84 -> UTM round-trip.

The effect occurred only at mathematically coincident packing boundaries and was caused by floating-
point CRS/rotation noise, not by an engineering setback rule.

### Fix

`app/services/gis.py::true_scale_layout` now reuses the canonical Vida `_metric_context` directly:

- projected metre input is packed directly in that metric frame;
- geographic/non-metre input is transformed once into the canonical metric working frame;
- module polygons are transformed back to the requested input CRS only after packing.

`app/services/roof.py::pack_modules` applies a 1 micrometre containment tolerance:

`eps = 1e-6 m`

The tolerance exists only to absorb floating-point transform/rotation noise. It is far below a
meaningful engineering setback/exclusion distance.

Affected golden/GIS/rooftop regression after the fix:
- 26 passed
- 0 failed

## Final complete regression

A complete `pytest -q -x` run reached 100% with no failure, therefore `-x` did not shorten or
exclude any test.

Confirmation run from this session:
- 1161 passed
- 0 failed
- 18 warnings
- 433.00s

A separate final run recorded in the canonical Phase 22 report reached the same test/warning counts:
- 1161 passed
- 0 failed
- 18 warnings
- 412.36s

The count agreement across independent complete runs is the authoritative result.

The new official full-suite baseline is:

**1161 passed / 0 failed / 18 warnings**

This supersedes the prior official baseline:
- 962 passed / 0 failed / 14 warnings

## Final capability / tool counts

Generated registry:
- 172 domain features
- 119 IMPLEMENTED
- 39 FOUNDATION_ONLY
- 3 HOST_REQUIRED
- 2 EXTERNAL_CREDENTIAL_REQUIRED
- 9 NOT_IMPLEMENTED

MCP:
- 64 tools
- 64 explicit policies

Legacy/program matrices:
- 317 numbered items
- 145 Master Engineering items
- 256 Professional Maturity items

## Repository safety review

Final observed repository state:
- branch: `vida-v1.1.0-rc2-hardening`
- HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- total dirty status entries: 338
- tracked changed entries: 68
- untracked entries: 270
- staged entries: 0
- unmerged/conflicted paths: 0

Focused `git diff --check` completed without whitespace-error failure.

Git emitted Windows LF/CRLF conversion notices on existing working-copy files. Those are line-ending
warnings, not merge conflicts or diff-check failures.

No push, merge, deploy, plugin publish, production database mutation, account/billing operation or
secret rotation was performed.

The dirty working tree is intentional WIP and must not be cleaned destructively.
