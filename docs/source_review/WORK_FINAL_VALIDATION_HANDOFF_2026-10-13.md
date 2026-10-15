# VIDA — Work final validation and release handoff

## User's final instruction
Run ALL tests, fix failures, finish and close the VIDA project, and deliver ONE final ZIP. Payments/Whop/Stripe integration is out of scope until this delivery is accepted.

## Working repository
D:\vida-pvsolar (Windows PC DESKTOP-NG4L7BJ, VIDA MCP connected)
Existing repository is intentionally dirty: NEVER reset/clean, stage, commit, push, deploy, publish, mutate production DB or credentials without separate authorization.
Preserve unrelated WIP and existing tests.

## Newly added or changed files
- app/services/project_ownership_boundary.py
- tests/test_project_ownership_boundary.py
- app/services/vida_project_governance.py
- tests/test_vida_project_governance.py
- tests/test_installation_compliance.py
- docs/source_review/D1_IMPLEMENTATION_CHECKPOINT_2026-10-13.md
- docs/source_review/VIDA_PLATFORM_STEWARDSHIP_DECISION_2026-10-13.md

## Critical technical facts
- VIDA is platform steward for all VIDA projects per user instruction; this is NOT permission to reveal tenant/customer records across projects.
- New ownership and governance modules are additive and NOT wired into production.
- D1 A01-A04 ownership registry, historical attestation and authorized writer decisions are not technically closed. See docs/source_review/D1_A01_A04_DECISION_WORKSHEET_2026-10-12.md.
- Installation numeric evaluator deliberately BLOCKED until manufacturer/model/edition/clause-specific authoritative validation. Do not invent thresholds.
- Prior 96-pass focused regression was recorded 2026-10-12; it is NOT evidence for the newly changed files.
- Last known local test interpreter in prior audit: .venv-pc06-tests-stale-20261011_205551\Scripts\python.exe (verify existence before use).
- Prior audit recorded 633-line git status; avoid destructive cleanup.
- No new test run has been executed during the 2026-10-13 source modifications.

## Work mode tasks, in order
1. Connect to authorized Windows machine and inspect repository, interpreter and working tree. Verify existing file contents and Python syntax. Correct mistakes safely.
2. Run targeted tests: python -m pytest -q --tb=short tests/test_project_ownership_boundary.py tests/test_vida_project_governance.py tests/test_installation_compliance.py.
3. Run affected D1 security/migration and installation standards suites. Then run full pytest regression with bounded timeout and capture stdout, stderr, exit code, interpreter, environment and time.
4. Run python -m pip check, lint/static checks where configured, source/security scans and all documented engineering acceptance gates; do not report an unexecuted test as PASS.
5. Fix regressions in scope; rerun until passing or list explicit blockers. Resolve authoritative project owner repository and governance decisions before production integration.
6. Review official manufacturer/standards evidence and installation requirements; leave unsupported limits BLOCKED.
7. Build a sanitized reproducible ZIP of the entire project source and documentation, excluding secrets, .env, private keys, customer DBs, virtual environments, caches, and private provider implementation. Verify archive manifest and hashes. Include actual test reports and blockers.
8. Provide ONE final ZIP, report precise PASS/FAIL/SKIP counts and whether release is READY or BLOCKED. Do not label incomplete work production-ready.
9. Payments integration is next separate workstream, not part of this ZIP.

## Suggested commands (PowerShell; only after confirming local environment)
Set-Location 'D:\vida-pvsolar'
git status --short
$py = '.\.venv-pc06-tests-stale-20261011_205551\Scripts\python.exe'
& $py -m pytest -q --tb=short tests/test_project_ownership_boundary.py tests/test_vida_project_governance.py tests/test_installation_compliance.py
& $py -m pytest -q --tb=short
& $py -m pip check

## Final ZIP rule
Never zip the entire unfiltered worktree. Inspect .gitignore and exclusion patterns, preserve WIP, and do not include credentials, .git, .venv*, data/*.sqlite*, production databases or private provider repositories.
