# Reproducible Study Package Contract

Date: 2026-10-05

## Scope

Vida uses a small, Vida-owned reproducibility contract. RO-Crate-Py and Frictionless are architecture references only; neither is a runtime dependency.

Primary implementation:

- `app/platform/reproducibility.py`
- `app/platform/evidence.py`
- `tests/test_reproducibility_contract.py`

## Canonical hashing policy

Structured engineering inputs use SHA-256 over deterministic UTF-8 JSON.

Rules:

- dictionary keys are serialized in sorted order;
- Unicode is preserved;
- lists retain order;
- nested values are normalized recursively;
- timezone-aware datetimes are normalized to UTC with microsecond precision and a `Z` suffix;
- naive datetimes are rejected;
- finite floating-point values are serialized without silent quantization or engineering rounding;
- NaN and positive/negative infinity are rejected;
- null remains JSON null;
- Python `repr()` is never used as a hash basis;
- secret-like field names are rejected before serialization.

Separate helpers exist for structured values, raw bytes, files and normalized dataset rows. File hashes, dataset hashes, structured-input hashes, manifest hashes and result-artifact hashes therefore remain distinct concepts.

## Study manifest

`StudyManifest` records:

- stable study/project/revision identity;
- study type and fidelity;
- created/executed times;
- Vida/application revision;
- relevant engines and dependencies only;
- input references and hashes;
- dataset references including dataset ID/version/hash;
- assumptions;
- stable scenario records and random seeds;
- tolerance profile;
- result references and producing scenario;
- validation state and evidence references;
- maturity/result-state labels supplied by the authoritative study;
- source and report references.

No environment scan is performed and no secret environment variable is copied into the manifest.

## Dataset contract

`DatasetManifest` supports:

- single-file;
- multi-file;
- generated;
- API-derived;
- user-uploaded;
- derived datasets.

The generic field contract supports name, type, unit, required/nullable flags, semantic role, timezone expectation, constraints and description. This is intentionally not a universal energy schema.

Derived datasets retain parent dataset IDs and explicit transformation history. Each transformation stores operation, version, timestamp, parameters, parent IDs, input hashes and output hash. Raw datasets are not overwritten by this contract.

## Scenario traceability

`ScenarioRecord` provides a stable scenario ID, name, description, parameter overrides, dataset references, optional probability, parent scenario and seed. Result references may carry the scenario ID that produced them. Display name is never the identifier.

## Engine/dependency snapshots

`capture_engine_snapshot()` captures the installed distribution version only for explicitly requested relevant engines/dependencies. Vida does not dump the whole Python environment into every study manifest.

A full environment inventory remains a separate diagnostic/release concern.

## Revision and immutability

Draft manifests may be edited.

Issued/approved manifests require `executed_at` and may be frozen into `StudyManifestSnapshot`. The snapshot stores canonical payload JSON plus its SHA-256 and is a frozen Pydantic record. A new study revision uses `supersedes` rather than mutating a historical issued snapshot.

## Portable package structure

Logical package layout:

```text
study-package/
  manifest.json
  datasets/
    <dataset_id>.manifest.json
  results/
  evidence/
  reports/
```

Artifacts support three storage modes:

- `EMBEDDED`
- `EXTERNAL_REFERENCE`
- `HASH_ONLY`

This allows large, private or restricted datasets to remain external while preserving identity and reproducibility evidence.

## Privacy and secrets

The manifest contract rejects credential-shaped structured keys including API keys, passwords, tokens, private keys, credentials, client secrets and database credential URLs.

This is a fail-closed package guard, not a claim of general-purpose DLP.

## Source decisions

RO-Crate-Py snapshot:

- upstream: `https://github.com/ResearchObject/ro-crate-py.git`
- commit: `17d0605246cfcffa1e7348920080d6df2a874338`
- license: Apache-2.0
- Vida usage: `REFERENCE_ONLY / ARCHITECTURE_REFERENCE`
- runtime dependency: none
- copied code: none

Frictionless snapshot:

- upstream: `https://github.com/frictionlessdata/frictionless-py.git`
- commit: `6c7146c07fa0f15b5c1bdc09e73309fb339dfe9a`
- license: MIT
- Vida usage: `REFERENCE_ONLY / ARCHITECTURE_REFERENCE`
- runtime dependency: none
- copied code: none

## Known limitations

- No automatic content-addressed artifact store is implemented.
- No automatic copying of source datasets is performed.
- No full-environment lockfile is embedded into each study.
- No generic ETL engine or schema registry is claimed.
- No secret-value scanning inside arbitrary external files is claimed.
- No cloud archive, signing, notarization or legal records-management claim is made.
