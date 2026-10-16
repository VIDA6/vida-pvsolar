# Stage F — PVsyst PAN / OND Validation

Date: 2026-10-03
Repository: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`

## Installed Software Verification

Verified executable:

`C:\Program Files\PVsyst8.1.4\PVsyst.exe`

Observed file metadata:

- ProductVersion: 8.1.4.48838
- FileVersion: 8.1.4.48838
- Install registry display version: 8.1.4

Vida keeps installed-software presence separate from backend native-execution capability.
## Capability Separation

Implemented backend capability:

`pvsyst_pan_ond_catalog_validation`

This means Vida can parse supported PAN/OND text fields and bridge them into controlled catalog ingestion.

It does **not** mean Vida can drive or execute the native PVsyst GUI/CLI as part of backend engineering runtime.

Native PVsyst execution/equivalence is not claimed.

## PAN Flow

```text
PAN
↓
parse supported text fields
↓
normalize explicit known semantics
↓
provenance-bearing PVModuleCatalogRecord
↓
controlled ingestion / revision
↓
catalog search + revision pin
↓
module-inverter compatibility
```
## OND Flow

```text
OND
↓
parse supported text fields
↓
normalize explicit known semantics
↓
provenance-bearing InverterCatalogRecord
↓
controlled ingestion / revision
↓
catalog search + revision pin
↓
module-inverter compatibility
```

Imported PAN/OND records remain UNVERIFIED unless stronger evidence exists.

Unknown/ambiguous values remain missing rather than invented.
## Provenance

Each imported file records:

- file SHA-256
- PVsyst source type: PVSYST_PAN or PVSYST_OND
- parser version
- raw key/value provenance for mapped parameters
- source reference
- verification status
- confidence

Current parser intentionally does not auto-normalize ambiguous temperature-coefficient dialects/units.

## Conflict Policy

If a PAN/OND revision conflicts with an existing stronger/official record:

`DO NOT SILENTLY OVERWRITE`

Controlled ingestion records the difference in:

`equipment_spec_conflict`

and marks the incoming revision:

- conflict_status = OPEN
- verification_status = CONFLICTING

until explicit resolution.
## Validation Evidence

Focused round-trip validates:

- PAN -> module catalog
- OND -> inverter catalog
- search/selector visibility
- revision pinning
- compatibility-engine consumption
- source hash preservation

Conflict test validates an official 620 W module versus incoming 625 W PAN revision and confirms an OPEN pmax_w conflict.

Focused suite:

- pvsyst round-trip tests
- controlled equipment ingestion tests
- module/inverter compatibility tests

Result:

**20 passed, 0 failed**
