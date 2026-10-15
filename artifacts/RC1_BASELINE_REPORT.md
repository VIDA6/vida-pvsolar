# Professional RC1 baseline checkpoint

## Repository alignment

- Current branch: `vida-v1.1.0-rc2-hardening`
- `HEAD`: `bc5f26e1e4184f82db5687f52456f1e2a951b056`
- `origin/main`: `bc5f26e1e4184f82db5687f52456f1e2a951b056`
- Branch base matches fetched `origin/main`: yes
- Active version: `1.1.0-rc1` (`VERSION` and `app.__version__`)

## Professional RC1 identity

All requested modules are present: `solar_physics.py`, `professional.py`,
`lifecycle_records.py`, `maturity_catalog.py`, `simulation.py`,
`optimization.py`, `constraints.py`, `evidence.py`, `graph.py`, `package.py`,
and `workflow.py`.

## Clean environment and tests

- Fresh environment: `%TEMP%\\vida-pvsolar-rc2-baseline`
- Python: `3.12.10`
- Installed from `requirements-dev.txt`; MCP resolved from that isolated
  environment as version `2.2.0`.
- `pip check`: pass, no broken requirements
- Collected tests: `228`
- Initial baseline run: `227 passed, 1 failed, 0 skipped`
- Initial failure: `tests/test_platform_mcp.py::test_exact_tool_contracts_against_baseline_snapshot`
  used `ast.dump(show_empty=...)`, unsupported by Python 3.12 (the repository's
  documented Docker/Python baseline). The test and static release gate now use
  version-aware AST dump options while retaining the frozen contract checks.
- Final full run: `228 passed, 0 failed, 0 skipped, 1 upstream warning`.
- `compileall`: pass
- MCP transport tests: initialize, `tools/list`, and calls pass. The isolated
  HTTP smoke test and all 14 representative live-process calls pass.

## MCP and feature status

- Runtime MCP tools: `28`
- Legacy tools: `21`
- High-level engineering tools: `7`
- Runtime set matches `ORIGINAL_TOOLS` + `ADDED_TOOLS`: yes
- Feature matrix (`release/feature-matrix.json`, 62 features):
  - `IMPLEMENTED`: 36
  - `FOUNDATION_ONLY`: 18
  - `NOT_IMPLEMENTED`: 8
- Professional maturity matrix (`release/professional-maturity-matrix.json`,
  256 requirements): 179 implemented, 51 foundation-only, 26 not implemented.

## Version reference classification

- `VERSION`, `app/__init__.py`, API test, README, MCP docs, and release matrices:
  active RC1 metadata.
- `BUILD_REPORT.md` and `docs/remediation/BASELINE.md`: historical pre-merge
  0.2.0/0.3.0 evidence, explicitly marked obsolete for current conclusions.
- `RENDER_DEPLOY_CHECKLIST.md`: corrected stale final target from `1.0.0` to
  `1.1.0` to match the active RC1 promotion path. No deployment performed.
- Plugin schema URL `1.0.0`: schema version, not backend version.
- RC2/RC1 changeset and audit files: release-history records.

## Active validation

- Clean dependency install and `pip check`: pass.
- Repository local acceptance pipeline: `PASS`.
- Professional audit and final release audit: pass.
- Runtime MCP initialize/tools/list: pass; actual inventory is 28 tools
  (21 legacy + 7 high-level engineering).
- Render/Docker source-readiness check: pass; no deployment performed.
- Docker build/container health/container MCP: `NOT_EXECUTED` because the local
  Docker daemon is unavailable (the CLI is installed).
- Python 3.12 GitHub Actions CI workflow added for dependency installation,
  pip check, full tests, and compileall.
- `git diff --check`: pass.

No production deployment, merge, plugin mutation, production MCP URL change,
or production secret change was performed.
