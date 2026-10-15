# SOURCE MANIFEST RECONCILIATION — 2026-10-04

Generated: 2026-10-04T07:29:10.726917+00:00

## Immutable acquisition evidence

- Authoritative verified snapshot: VIDA_PVSOLAR_GITHUB_SOURCE_ACQUISITION_2026-10-04/SOURCE_MANIFEST_VERIFIED_2026-10-04.json
- SHA-256: 3830520a31135912a84fb079f7479ce3f4297e174773f791c19fad4ec6c79d53
- This file is historical acquisition evidence and is not overwritten.

## Pre-reconciliation manifest evidence

- Previous current manifest copied to artifacts/SOURCE_MANIFEST_PRE_RECONCILIATION_2026-10-04.json before canonical rewrite.
- SHA-256: b53e2dd87838621b32fa27f8fd6c112d868add45dd7aad4927690fc0dfb9bec4

## Classification reconciliation

| Tier | Source | Commit | Verified acquisition | Pre-reconcile manifest | Final A2 class | License evidence |
|---:|---|---|---|---|---|---|
| 1 | bifacial_radiance | aac0f884484c | ADAPT_AND_INTEGRATE | ADAPT_AND_INTEGRATE | **ADAPT** | BSD-3-Clause |
| 1 | BLAST-Lite | b093495b47dc | ADAPT_AND_INTEGRATE | ADAPT_AND_INTEGRATE | **ADAPT** | BSD-3-Clause |
| 1 | pandapower | 4c4d8620ea85 | EXTERNAL_SOLVER | EXTERNAL_TOOL_ADAPTER | **ADAPT** | BSD-3-Clause |
| 1 | pvanalytics | 06fd59694b2a | DIRECTLY_REUSABLE | ADAPT_AND_INTEGRATE | **DIRECT_REUSE** | MIT |
| 1 | PVDegradationTools | fd5c616e3b69 | ADAPT_AND_INTEGRATE | ADAPT_AND_INTEGRATE | **ADAPT** | BSD-3-Clause |
| 2 | PVMismatch | b391a98c5ded | REFERENCE_ONLY | ADAPT_AND_INTEGRATE | **ADAPT** | BSD-3-Clause |
| 1 | rdtools | b5eb6e2d76f1 | ADAPT_AND_INTEGRATE | ADAPT_AND_INTEGRATE | **DIRECT_REUSE** | MIT |
| 2 | REopt.jl | c6cbd13623ae | REFERENCE_ONLY | REFERENCE_ONLY | **REFERENCE** | Apache-2.0 |
| 2 | reV | a865fbde598b | REFERENCE_ONLY | REFERENCE_ONLY | **REFERENCE** | BSD-3-Clause |
| 2 | reVX | d260eee755ce | ADAPT_AND_INTEGRATE | REFERENCE_ONLY | **REFERENCE** | BSD-3-Clause |
| 2 | SAM | 3cd4af6142cc | REFERENCE_ONLY | REFERENCE_ONLY | **REFERENCE** | BSD-3-Clause |
| 1 | simbench | 876e7a7be470 | REFERENCE_DATASET | REFERENCE_ONLY | **REFERENCE** | BSD-3-Clause code + ODbL-1.0/DbCL-1.0 data |
| 2 | ssc | ba7a7968a115 | LICENSE_REVIEW_REQUIRED | EXTERNAL_TOOL_ADAPTER | **REFERENCE** | BSD-3-Clause top-level; bundled LGPL/MPL components |

## Decision notes

- bifacial_radiance: ADAPT, but only as higher-fidelity external validation/adapter; Vida already has direct 3D shading and tracker/bifacial implementations.
- pandapower: ADAPT as an isolated solver boundary. Direct install is currently incompatible with audit-host pandas because pandapower requires pandas~=2.3 while the current environment has pandas 3.0.6.
- simbench: REFERENCE because network/profile data carry ODbL/DbCL obligations; use as external golden/benchmark data.
- pvanalytics: DIRECT_REUSE via optional pinned dependency/wrapper; its analytics fill clipping/QC gaps without replacing basic Vida performance metrics.
- BLAST-Lite: ADAPT; direct co-install is blocked by numpy<2.0 while Vida uses numpy 2.3.3.
- PVDegradationTools: ADAPT selected bounded models only; dependency surface is too broad for unconditional Core use.
- rdtools: DIRECT_REUSE via optional advanced-analytics wrapper; current pvlib version satisfies its lower bound.
- reVX: REFERENCE; current snapshot requires numpy>=2.4.2 and is utility-scale/geospatial/transmission oriented.
- SSC: REFERENCE with license-review blocker; top-level BSD does not erase bundled LGPL solver licenses.
- PVMismatch: ADAPT because electrical mismatch is a real Vida gap, but package age/compatibility require isolation and golden testing.

## Source identity conclusion

- For all 13 verified acquisition repositories, local commit and branch matched the immutable verified snapshot during reconciliation.
- Classification drift was therefore policy/engineering drift, not source-revision drift.
- The canonical SOURCE_MANIFEST generated after forensic hashing will include local tree hashes and final A2 classifications.
