# VIDA Original Batch D — D1 Architecture Traceability
2026-10-10 | approval VIDA-W2-BD-ADR-APPROVAL-2026-10-09 (user asserted; signer identity unverified).
Scope Original Batch D / Project Memory, not Engineering Change Intelligence Part D.

## Evidence inspected directly on PC-06 through VIDA
CONTINUE_FROM_HERE.md; docs/source_review/WAVE2_ORIGINAL_BATCH_D_D02_ARCHITECTURAL_RESOLUTION_2026-10-09.md; D03_FINAL_ARCHITECTURE; D1_ARCHITECTURE_APPROVAL; PROJECT_MEMORY_D0_CONTRACT; D1_RED_TEST_REPORT; app/auth.py; app/services/enterprise_security.py; app/services/study_orchestrator_storage.py; app/services/sqlite_common.py; tests/test_wave2_batch_d_d1_verified_contracts.py. Also earlier user-provided source ZIP: project_delivery_storage.py, project_delivery.sql, study_orchestrator.sql and reproducibility.py. D0.4 is PRE-APPROVAL, while later D1 record reflects user-asserted approval.

## Architecture decision traceability
| Decision | Approved requirement | Actual implementation | Test coverage | Gap | Evidence |
|---|---|---|---|---|---|
| A01 | Canonical owner authority or approved Project Delivery owner table | Principal resources grant only; no verified canonical owner relationship | grant/owner-distinction probes | UNRESOLVED_CONTRACT: authority | D1_APPROVAL A01; D03 ADR-A; auth.py Principal; enterprise_security.py |
| A02 | Single owner; no shares/transfers | No verified owner mutation API | none on owner behavior | UNRESOLVED_CONTRACT | D0.4 section 3; D1_APPROVAL A02 |
| A03 | Historical attestation at record time, otherwise deny | No effective-time proof resolver identified | record grant checks only | UNRESOLVED_CONTRACT | D03 ADR-A; D1_APPROVAL A03 |
| A04 | Trusted attestation writer/audit | Named writer not provided | none behavioral | UNRESOLVED_CONTRACT | D1_APPROVAL qualification |
| A05 | Add StudyManifestSnapshot persistence in existing Study SQLite | Existing storage persists StudyOrchestration only; no snapshot table | test_study_store_has_additive_snapshot_table; new approved interface probe | VALID_RED missing repository; 5 dependent tests BLOCKED_PRECONDITION | study_orchestrator_storage.py initialize_store/save_revision; study_orchestrator.sql; prior trace |
| A06 | Scoped project/study/revision identity; reject projectless | Model permits project_id None, storage absent | model freeze; SQL PK/NOT NULL probes blocked | BLOCKED_PRECONDITION | D0.4 section 4; reproducibility.py |
| A07 | SHA256 on save/read, immutable append-only, stable keyset pagination | Snapshot model validates SHA only; no manifest save/get/list persistence | model SHA passes previously; SQL UPDATE/DELETE blocked | BLOCKED_PRECONDITION, direct-writer trust boundary UNRESOLVED | reproducibility.py; D0.4 section 4 |
| A08 | No auto-delete, legal review later | No stored snapshots; retention review owner not named | SQL DELETE blocked | UNRESOLVED_CONTRACT | D1_APPROVAL A08 and qualification |
| A09 | Provenance, dedup, PARTIAL/UNAVAILABLE, no guessed backfill | Project Memory D0 contract lists source-specific APIs requiring object ID; no verified project-wide ID enumerator | empty store reads supporting only; old test_synthetic_project_memory circular | UNRESOLVED_CONTRACT | PROJECT_MEMORY_D0_CONTRACT D01-D25 |
| A10 | Migration compatibility, no schema downgrade | Both stores overwrite newer version using schema UPSERT | two genuine independent regressions | VALID_RED twice: 999 to 1, 999 to 7; rollback/collision pending | study_orchestrator_storage.py initialize_store; project_delivery_storage.py initialize_store; user test outputs |

## Verified versus hypothetical interfaces
Verified in live source: Principal seven-field constructor and has_resource; authorize_enterprise_resource, authorize_enterprise_record, assert_same_tenant/project; StudyManifest, StudyManifestSnapshot, freeze_study_manifest from uploaded source; study_orchestrator_storage.initialize_store, save_revision, get_latest, list_revisions; project_delivery_storage.initialize_store from provided code.
Unverified: canonical owner resolver, historical proof writer, Project Memory build/search, persistent manifest save/get/list and all production-owned test_synthetic_* helpers. Do not invent their import paths.

## Current test provenance
Initially the live path tests/test_wave2_batch_d_d1_red_acceptance.py did not exist; historical D1_ACCEPTANCE_REVIEW_COPY.py was not altered. A new, source-grounded 14-instance acceptance subset was added at the absent path; it is NOT the historical 51-test suite. Supplemental 22-case file was expanded with 14 independent scenarios, currently statically ~36 instances. New pytest collection/execution has not been performed.
