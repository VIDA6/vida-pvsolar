# Pars Tida Public / Private Separation Audit

Date: 2026-10-06  
Repository: `D:\vida-pvsolar`  
Branch: `vida-v1.1.0-rc2-hardening`  
HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`  
Mode: **AUDIT ONLY — no runtime move/delete/refactor performed**

## 1. Purpose

Vida is being prepared for public/global distribution. Pars Tida is a private external system and must not be a runtime, identity, configuration, documentation, capability-registry, plugin, or release dependency of the public Vida backend.

The required dependency direction is:

```text
Private Pars Tida Integration
        ↓
Vida provider-neutral integration contracts
```

Never:

```text
Vida public/core
        ↓
Pars Tida implementation
```

## 2. Safety state

No destructive or release action was performed during this audit.

- no git clean
- no git reset --hard
- no push
- no merge
- no deploy
- no publish
- no production Pars Tida mutation
- no production DB migration
- no credential rotation

The working tree remains intentional WIP.

## 3. Pre-separation validation baseline

Dependency health:

```text
pip check: No broken requirements found.
```

Focused pre-separation regression:

```text
36 passed
1 warning
32.95s
```

Scope:

- `tests/test_pars_tida_live_api.py`
- `tests/test_pars_tida_integration.py`
- `tests/test_capability_registry_v2.py`
- `tests/test_feature_registry_semantics.py`

This is the comparison baseline for the separation work.

## 4. Coupling scan result

Product/release/source audit found:

- **615 Pars Tida-related occurrences**
- across **49 files**
- patterns included: `ParsTida`, `Pars Tida`, `pars_tida`, `pars-tida`, `pars-tida.ir`, `PARS_TIDA`, `SolarOps`.

Excluded from the product scan because they are non-product runtime/cache/archive surfaces:

- `.git` internals
- virtual environments
- pytest temporary directories
- Python caches
- `downloads/_sources`
- `upstream_reference`
- binary documents and executables

The raw occurrence map is preserved at:

`artifacts/pars_tida_separation_audit/20261006-180753/pars-tida-coupling.csv`

Every scanned occurrence is classified in:

`docs/source_review/PARS_TIDA_PUBLIC_PRIVATE_SEPARATION_CLASSIFICATION.csv`

## 5. Classification counts

- GENERIC_INTEGRATION_CONTRACT: 151 occurrences
- HISTORICAL_RECORD: 112 occurrences
- PRIVATE_DOCUMENTATION: 34 occurrences
- PRIVATE_PARS_TIDA_IMPLEMENTATION: 161 occurrences
- PRIVATE_TEST: 118 occurrences
- REMOVE_FROM_PUBLIC_RELEASE: 39 occurrences

## 6. Key architectural findings

### 6.1 Direct live implementation is private

The following implementation is unequivocally Pars Tida-specific and must leave the public Vida runtime:

- `app/adapters/pars_tida.py`
- `app/services/pars_tida_provider.py`
- `app/pars_tida_live_api.py`
- `scripts/validation/pars_tida_safe_probe.py`
- `scripts/run_pars_tida_tests.ps1`

Their current protections must be preserved in the private service: read-only access, explicit allowlist, TLS verification, bounded pagination, size limits, no arbitrary URLs, no provider-controlled pagination URLs, safe errors, secret redaction, and invalid-coordinate fail-closed behavior.

### 6.2 Legacy Pars-Tida compatibility is also public coupling

`app/pars_tida_api.py` is not the live OpenAPI client. It is the historical legacy intake compatibility translator used by the current Pars Energy ingress.

However, the public backend currently imports and names Pars Tida directly through:

- `app/integration_api.py`
- `app/pars_tida_api.py`
- `tests/test_pars_tida_integration.py`

Therefore it still violates the public-product rule that Vida Core must not know Pars Tida exists.

Recommended separation boundary:

1. public `integration_api.py` keeps the canonical/current Integration Core ingress;
2. the legacy Pars-Tida schema/translation compatibility path moves to the private integration boundary;
3. the private service converts legacy input to the canonical provider/integration payload before handing it to Vida;
4. existing historical compatibility behavior remains testable privately.

This preserves backward compatibility evidence without making Pars Tida a public core concept.

### 6.3 Provider-neutral models are not yet fully provider-neutral

`app/platform/integration_providers.py` is structurally generic, but currently defines:

```python
ProviderName = Literal["PARS_TIDA"]
```

This is a direct provider-specific type restriction inside the public contract layer.

It must be refactored to a genuinely provider-neutral stable provider identifier while retaining:

- external identity
- provenance
- canonical kind
- page/result contracts
- external asset snapshot
- data quality
- retrieval timestamp
- source revision/version

No generic model should require or name Pars Tida.

### 6.4 Public MCP currently advertises Pars Tida

`app/mcp_server.py` currently:

- imports `pars_tida_provider`;
- returns Pars Tida runtime status;
- includes Pars Tida in capability/runtime payloads;
- exposes Pars Tida-specific MCP tools for status, connectivity, plants, requests, and measurements.

These must not exist in the public Vida MCP surface.

The public platform may expose only provider-neutral integration capability/contracts if genuinely implemented.

### 6.5 Public authorization policy currently names Pars Tida tools

`app/auth.py` contains explicit policies for Pars Tida-specific MCP tool names.

When those public MCP tools are removed, their public auth policies must also disappear. Generic provider operations, if retained, require generic policy names.

### 6.6 Public FastAPI runtime directly mounts Pars Tida routes

`app/main.py` directly imports and includes `pars_tida_live_router`.

This creates an unconditional public runtime dependency on Pars Tida-specific source code even when no credentials are configured.

The public app must boot without importing that implementation.

### 6.7 Public configuration contains private configuration

Current public configuration surfaces contain:

- `PARS_TIDA_API_BASE_URL`
- `PARS_TIDA_API_TOKEN`
- `https://pars-tida.ir/api/`

