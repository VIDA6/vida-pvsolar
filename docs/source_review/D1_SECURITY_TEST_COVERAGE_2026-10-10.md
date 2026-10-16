# VIDA Original Batch D — D1 Security Coverage
2026-10-10. Status reflects real interfaces and user-reported old runs, NOT fresh tests.

| ID | Test or evidence | Classification |
|---|---|---|
| SEC01 | Existing grant-gate tests deny tenant missing | PROBED_EXISTING grant only |
| SEC02 | Existing grant-gate tests deny project missing | PROBED_EXISTING grant only |
| SEC03 | New grant-not-owner proof tests | UNRESOLVED_CONTRACT owner |
| SEC04 | No historical owner resolver | UNRESOLVED_CONTRACT |
| SEC05 | No sharing writer, policy prohibits share | UNRESOLVED_CONTRACT |
| SEC06 | No transfer writer/history | UNRESOLVED_CONTRACT |
| SEC07 | No Project Memory tenant-scoped list | BLOCKED_PRECONDITION |
| SEC08 | New forged record/scope denial cases | PROBED_EXISTING permission only |
| SEC09 | No manifest get repository | BLOCKED_PRECONDITION |
| SEC10 | Invalid JSON model rejection; database read not implemented | PROBED_EXISTING model / BLOCKED storage |
| SEC11 | hashlib SHA256 and model mismatch; no persisted read verification | PROBED_EXISTING model / BLOCKED storage |
| SEC12 | SQL duplicate identity precondition lacks table | BLOCKED_PRECONDITION |
| SEC13 | Cannot restart absent persisted manifest repository | BLOCKED_PRECONDITION |
| SEC14 | No scoped/keyset cursor DTO | BLOCKED_PRECONDITION / UNRESOLVED cursor semantics |
| SEC15 | Legacy owner proof unknown and no backfill | UNRESOLVED_CONTRACT |
| SEC16 | Model accepts project-less but SQL reject cannot run | BLOCKED_PRECONDITION |
| SEC17 | SQL UPDATE and DELETE tests stop at missing table | BLOCKED_PRECONDITION; writer boundary unresolved |
| SEC18 | Two future-schema downgrade failures 999→1 and 999→7 | 2 VALID_RED from previous user run |
| SEC19 | D0 contract D01–D25 requires explicit PARTIAL source status | UNRESOLVED_CONTRACT |
| SEC20 | New denial no-ID leakage tests; no future list/log output contract | PROBED_EXISTING denial; BLOCKED future output |

Tests changed in this session: new tests/test_wave2_batch_d_d1_red_acceptance.py (14 independent instances, NOT historic 51) and 14 append-only additional cases in tests/test_wave2_batch_d_d1_verified_contracts.py. No blanket skip/xfail; no circular .passed helpers. Existing two downgrade regressions retained.
Unresolved independent coverage: canonical owner/temporal proof/writer; future snapshot actual save/get/append/restart/pagination/read SHA; Project Memory 25 adapters; full secret/log leakage. No passing security claim for untested properties.
