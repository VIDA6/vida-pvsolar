# Stage F — PVsyst PAN / OND Validation

Date: 2026-10-03
Repository: `D:\vida-pvsolar`

## Installed Software

Verified executable:

`C:\Program Files\PVsyst8.1.4\PVsyst.exe`

File/Product version:

`8.1.4.48838`

Vida does not invoke undocumented/native PVsyst internals and makes no simulation-equivalence claim.
## PAN / OND Bridge

Implemented:

`app/services/pvsyst_catalog.py`

Flow:

```text
PAN / OND
↓
Vida text parser
↓
SHA-256 + source provenance
↓
CatalogRecord
↓
controlled ingestion
↓
catalog selector + revision pin
↓
compatibility engine
```

PAN source type: `PVSYST_PAN`
OND source type: `PVSYST_OND`.
Mapped PAN fields include explicit normalized values such as:

- manufacturer / model
- PNom -> pmax_w
- Voc / Vmp
- Isc / Imp
- Width / Height / Depth / Weight
- VMaxIEC

Mapped OND fields include:

- manufacturer / model
- PNomConv / PMaxOUT
- PNomDC / PMaxDC
- VMppMin / VMPPMax
- VAbsMax
- INomAC
- NbInputs / NbMPPT
- conservative MonoTri phase mapping
## Validation / Conflict Policy

PAN/OND records are imported as UNVERIFIED unless separately verified.

File SHA-256 is preserved in equipment source provenance.

Temperature-coefficient fields are deliberately not auto-mapped by the bridge because PVsyst PAN coefficient units/dialects require explicit validation.

If a PAN/OND revision conflicts with an existing non-null specification:

- a new immutable revision is written
- conflict_status = OPEN
- verification_status = CONFLICTING
- `equipment_spec_conflict` records old/new values
- no silent source preference is applied
## Focused Round-Trip

Verified:

- PAN -> controlled ingestion -> module catalog search
- OND -> controlled ingestion -> inverter catalog search
- revision-pinned selection
- module/inverter compatibility resolution from catalog
- source type and file hash preserved
- official-source vs PAN conflict recorded explicitly

Focused regression:

**10 passed, 0 failed**

Compatibility may correctly return UNVERIFIED when PAN/OND omit critical values or validated temperature coefficients. Missing evidence is not fabricated.
