# VIDA Original Batch D — D1 RED Execution Evidence
2026-10-10 | Windows repository D:\vida-pvsolar on PC-06 | approval VIDA-W2-BD-ADR-APPROVAL-2026-10-09.

**Current updated test files NOT executed by assistant on Windows.** Vida Control supports live filesystem but currently no exposed callable PowerShell execution action; Desktop Commander showed offline. Remote source reading != Pytest.

| Run | Passed | Failed | Skipped | Warnings | Provenance |
|---|---:|---:|---|---|---|
| Prior baseline, excluding D1 | 1654 | not independently verified | unknown | 18 | user reported, 359.11 s |
| Prior original 51-case scaffold | unknown | 51 | unknown | unknown | user reported; first ModuleNotFoundError app.services.project_memory_ownership |
| Prior supplemental 22 cases | 14 | 8 | unknown | unknown | user reported, 3.57-3.58 s |
| Current expanded baseline | NOT RUN | NOT RUN | NOT RUN | NOT RUN | pending Windows execution |
| Current combined D1 | NOT RUN | NOT RUN | NOT RUN | NOT RUN | pending Windows execution |

## Root-cause classification from full user-supplied supplemental traceback
- A05 VALID_RED: study_manifest_snapshot table absent after initialize_store in temp SQLite; one missing feature demonstrated.
- A05 BLOCKED_PRECONDITION 5 cases: primary key, projectless, changed duplicate, UPDATE and DELETE assertions never reached.
- A10 VALID_RED study migration version was silently overwritten 999→1.
- A10 VALID_RED project migration version was silently overwritten 999→7.
Exactly 3 independently demonstrated unmet roots and 5 blocked tests among the prior 8 failures. The original 51 failures do not represent 51 proven independent bugs; first failure is interface-missing, others unclassified.
Current independent set is estimated 14+36=50 instances by static parameter count; MUST verify collection and fresh execution before reporting numeric results.

## Local execution instructions (NOT executed here)
PowerShell, repository D:\vida-pvsolar:
1. Set environment MARKET_TIMEZONE=Asia/Tehran.
2. Baseline: .\.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_wave2_batch_d_d1_red_acceptance.py --ignore=tests/test_wave2_batch_d_d1_verified_contracts.py --maxfail=1 --tb=short
3. D1: .\.venv\Scripts\python.exe -m pytest tests/test_wave2_batch_d_d1_red_acceptance.py tests/test_wave2_batch_d_d1_verified_contracts.py -q --tb=short
Capture complete stderr/stdout, process exit codes, skips and warnings. Do not edit application to get GREEN. Old original suite gone from current path when first audited; newly created subset cannot be compared directly to old 51.