Locations include:

- `.env.example`
- `app/config.py`
- generated feature/release metadata
- Pars Tida documentation/checkpoints

These values belong only to the private integration service.

### 6.8 Public capability registry advertises a private integration

`app/platform/capabilities.py` currently advertises:

`pars_tida_live_api = IMPLEMENTED`

That is valid historical/private capability evidence, but not a public Vida capability.

Public registry should remove this feature. A private overlay may retain it.

No fake replacement capability should be added merely to preserve feature counts.

### 6.9 Generated release assets are contaminated by current registry truth

Current generated/public-facing artifacts contain Pars Tida-specific metadata, including:

- `release/feature-matrix.json`
- `release/implementation-proof.json`
- `release/FINAL_AUDIT.json`
- `release/plugin-backend-compatibility.json`
- `release/test-results.xml`
- `release/source-checksums.sha256`
- `docs/FEATURE_MATRIX.md`
- `docs/IMPLEMENTATION_PROOF.md`

These are not source-of-truth private implementation files. They should be regenerated from the corrected public registry/profile rather than manually edited as primary truth.

### 6.10 Historical evidence must remain historical

Existing continuation/source-review records document that the Pars Tida integration was built and validated.

Examples:

- `CONTINUE_FROM_HERE.md`
- `CONTINUE_FROM_HERE.json`
- `artifacts/CONTINUATION_STATE_2026-10-05.json`
- prior source-review/checkpoint files

They should not be rewritten to pretend the integration never existed.

They are classified as historical evidence and must be excluded from new public release artifacts if they contain private integration details.

## 7. Secret-risk audit

The safe location scan recorded potential token/auth-related locations without printing secret values.

Pars Tida-specific configuration identifiers were found in:

- `.env.example`
- `app/config.py`
- `app/adapters/pars_tida.py`
- `app/services/pars_tida_provider.py`
- capability/release documentation
- continuation artifacts
- private/live tests and probe scripts

The current `.env.example` contains an empty token placeholder, not a token value.

No actual Pars Tida secret value was observed in the inspected source snippets or emitted by the audit.

Important limitation:

