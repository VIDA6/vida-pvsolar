# DEPENDENCY / SUPPLY-CHAIN AUDIT

Audit scope: requirements.txt, requirements-dev.txt, installed PC-06 validation environment, Python imports, Docker base, GitHub Actions, tracked binaries and donor source repositories. Audit tooling is isolated under D:/Vida_PVSolar_AI_Files/audit-venv and is not a product dependency.

## Executive findings

- Production direct requirements: **17**; development direct: **1**; installed distributions: **83**.
- Runtime-imported distributions detected by AST/package mapping: **17**.
- pip-audit raw findings: **24**; normalized unique advisories: **12** across **2** packages.
- CycloneDX SBOM generated: artifacts/sbom.cdx.json.
- SBOM component count: **17**.
- Docker base tag is mutable: python:3.12-slim. Registry inspection on 2026-10-04 resolved OCI index digest sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016 and linux/amd64 manifest sha256:6b1f85a08c199d29d5b6d71ab9c27bd5b3b393492e01216a15758ff69c4be8b8.
- Dockerfile does not pin the base image by digest. This weakens repeatability even though the registry digest was observable during audit.
- Docker Scout exists locally but CVE scanning the base image was not executed because Scout required Docker authentication and Docker Desktop daemon was not running. No claim of image-CVE cleanliness is made.
- GitHub Actions use mutable major-version tags: actions/checkout@v4, actions/setup-python@v5, actions/upload-artifact@v4. They are not pinned to immutable commit SHAs.
- No tracked .exe/.dll/.so/.dylib/.jar/.bin files were found in the authoritative Git index.
- Donor repositories are isolated under downloads/_sources and catalogued in downloads/_sources/SOURCE_MANIFEST.md/json; they are not product dependencies by presence alone.

## Vulnerability findings

### python-multipart 0.0.20

| Advisory | Aliases | Fix versions reported by pip-audit |
|---|---|---|
| PYSEC-2026-1852 | CVE-2026-24486, GHSA-wp53-j4wj-2cfg | 0.0.22 |
| PYSEC-2026-3038 | CVE-2026-40347, GHSA-mj87-hwqh-73pj | 0.0.26 |
| PYSEC-2026-3039 | GHSA-pp6c-gr5w-3c5g, CVE-2026-42561 | 0.0.27 |
| PYSEC-2026-3040 | CVE-2026-53540, GHSA-v9pg-7xvm-68hf | 0.0.31 |
| PYSEC-2026-3036 | GHSA-5rvq-cxj2-64vf, CVE-2026-53539 | 0.0.30 |
| PYSEC-2026-3037 | CVE-2026-53538, GHSA-6jv3-5f52-599m | 0.0.30 |

### starlette 0.48.0

| Advisory | Aliases | Fix versions reported by pip-audit |
|---|---|---|
| PYSEC-2026-1942 | GHSA-7f5h-v6xp-fcq8, CVE-2025-62727 | 0.49.1 |
| PYSEC-2026-161 | GHSA-86qp-5c8j-p5mr, X41-2026-002, CVE-2026-48710 | 1.0.1 |
| PYSEC-2026-2281 | GHSA-wqp7-x3pw-xc5r, CVE-2026-48818 | 1.1.0 |
| PYSEC-2026-2280 | GHSA-x746-7m8f-x49c, CVE-2026-48817 | 1.1.0 |
| PYSEC-2026-249 | CVE-2026-54283, GHSA-82w8-qh3p-5jfq | 1.3.1 |
| PYSEC-2026-248 | CVE-2026-54282, GHSA-jp82-jpqv-5vv3 | 1.3.0 |

### Remediation interpretation

- python-multipart 0.0.20 is a direct dependency/framework upload parser. The reported unique advisories require a coordinated upgrade; the highest reported fixed floor among current findings is 0.0.31.
- Starlette 0.48.0 is transitive through FastAPI and MCP. Several current advisories report fixes only in later Starlette releases, up to 1.3.1. FastAPI 0.118.0 currently constrains Starlette below 0.49, so blindly upgrading Starlette alone is not a valid remediation. A coordinated FastAPI/Starlette/MCP compatibility upgrade and full regression is required.
- No dependency is auto-upgraded during A3 audit. Findings feed A4 priority and later safe remediation work.

## Reproducibility / locking

- Most production direct requirements are exact pins, but pydantic is a range (>=2.12,<3). The current resolved version is 2.13.5.
- Transitive dependencies are not captured in a committed lock file. requirements.txt therefore does not guarantee identical transitive resolution over time.
- requirements-dev.txt includes the production requirements plus pytest==8.4.2.
- CycloneDX emitted a warning for the unpinned pydantic requirement; this is evidence of the same reproducibility gap.

