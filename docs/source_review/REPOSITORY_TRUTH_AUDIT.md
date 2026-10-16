# REPOSITORY TRUTH AUDIT

## Authoritative classification

| Path | Truth class | Notes |
|---|---|---|
| D:/vida-pvsolar | AUTHORITATIVE_ROOT | Only root used for runtime/edit/test/release work. |
| D:/vida-pvsolar/app | CANONICAL_RUNTIME | FastAPI, MCP, platform and service source. |
| D:/vida-pvsolar/tests | CANONICAL_TESTS | Authoritative regression tests. |
| D:/vida-pvsolar/release | GENERATED_RELEASE_EVIDENCE | Generated evidence, not primary source. |
| D:/vida-pvsolar/data | LOCAL_DATA | Mutable local SQLite catalogs/stores; not production persistence. |
| D:/vida-pvsolar/downloads/_sources | REFERENCE_SOURCE | Donor/source acquisitions only. |
| D:/vida-pvsolar/upstream_reference | REFERENCE_SOURCE | Curated upstream/reference snapshots. |
| D:/vida-pvsolar/references | REFERENCE_SOURCE | Research/reference assets. |
| D:/vida-pvsolar/plugin_overlay | LEGACY_PLUGIN_SOURCE | Historical 5.9.0 plugin overlay; not current plugin identity. |
| D:/vida-pvsolar/vida-pvsolar-plugin-1.0.4-websites | PLUGIN_SOURCE_CANDIDATE | Extracted 1.0.4 tree; 227 files / 156 skills on PC-06. Same version does not prove canonical package bytes. |
| D:/vida-pvsolar/vida-pvsolar-pars-bridge | NESTED_LEGACY_WORKTREE_RESIDUE | Audit/read-only until explicitly reconciled; not authoritative root. |
| D:/vida-pvsolar/vida-pvsolar | NESTED_REPO_REFERENCE | Historical nested project/research cache; not authoritative root. |
| D:/vida-pvsolar/artifacts | GENERATED_ARTIFACT_SCRATCH | Test/audit outputs; not runtime source. |

## Current repository truth

- Branch: vida-v1.1.0-rc2-hardening
- HEAD: 2e24c479a37716cb4de8f7fa9e942bf28c1948aa
- origin hardening: same HEAD
- origin/main: 99ac22e6f668159787efc2f51677ecb0eb3dfb03
- Divergence: 5 ahead / 0 behind origin/main.
- Current WIP baseline: docs/source_review/PRE_UPGRADE_BASELINE.md.
- Current regression: 580 passed / 0 failed / 1 known warning.
- Current MCP surface: 53 tools.
- Current registry: 70 IMPLEMENTED / 27 FOUNDATION_ONLY / 8 NOT_IMPLEMENTED.
- Render production tracks main and currently runs 99ac22e6f668159787efc2f51677ecb0eb3dfb03.

## Critical inconsistencies

1. Local hardening source and Render live are different commits by design until an authorized deployment.
2. Local extracted plugin 1.0.4 tree is 227 files / 156 skills and is not silently equivalent to the previously verified 230 / 159 ZIP package.
3. Local SQLite catalogs exist and pass tests, but Docker does not copy data/ and Render has no persistent catalog disk in the checked configuration.
4. Nested/source repositories contain useful algorithms but are not runtime dependencies unless explicitly integrated.

## Safety

No nested repository was deleted, promoted to canonical runtime, merged, pushed, or deployed during this audit.