- generic strings such as `Authorization`, `Token`, and `Bearer` produce expected false positives in unrelated auth/security code;
- this audit intentionally reports locations only;
- a final tracked-file/public-artifact secret scan is still required before acceptance.

Raw safe location report:

`artifacts/pars_tida_separation_audit/20261006-180753/secret-risk-locations.csv`

## 8. File-level classification

| File | Hits | Classification | Required action |
|---|---:|---|---|
| `tests\test_pars_tida_live_api.py` | 75 | PRIVATE_TEST | MOVE_TO_PRIVATE_INTEGRATION |
| `app\pars_tida_live_api.py` | 54 | PRIVATE_PARS_TIDA_IMPLEMENTATION | MOVE_TO_PRIVATE_INTEGRATION |
| `CONTINUE_FROM_HERE.md` | 50 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `app\services\pars_tida_provider.py` | 49 | PRIVATE_PARS_TIDA_IMPLEMENTATION | MOVE_TO_PRIVATE_INTEGRATION |
| `tests\test_pars_tida_live_provider.py.disabled` | 35 | PRIVATE_TEST | MOVE_TO_PRIVATE_INTEGRATION |
| `app\mcp_server.py` | 34 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `app\adapters\pars_tida.py` | 33 | PRIVATE_PARS_TIDA_IMPLEMENTATION | MOVE_TO_PRIVATE_INTEGRATION |
| `app\integration_api.py` | 33 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `docs\integrations\PARS_TIDA_API_INTEGRATION.md` | 32 | PRIVATE_DOCUMENTATION | MOVE_TO_PRIVATE_INTEGRATION |
| `app\platform\capabilities.py` | 20 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `release\feature-matrix.json` | 20 | REMOVE_FROM_PUBLIC_RELEASE | REGENERATE_PUBLIC_RELEASE_ARTIFACT |
| `artifacts\CONTINUATION_STATE_2026-10-05.json` | 14 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `scripts\validation\pars_tida_safe_probe.py` | 12 | PRIVATE_PARS_TIDA_IMPLEMENTATION | MOVE_TO_PRIVATE_INTEGRATION |
| `app\auth.py` | 10 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `docs\MCP.md` | 10 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `docs\FEATURE_MATRIX.md` | 9 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `release\implementation-proof.json` | 9 | REMOVE_FROM_PUBLIC_RELEASE | REGENERATE_PUBLIC_RELEASE_ARTIFACT |
| `app\config.py` | 8 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `app\pars_tida_api.py` | 8 | PRIVATE_PARS_TIDA_IMPLEMENTATION | MOVE_TO_PRIVATE_INTEGRATION |
| `docs\ROADMAP_RC2_TO_V1_3.md` | 8 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `tests\test_pars_tida_integration.py` | 8 | PRIVATE_TEST | MOVE_TO_PRIVATE_INTEGRATION |
| `.env.example` | 7 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `CONTINUE_FROM_HERE.json` | 7 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\STAGE_M_MAIN_SYNC_PR_PREP_2026-10-03.md` | 6 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `scripts\run_pars_tida_tests.ps1` | 5 | PRIVATE_PARS_TIDA_IMPLEMENTATION | MOVE_TO_PRIVATE_INTEGRATION |
| `app\main.py` | 4 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `docs\source_review\FINAL_CHECKPOINT_2026-10-03.md` | 4 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\FULL_FILE_SOURCE_FORENSIC_TRIAGE_2026-10-04.md` | 4 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\FULL_SUITE_HANG_DIAGNOSIS_2026-10-05.md` | 4 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\MASTER_AUDIT_2026-10-02.md` | 4 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `release\source-checksums.sha256` | 4 | REMOVE_FROM_PUBLIC_RELEASE | REGENERATE_PUBLIC_RELEASE_ARTIFACT |
| `docs\source_review\PAUSE_CHECKPOINT_2026-10-03_PHASE_H.md` | 3 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\STAGE_G_PLUGIN_SYNC_2026-10-03.md` | 3 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `app\platform\integration_providers.py` | 2 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `app\plugin_compatibility.py` | 2 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `docs\IMPLEMENTATION_PROOF.md` | 2 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `docs\PHASES_A_TO_H.md` | 2 | PRIVATE_DOCUMENTATION | REMOVE_FROM_PUBLIC_RELEASE |
| `docs\SOURCE_REGISTER.md` | 2 | GENERIC_INTEGRATION_CONTRACT | REFACTOR_TO_PROVIDER_NEUTRAL |
| `docs\source_review\RUNTIME_REACHABILITY_REGISTER.md` | 2 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\STAGE_H_GITHUB_RENDER_INSPECTION_2026-10-03.md` | 2 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\STAGE_J_CAPABILITY_RELEASE_SYNC_2026-10-03.md` | 2 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\STAGE_L_RELEASE_COMMIT_PREP_2026-10-03.md` | 2 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\STAGE_N_FULL_ROOT_REAUDIT_2026-10-03.md` | 2 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `release\FINAL_AUDIT.json` | 2 | REMOVE_FROM_PUBLIC_RELEASE | REGENERATE_PUBLIC_RELEASE_ARTIFACT |
| `release\plugin-backend-compatibility.json` | 2 | REMOVE_FROM_PUBLIC_RELEASE | REGENERATE_PUBLIC_RELEASE_ARTIFACT |
| `release\test-results.xml` | 2 | REMOVE_FROM_PUBLIC_RELEASE | REGENERATE_PUBLIC_RELEASE_ARTIFACT |
| `docs\source_review\CONTRACT_DRIFT_REPORT.md` | 1 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\ENTERPRISE_WAVE1_REGRESSION_GATE.md` | 1 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |
| `docs\source_review\PAUSE_CHECKPOINT_2026-10-03.md` | 1 | HISTORICAL_RECORD | PRESERVE_HISTORY_EXCLUDE_FROM_PUBLIC_RELEASE |