## Direct dependency inventory

| Package | Version | Class | License | Runtime/import use | Reason | Advisory status |
|---|---:|---|---|---|---|---|
| earthengine-api | 1.6.11 | PROD_DIRECT | Apache-2.0 | RUNTIME_IMPORTED | Optional Google Earth Engine provider adapter. | No finding in this pip-audit run |
| fastapi | 0.118.0 | PROD_DIRECT | OSI Approved :: MIT License | RUNTIME_IMPORTED | REST/OpenAPI application framework and middleware integration. | No finding in this pip-audit run |
| httpx | 0.28.1 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | HTTP client boundary for provider adapters and network integrations. | No finding in this pip-audit run |
| jdatetime | 6.1.0 | PROD_DIRECT | PSF-2.0 | RUNTIME_IMPORTED | Solar-Hijri/Persian date normalization. | No finding in this pip-audit run |
| mcp | 2.2.0 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | MCP server, transport, auth metadata and tool contracts. | No finding in this pip-audit run |
| numpy | 2.3.3 | PROD_DIRECT | Copyright (c) 2005-2025, NumPy Developers.
 All rights reserved.

 Redistribution and use in source  | RUNTIME_IMPORTED | Numerical arrays/vector math used across solar, simulation and 3D geometry. | No finding in this pip-audit run |
| openpyxl | 3.1.5 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | XLSX ingestion/export support where spreadsheet sources are accepted. | No finding in this pip-audit run |
| psycopg | 3.3.6 | PROD_DIRECT | LGPL-3.0-only | RUNTIME_IMPORTED | PostgreSQL production storage provider and migration/health path. | No finding in this pip-audit run |
| pvlib | 0.16.1 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | Independent solar physics, tracker and bifacial calculations. | No finding in this pip-audit run |
| pydantic | 2.13.5 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | Typed validation/contracts for REST, MCP and engineering models. | No finding in this pip-audit run |
| PyJWT | 2.15.1 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | OIDC/JWT signature, issuer and audience validation. | No finding in this pip-audit run |
| pypdf | 6.19.0 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | Native-first PDF text extraction for bill/document intelligence. | No finding in this pip-audit run |
| pyproj | 3.7.2 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | CRS validation and transformations for GIS/site workflows. | No finding in this pip-audit run |
| pytest | 8.4.2 | DEV_DIRECT | MIT | NON_RUNTIME_IMPORTED | Development/test runner for regression, golden and integration tests. | No finding in this pip-audit run |
| python-multipart | 0.0.20 | PROD_DIRECT | Apache-2.0 | FRAMEWORK_OR_INDIRECT_SUPPORT_OR_UNUSED | FastAPI multipart/form-data parsing support for upload endpoints. | 6 unique advisory(s) |
| shapely | 2.1.2 | PROD_DIRECT | BSD 3-Clause | RUNTIME_IMPORTED | GIS/geometry operations and obstacle/layout polygons. | No finding in this pip-audit run |
| tzdata | 2026.4 | PROD_DIRECT | Apache-2.0 | FRAMEWORK_OR_INDIRECT_SUPPORT_OR_UNUSED | Portable timezone database for deterministic profile/date handling. | No finding in this pip-audit run |
| uvicorn | 0.37.0 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | ASGI production/development server entrypoint support. | No finding in this pip-audit run |

## Full installed dependency inventory

The table below inventories every installed distribution in the validation environment. Runtime import means Vida source imports the distribution (directly or through its exposed import package); absence of a direct import does not make a transitive dependency removable.

