# Persian Font Source Policy

Date: 2026-10-05

## Source pack

Curated source library:
`VIDA_PERSIAN_FONT_SOURCES_2026-10-05`

The pack is treated as an asset/build reference library, not as an automatic runtime dependency.

## Preferred families

### UI / reports
1. Vazirmatn
2. Estedad
3. Sahel

### Display / editorial
1. Markazi Text
2. Lalezar
3. Nika

### Legacy open
- Shabnam
- Samim
- Gandom

## Licensing

- Vazirmatn: SIL OFL 1.1
- Estedad: SIL OFL 1.1
- Sahel: SIL OFL 1.1
- Lalezar: SIL OFL 1.1
- Markazi Text: SIL OFL 1.1
- Nika: SIL OFL 1.1
- Shabnam/Samim/Gandom: OFL 1.1 with inherited Apache-2.0 glyph data

B Nazanin remains REFERENCE_ONLY / LICENSE_UNVERIFIED.

Do not vendor or redistribute an arbitrary BNazanin binary from third-party font sites.

## Runtime/build rule

Editable source files are authoritative. The curated pack intentionally contains source/build
materials rather than a production-ready webfont bundle.

Incidental specimen or historical TTF/OTF files found inside upstream documentation/specimen trees
must not be adopted as Vida production assets merely because they exist.

A future UI/report font build step must:

- select one approved source family;
- use the pinned upstream commit recorded in ACQUISITION_LOG.csv;
- build reproducibly;
- preserve OFL/license notices;
- produce only the formats actually needed by the target surface;
- record generated-asset hashes;
- avoid embedding unrelated specimen fonts;
- avoid changing backend engineering calculations.

## Current integration status

- Vida Core runtime dependency: NONE
- UI asset integration: NOT YET WIRED
- PDF/report font embedding: NOT YET WIRED
- Source provenance: RECORDED
- License review: PASSED for open families
- B Nazanin redistribution: BLOCKED / LICENSE_UNVERIFIED

## Default decision for future Persian output

For new Vida-owned Persian UI and report work, use Vazirmatn unless a surface-specific typography
requirement justifies another approved family.

Do not silently replace a user-requested licensed legacy font in an existing document. Preserve the
requested/local font where licensing and the execution environment allow it; otherwise report the
substitution explicitly.