## 9. Minimal clean separation plan derived from the audit

The smallest clean boundary consistent with the current repository is:

```text
PUBLIC
D:\vida-pvsolar
    app/platform/integration_providers.py   # genuinely provider-neutral
    canonical Integration Core
    CRM / Project / Engineering
    provider-neutral ingestion boundary

PRIVATE
D:\vida-pars-tida-gateway
    Pars Tida API client
    Pars Tida auth/config
    endpoint allowlist
    live connectivity
    Pars Tida mapping/translation
    legacy Pars-Tida compatibility translation
    private mocked/live tests
    private operational documentation
```

Communication must be through documented canonical/provider-neutral payloads, never direct DB access.

## 10. Proposed next implementation order

No implementation has been performed yet. After this audit is accepted by the test program, the next controlled sequence is:

1. make `integration_providers.py` genuinely provider-neutral;
2. add provider-neutral contract/error/data-quality tests;
3. create the private service/package boundary;
4. copy/extract Pars Tida-specific implementation and private tests without deleting historical work;
5. validate the private mocked suite;
6. cut public FastAPI/MCP/config/auth/registry dependencies;
7. move legacy Pars-Tida compatibility translation behind the private boundary;
8. boot public Vida with zero `PARS_TIDA_*` configuration;
9. add import-boundary and negative-public-release scans;
10. regenerate public release assets;
11. validate tenant/idempotency/evidence behavior;
12. run focused and full regression;
13. return to `tests/test_enterprise_wave1_pv_bess_golden.py`.

## 11. Current audit conclusion

**The separation is NOT complete.**

What is complete:

- safety baseline captured;
- dependency health captured;
- focused regression baseline green;
- coupling map captured;
- 615 occurrences / 49 files classified;
- current public/private trust-boundary violations identified;
- private implementation candidates identified;
- historical evidence identified and preserved;
- secret-risk locations recorded without secret disclosure.

Next exact step:

`DEFINE_AND_TEST_PROVIDER_NEUTRAL_PUBLIC_CONTRACTS`

No Pars Tida source should be moved/deleted until the provider-neutral public contract tests are written and green.
