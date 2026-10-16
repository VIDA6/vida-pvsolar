# PRE-UPGRADE BASELINE — Current WIP Safety Snapshot

Generated: 2026-10-04T06:30:30.314660+00:00

> **Baseline kind: CURRENT_WIP_BASELINE.** The repository already contained uncommitted production-hardening and Phase H work before this master audit prompt was applied. This document intentionally does not pretend to be a pristine historical snapshot.

## Repository truth

- Authoritative root: `D:\vida-pvsolar`
- Branch: `vida-v1.1.0-rc2-hardening`
- HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- origin hardening: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- origin/main: `99ac22e6f668159787efc2f51677ecb0eb3dfb03`
- Divergence vs origin/main: **5 ahead / 0 behind**
- Tracked files: **316**
- Git status rows: **96**
- Untracked rows: **51**
- Version: **1.1.0-rc2**

## Runtime baseline

- System Python: **3.14.7**
- Validation venv: **Python 3.12.10**
- Environment drift found: `psycopg[binary]==3.3.6` was required but absent in `.venv-pc06`; the local validation venv was synchronized before the authoritative regression.
- `pip check`: **PASS**
- Full regression: **580 passed / 0 failed / 1 known warning**
- MCP tools: **53** (21 frozen original + 32 additive)
- Capability registry: **70 IMPLEMENTED / 27 FOUNDATION_ONLY / 8 NOT_IMPLEMENTED**
- Runtime route rows: **99**
- OpenAPI paths: **95**

## Master catalog baseline

### equipment_catalog.sqlite3
- SHA-256: `6e6b7165aeda3daa1588d02329f51fc33b24a7f7bf0aac9366c33c0489a265a1`
- Bytes: 33497088
- Schema: **2.1**, migration **5**
- Equipment total: **24792**
- PV modules: **21536**
- Inverters: **3245**
- Batteries: **11**
- Verification: {'UNVERIFIED': 5, 'VERIFIED': 24787}

### load_catalog.sqlite3
- SHA-256: `ac16d86fde72a011195eec3b6298e632e1b99198cfc0cac1ef357b5f08fc887a`
- Bytes: 290816
- Schema: **1.1**, migration **2**
- Loads: **230**
- Sectors: **27**
- Verification: {'UNVERIFIED': 230}

## Plugin truth on PC-06

- Extracted `vida-pvsolar-plugin-1.0.4-websites`: **227 files / 156 skills**, version **1.0.4**
- This extracted tree is **not assumed canonical**.
- Canonical ZIP was **not found on PC-06 in the scanned current locations**, therefore package SHA is not re-attested by this host.
- Legacy `plugin_overlay`: version **5.9.0**, **26 files / 16 skills**.

## Release evidence

- JSON release artifacts checked: **10**
- Invalid JSON artifacts: **0**
- File hashes are recorded in `artifacts/pre-upgrade-baseline.json`.

## Docker / Render truth

- Docker base: `python:3.12-slim`
- Dockerfile does **not** copy the local populated `data/` catalogs.
- Render service: `vida-pvsolar`
- Render branch: `main`
- Auto deploy: **commit-triggered**
- Live Render commit: `99ac22e6f668159787efc2f51677ecb0eb3dfb03`
- Local hardening HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- Therefore local source and live production are **not the same revision**.
- Direct live HTTP health probe from PC-06 was not successfully attested in this snapshot; deploy state is verified through the Render control plane.

## Critical inconsistencies carried into audit

1. Working tree is intentionally dirty and contains large uncommitted B-H work.
2. Local hardening HEAD differs from live Render commit.
3. PC-06 extracted plugin tree is 227 files / 156 skills and must not be confused with any separately verified package baseline.
4. `plugin_overlay` is a separate older plugin identity and requires drift/deprecation classification.
5. Local catalog DBs are populated but ignored/untracked and are not copied by the Dockerfile.
6. Load master data is entirely UNVERIFIED / ENGINEERING_DEFAULT at this snapshot.
7. The validation environment had a missing direct dependency before synchronization, demonstrating why `pip check` alone is insufficient for requirements compliance.

No production database, Render deployment, main branch, installed plugin, or live OAuth setting was modified while producing this snapshot.
