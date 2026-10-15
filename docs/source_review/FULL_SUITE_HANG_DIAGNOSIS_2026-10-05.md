# Full-suite Hang Diagnosis — 2026-10-05

## Context

A previous current-tree full pytest run collected 1225 tests, reached approximately 41% with no
failure, and then stopped making progress near the Pars Tida -> persistence portion of collection
order.

No production workaround was applied.

## Controlled diagnosis

Focused checks:

- tests/test_persistence_durability.py + tests/test_persistence_foundation.py -> 15 passed
- Pars Tida signed-webhook test + equipment persistence durability -> 2 passed
- Pars Tida idempotency-conflict test + equipment persistence durability -> 2 passed
- broader Pars Tida / persistence order block reproduced slow/no-progress behavior once, but the
  focused persistence tests and minimal order pairs remained green.

The evidence did not support changing SQLite production behavior, adding sleeps, skipping tests, or
weakening cleanup semantics.

## Clean-process verification

A new full-suite run was started in a fresh pytest process with:

- -q
- faulthandler_timeout=45
- --durations=20
- dedicated --basetemp

Result:

- collected/passed: 1225
- failed: 0
- warnings: 18
- pytest duration: 324.63s
- wrapper runtime: 332.96s
- exit code: 0
- process terminated normally

No faulthandler timeout stack was emitted.

## Current conclusion

The earlier no-progress event is not reproducible in the verified clean process.

Root cause is therefore not claimed as proven. Current evidence is consistent with transient
cumulative process/resource state from the prior long-lived test/debug session rather than a
deterministic production persistence defect.

No production-code fix was introduced solely for the transient hang.

Regression gate:

A successful baseline requires both:
1. 100% suite completion with 0 failures; and
2. normal pytest process exit.

The 1225-pass clean-process run satisfies that gate.
