# Capability Registry v2

Date: 2026-10-05

## Purpose

Capability Registry v2 separates **static capability maturity** from **transient runtime readiness**.
A configured provider, installed desktop application, adapter class, schema, or source repository must
not by itself become a locally operational Vida capability.

The canonical source remains:

`app/platform/capabilities.py`

Generated artifacts must be regenerated from that source.

## Canonical static states

The status vocabulary is exactly:

1. `IMPLEMENTED`
2. `FOUNDATION_ONLY`
3. `HOST_REQUIRED`
4. `EXTERNAL_CREDENTIAL_REQUIRED`
5. `NOT_IMPLEMENTED`

### IMPLEMENTED

The Vida backend can execute the capability with its declared normal runtime dependencies and within
its tested limitations.

Examples include the Vida-native engineering engines, local catalog/search, PVGIS adapter, pvlib
runtime features and validated oemof.solph annual planning.

An external Python/library dependency or public remote endpoint does **not** automatically require a
different status. The question is whether ordinary Vida runtime can execute the declared capability
without a separate authorized desktop host or private credential/project entitlement.

### FOUNDATION_ONLY

Schema, adapter boundary, workflow, or partial implementation exists, but the full claimed
engineering behavior is not executable and validated.

Foundation capability names are excluded from `operational()`.

### HOST_REQUIRED

The workflow requires an authorized host/native desktop application that the backend itself cannot
execute.

Current explicit examples:

- `pvsyst_desktop_execution`
- `sketchup_desktop_execution`
- `sam_desktop_execution`

Host installation/presence is runtime readiness, not static maturity.

PVsyst PAN/OND text parsing remains a separate backend-executable `IMPLEMENTED` capability.

### EXTERNAL_CREDENTIAL_REQUIRED

The backend adapter/runtime boundary exists, but meaningful execution requires an external
credential, eligible project, API entitlement, or equivalent provider authorization.

Current explicit examples:

- `google_solar`
- `earth_engine`

A configured API key/project does not mutate static capability status to IMPLEMENTED.
Provider readiness is reported separately and LIVE requires a successful current authorized
operation under the provider-specific rules.

### NOT_IMPLEMENTED

No executable implementation sufficient for the capability exists.

In the canonical registry, NOT_IMPLEMENTED entries carry no fake module/method/test proof.

## Static maturity vs runtime readiness

Static maturity answers:

> What kind of capability is this in the Vida architecture?

Runtime readiness answers:

> Can this configured runtime use the provider/host right now?

These are intentionally independent.

Examples:

- Google Solar static status: `EXTERNAL_CREDENTIAL_REQUIRED`
- Google Solar readiness: project-native states such as
  `GOOGLE_SOLAR_UNAVAILABLE` or `GOOGLE_SOLAR_READY_NOT_LIVE`
- PVsyst Desktop static status: `HOST_REQUIRED`
- PVsyst Desktop readiness: `HOST_CAPABILITY_REQUIRED` until an authorized host actually executes it

No static state is promoted to LIVE from configuration alone.

## Public surfaces

`get_capabilities` exposes:

- `capability_status_vocabulary`
- `feature_registry`
- `platform_operational_features`
- `runtime_readiness`

The REST `/capabilities` route delegates to the same canonical function as MCP, avoiding a second
status registry.

Plugin compatibility reports all five static states and preserves the same truth rule.

## Operational semantics

`operational()` contains **only** features whose static status is `IMPLEMENTED`.

It excludes:

- FOUNDATION_ONLY
- HOST_REQUIRED
- EXTERNAL_CREDENTIAL_REQUIRED
- NOT_IMPLEMENTED

This is deliberate even when a host application happens to be installed or a provider happens to be
configured.

## Migration decisions

The following changes are intentional:

- Google Solar: IMPLEMENTED -> EXTERNAL_CREDENTIAL_REQUIRED
- Earth Engine initialization/authorization probe: IMPLEMENTED -> EXTERNAL_CREDENTIAL_REQUIRED
- PVsyst Desktop execution: explicit HOST_REQUIRED capability added
- SketchUp Desktop execution: explicit HOST_REQUIRED capability added
- NREL SAM Desktop execution: explicit HOST_REQUIRED capability added
- PVsyst PAN/OND backend parsing remains IMPLEMENTED
- Earth Engine solar-resource query remains FOUNDATION_ONLY
- PVGIS remains IMPLEMENTED because the backend has an executable tested adapter and does not require
  private project credentials
- runtime libraries such as pvlib/oemof remain normal IMPLEMENTED dependencies when their tested
  capability executes inside ordinary Vida runtime

## Tests

Primary validation:

- `tests/test_capability_registry_v2.py`
- `tests/test_feature_registry_semantics.py`
- `tests/test_platform_security.py`
- `tests/test_mcp_wiring.py`
- `tests/test_api.py`

Required invariants include:

- exactly five accepted static states;
- invalid state rejection;
- HOST_REQUIRED excluded from local operational features;
- EXTERNAL_CREDENTIAL_REQUIRED excluded from local operational features;
- provider configuration changes readiness, not static maturity;
- generated feature matrix parity;
- MCP capability parity;
- REST capability parity;
- plugin compatibility exposes the five-state vocabulary.

## Current explicit boundaries

This registry does not claim provider health, desktop execution, entitlement, billing state, account
authorization, or network reachability merely from static metadata.

A skill, plugin file, adapter class, config field, schema, local source snapshot or donor repository
is never sufficient evidence for IMPLEMENTED or LIVE status.