| Package | Version | Dependency class | License | Usage classification | Required by |
|---|---:|---|---|---|---|
| annotated-types | 0.8.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pydantic |
| anyio | 4.15.1 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | httpx, httpx2, mcp, sse-starlette, starlette, watchfiles |
| attrs | 26.1.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | jsonschema, referencing |
| certifi | 2026.7.22 | TRANSITIVE | MPL-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | httpcore, httpx, pyproj, requests |
| cffi | 2.1.1 | TRANSITIVE | MIT-0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | cryptography |
| charset-normalizer | 3.5.2 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | requests |
| click | 8.5.0 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | uvicorn |
| colorama | 0.4.6 | TRANSITIVE | OSI Approved :: BSD License | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pytest |
| cryptography | 50.0.2 | TRANSITIVE | Apache-2.0 OR BSD-3-Clause | TRANSITIVE_TEST_CLI_IMPORTED | google-auth |
| earthengine-api | 1.6.11 | PROD_DIRECT | Apache-2.0 | RUNTIME_IMPORTED | - |
| et_xmlfile | 2.0.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | openpyxl |
| fastapi | 0.118.0 | PROD_DIRECT | OSI Approved :: MIT License | RUNTIME_IMPORTED | - |
| google-api-core | 2.40.0 | TRANSITIVE | Apache 2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-api-python-client, google-cloud-core, google-cloud-storage |
| google-api-python-client | 2.201.0 | TRANSITIVE | Apache 2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | earthengine-api |
| google-auth | 2.59.1 | TRANSITIVE | Apache 2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | earthengine-api, google-api-core, google-api-python-client, google-auth-httplib2, google-cloud-core, google-cloud-storage |
| google-auth-httplib2 | 0.4.4 | TRANSITIVE | Apache 2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | earthengine-api, google-api-python-client |
| google-cloud-core | 2.8.0 | TRANSITIVE | Apache 2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-cloud-storage |
| google-cloud-storage | 3.16.0 | TRANSITIVE | Apache-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | earthengine-api |
| google-crc32c | 1.9.0 | TRANSITIVE | Apache-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-cloud-storage, google-resumable-media |
| google-resumable-media | 2.11.0 | TRANSITIVE | Apache 2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-cloud-storage |
| googleapis-common-protos | 1.75.5 | TRANSITIVE | Apache-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-api-core |
| h11 | 0.16.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | httpcore, httpcore2, uvicorn |
| h5py | 3.16.0 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pvlib |
| httpcore | 1.0.9 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | httpx |
| httpcore2 | 2.13.1 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | httpx2 |
| httplib2 | 0.32.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | earthengine-api, google-api-python-client, google-auth-httplib2 |
| httptools | 0.8.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | - |
| httpx | 0.28.1 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | - |
| httpx2 | 2.13.1 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | mcp |
| idna | 3.20 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | anyio, httpx, httpx2, requests |
| iniconfig | 2.3.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pytest |
| jalali_core | 1.0.0 | TRANSITIVE | LGPL | TRANSITIVE_NOT_DIRECTLY_IMPORTED | jdatetime |
| jdatetime | 6.1.0 | PROD_DIRECT | PSF-2.0 | RUNTIME_IMPORTED | - |
| jsonschema | 4.26.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | mcp |
| jsonschema-specifications | 2025.9.1 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | jsonschema |
| mcp | 2.2.0 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | - |
| mcp-types | 2.2.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | mcp |
| numpy | 2.3.3 | PROD_DIRECT | Copyright (c) 2005-2025, NumPy Developers.
 All rights reserved.

 Redistribution and use in source  | RUNTIME_IMPORTED | h5py, pandas, pvlib, scipy, shapely |
| openpyxl | 3.1.5 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | - |
| opentelemetry-api | 1.45.0 | TRANSITIVE | Apache-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-api-core, mcp |
| packaging | 26.3 | TRANSITIVE | Apache-2.0 OR BSD-2-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pytest |
| pandas | 3.0.6 | TRANSITIVE | BSD 3-Clause License

 Copyright (c) 2008-2011, AQR Capital Management, LLC, Lambda Foundry, Inc. an | TRANSITIVE_RUNTIME_IMPORTED | pvlib |
| pip | 26.2.1 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | - |
| pluggy | 1.6.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pytest |
| proto-plus | 1.29.0 | TRANSITIVE | Apache 2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-api-core |
| protobuf | 7.36.2 | TRANSITIVE | 3-Clause BSD License | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-api-core, googleapis-common-protos, proto-plus |
| psycopg | 3.3.6 | PROD_DIRECT | LGPL-3.0-only | RUNTIME_IMPORTED | - |
| psycopg-binary | 3.3.6 | TRANSITIVE | LGPL-3.0-only | TRANSITIVE_NOT_DIRECTLY_IMPORTED | - |
| pvlib | 0.16.1 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | - |
| pyasn1 | 0.6.4 | TRANSITIVE | BSD-2-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pyasn1-modules |
| pyasn1_modules | 0.4.2 | TRANSITIVE | BSD | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-auth |
| pycparser | 3.0 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | cffi |
| pydantic | 2.13.5 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | fastapi, mcp, mcp-types |
| pydantic_core | 2.46.5 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pydantic |
| Pygments | 2.21.0 | TRANSITIVE | BSD-2-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pytest |
| PyJWT | 2.15.1 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | mcp |
| pyparsing | 3.3.3 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | httplib2 |
| pypdf | 6.19.0 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | - |
| pyproj | 3.7.2 | PROD_DIRECT | MIT | RUNTIME_IMPORTED | - |
| pytest | 8.4.2 | DEV_DIRECT | MIT | NON_RUNTIME_IMPORTED | - |
| python-dateutil | 2.9.0.post0 | TRANSITIVE | Dual License | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pandas |
| python-dotenv | 1.2.4 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | - |
| python-multipart | 0.0.20 | PROD_DIRECT | Apache-2.0 | FRAMEWORK_OR_INDIRECT_SUPPORT_OR_UNUSED | mcp |
| pytz | 2026.4 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pvlib |
| pywin32 | 312 | TRANSITIVE | PSF | TRANSITIVE_NOT_DIRECTLY_IMPORTED | mcp |
| PyYAML | 6.0.3 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | - |
| referencing | 0.37.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | jsonschema, jsonschema-specifications |
| requests | 2.34.2 | TRANSITIVE | Apache-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | earthengine-api, google-api-core, google-cloud-storage, pvlib |
| rpds-py | 2026.6.3 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | jsonschema, referencing |
| scipy | 1.18.1 | TRANSITIVE | Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers.
 All rights reserved.

 Redistributi | TRANSITIVE_NOT_DIRECTLY_IMPORTED | pvlib |
