# Phase 19 — Final Capability Registry Audit

Date: 2026-10-05

## Purpose

Phase 19 audits high-risk capability claims against the actual Vida backend boundary.

The objective is not to maximize IMPLEMENTED counts. The objective is to preserve accurate static
maturity while keeping runtime/provider readiness separate.

Primary validation:
- `tests/test_phase19_capability_registry_audit.py`
- `tests/test_capability_registry_v2.py`

## Audited capability statuses

| Capability | Final static status | Reason |
|---|---|---|
| PVsyst PAN/OND catalog validation | IMPLEMENTED | Text-file parsing/catalog validation runs in backend |
| PVsyst desktop execution | HOST_REQUIRED | Native desktop execution requires authorized host |
| SketchUp desktop execution | HOST_REQUIRED | Native SketchUp requires authorized host |
| NREL SAM desktop execution | HOST_REQUIRED | Native SAM requires authorized host |
| Google Solar | EXTERNAL_CREDENTIAL_REQUIRED | Billing-enabled provider credential/entitlement required |
| Earth Engine initialization | EXTERNAL_CREDENTIAL_REQUIRED | Eligible project/authorization required |
| Earth Engine solar-resource query | FOUNDATION_ONLY | No validated dataset query runtime |
| Earth Engine geospatial provider boundary | FOUNDATION_ONLY | No concrete imagery/terrain/elevation query adapter |
| Geospatial provider abstraction | IMPLEMENTED | Normalized provider contract/adapters are implemented |
| Geocode provider contract | FOUNDATION_ONLY | No canonical provider configured |
| OCR runtime | FOUNDATION_ONLY | No OCR engine/service bundled in Core |
| Datasheet parameter extraction v2 | IMPLEMENTED | Supported explicit labels/units execute now |
| General datasheet intelligence foundation | FOUNDATION_ONLY | Broader universal parsing is not implemented |
| Automatic datasheet ingestion | NOT_IMPLEMENTED | No automatic official-source resolver/fetch/OCR ingestion |
| Diagram API | IMPLEMENTED | Typed deterministic JSON/Mermaid + REST/MCP execute |
| Rooftop Intelligence v2 | IMPLEMENTED | Explicit supplied/provider geometry workflow executes |
| Building-stock profile adapters | FOUNDATION_ONLY | No active ResStock/ComStock/EnergyPlus/OpenStudio adapter |
| Direct 3D shading | IMPLEMENTED | Explicit direct-beam geometric occlusion executes |
| Integrated 3D layout/shading | FOUNDATION_ONLY | No automatic reconstruction/joint optimizer |

## Static maturity versus readiness

The registry uses exactly five static states:

1. IMPLEMENTED
2. FOUNDATION_ONLY
3. HOST_REQUIRED
4. EXTERNAL_CREDENTIAL_REQUIRED
5. NOT_IMPLEMENTED

There is intentionally no static LIVE state.

Provider configuration or host metadata does not mutate static maturity.

Examples:

- a configured Google Solar key yields READY_NOT_LIVE, not IMPLEMENTED/LIVE promotion;
- an Earth Engine project/service-account setting does not promote dataset-query capability;
- desktop metadata may identify a previously verified host, but backend_native_execution remains false
  and current state remains HOST_CAPABILITY_REQUIRED.

## Desktop boundaries

PVsyst, SketchUp and SAM readiness metadata explicitly preserve:

- integration_mode = host-assisted-desktop;
- capability_status = HOST_REQUIRED;
- backend_native_execution = false;
- state = HOST_CAPABILITY_REQUIRED.

A previous host verification is not treated as current cloud execution readiness.

## Provider / imagery boundaries

`geospatial_provider_abstraction` is IMPLEMENTED because the Vida-owned normalized provider contract
and wrappers execute.

That does not promote provider-specific data access:

- Google Solar remains EXTERNAL_CREDENTIAL_REQUIRED;
- Earth Engine dataset queries remain FOUNDATION_ONLY;
- geocoding remains FOUNDATION_ONLY;
- no bounding-box-to-roof-footprint fabrication is allowed.

## Datasheet distinction

Supported deterministic parameter extraction is IMPLEMENTED.

Automatic datasheet ingestion remains NOT_IMPLEMENTED.

Those are deliberately separate:
- parsing a supplied text/document is not the same as discovering an official source;
- successful extraction does not imply VERIFIED equipment data;
- public extraction remains read-only.

## 3D / building distinction

Direct-beam geometric shading on explicit geometry is IMPLEMENTED.

Broader 3D/building automation remains bounded:
- no automatic roof/terrain reconstruction;
- no joint geometric/electrical 3D optimizer;
- no active ResStock/ComStock/EnergyPlus/OpenStudio building-stock adapter.

## Public tool boundary

Geocode/reverse-geocode are not MCP tools while the provider contract is FOUNDATION_ONLY.

Diagram, rooftop, datasheet extraction and unified engineering pipeline are public only because their
backend path, typed schema, authorization policy and tests exist.

## Validation result

Phase 19 focused registry audit:
- 15 passed
- 0 failed
- 1 warning
- 5.59s

The warning is the existing Starlette TestClient / anyio deprecation warning.

## Conclusion

No static capability status required promotion or demotion during Phase 19.

The current registry correctly distinguishes:
- executable Vida-owned capability;
- architecture/foundation only;
- host-required desktop execution;
- external-credential provider execution;
- not implemented behavior.