| shapely | 2.1.2 | PROD_DIRECT | BSD 3-Clause | RUNTIME_IMPORTED | - |
| six | 1.17.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | python-dateutil |
| sse-starlette | 3.0.3 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | mcp |
| starlette | 0.48.0 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_TEST_CLI_IMPORTED | fastapi, mcp |
| truststore | 0.10.4 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | httpcore2, httpx2 |
| typing_extensions | 4.16.0 | TRANSITIVE | PSF-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | anyio, fastapi, httpx2, mcp, mcp-types, opentelemetry-api, psycopg, pydantic, pydantic-core, referencing, starlette, typing-inspection |
| typing-inspection | 0.4.4 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | mcp, pydantic |
| tzdata | 2026.4 | PROD_DIRECT | Apache-2.0 | FRAMEWORK_OR_INDIRECT_SUPPORT_OR_UNUSED | pandas, psycopg, pvlib |
| uritemplate | 4.2.0 | TRANSITIVE | BSD 3-Clause OR Apache-2.0 | TRANSITIVE_NOT_DIRECTLY_IMPORTED | google-api-python-client |
| urllib3 | 2.8.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | requests |
| uvicorn | 0.37.0 | PROD_DIRECT | BSD-3-Clause | RUNTIME_IMPORTED | mcp |
| watchfiles | 1.3.0 | TRANSITIVE | MIT | TRANSITIVE_NOT_DIRECTLY_IMPORTED | - |
| websockets | 17.1 | TRANSITIVE | BSD-3-Clause | TRANSITIVE_NOT_DIRECTLY_IMPORTED | - |

## Docker base image

- Dockerfile base: python:3.12-slim (mutable tag).
- Observed registry OCI index digest: sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016.
- Observed linux/amd64 manifest: sha256:6b1f85a08c199d29d5b6d71ab9c27bd5b3b393492e01216a15758ff69c4be8b8.
- Image annotation reports Python 3.12.15-slim-trixie, created 2026-10-01, based on debian:trixie-slim.
- Recommendation for release hardening: pin the desired multi-arch or target-platform digest after CI validation; do not change it during audit.
- Base-image vulnerability status: UNVERIFIED_BY_SCANNER in this audit because Docker Scout required authentication.

## GitHub Actions supply chain

- actions/checkout@v4 (multiple jobs)
- actions/setup-python@v5
- actions/upload-artifact@v4
- These references are version tags, not commit-SHA pins. Recommendation: pin action commits after review and record update procedure.

## External binaries and donor repositories

- Authoritative tracked runtime tree contains no tracked executable/native binary extensions found by the audit glob.
- Native binaries do exist inside donor/reference repositories (for example SAM/SSC/REopt sources), but those trees are not copied by Docker and are not runtime dependencies.
- Do not execute donor binaries merely because they exist locally.

## Evidence files

- artifacts/dependency-supply-chain-inventory.json — AST/import + installed metadata inventory.
- artifacts/pip-audit.json — raw pip-audit advisory evidence.
- artifacts/sbom.cdx.json — CycloneDX SBOM generated from requirements.txt.
- downloads/_sources/SOURCE_MANIFEST.json — donor/source provenance inventory.
- docs/source_review/PRE_UPGRADE_BASELINE.md — environment and release baseline.

## A3.1 status

A3.1 AUDIT COMPLETE. No dependency upgrade, image change, GitHub Action change, donor-code execution, or production mutation was performed. Security findings require later remediation planning; they are not silently fixed inside the audit phase.
