# Battery Catalog Controlled Ingestion Backlog

Date: 2026-10-05

## Current verified local state

Current local master catalog contains:

- PV modules: 21,536
- inverters: 3,245
- batteries: 11
- total equipment records: 24,792

Current battery distribution:

- BYD: 6 records, catalog_status=LEGACY_VERIFIED_SOURCE, verification_status=VERIFIED, confidence=HIGH
- GENERIC: 5 records, catalog_status=UNVERIFIED, verification_status=UNVERIFIED, confidence=LOW

This backlog does not change those records and does not manufacture missing specifications.

## Admission policy

A battery record may be added or revised only from a registered source of one of these classes:

1. official manufacturer product page;
2. official manufacturer datasheet;
3. official manufacturer installation/user manual;
4. official certification document;
5. validated recognized dataset whose provenance is registered;
6. explicitly registered user-supplied source, remaining UNVERIFIED until independently verified.

Unknown fields remain NULL/UNKNOWN.

No value may be derived from a similarly named model, reseller listing, marketplace listing or another
battery family unless an explicit transformation/equivalence method is separately documented and
validated.

## Priority ingestion queue

The queue is a source-acquisition/work list, not a claim that a listed product is already supported.

| Priority | Manufacturer/family target | Required source gate | Status | Notes |
|---:|---|---|---|---|
| 1 | BYD existing catalog refresh | current official datasheet/manual per represented model | OPEN | Re-verify six legacy records and preserve revision history |
| 2 | Pylontech residential/commercial families | official datasheet + installation manual | OPEN | Add only explicitly documented stack/BMS limits |
| 3 | Huawei LUNA battery families | official datasheet + compatibility/manual evidence | OPEN | Keep inverter compatibility evidence model-specific |
| 4 | Sungrow battery families | official datasheet + installation/compatibility manual | OPEN | Preserve HV/LV architecture explicitly |
| 5 | Growatt battery families | official datasheet + installation/compatibility manual | OPEN | Do not infer compatibility from connector presence |
| 6 | GoodWe battery families | official datasheet + compatibility/manual evidence | OPEN | Model/revision-specific records only |
| 7 | Tesla Powerwall families | official product/datasheet/installation documents | OPEN | Integrated-system fields remain distinct from bare battery module fields |
| 8 | Dyness battery families | official datasheet + installation/manual evidence | OPEN | Series/parallel/BMS limits require explicit evidence |
| 9 | AlphaESS battery/BESS families | official datasheet/manual | OPEN | Integrated BESS architecture must be typed explicitly |
| 10 | LG Energy Solution ESS families | official datasheet/manual | OPEN | No generic chemistry defaults |

## Required field capture

Where the official source provides them, capture:

- manufacturer;
- model;
- chemistry;
- battery architecture;
- width/height/depth;
- weight;
- Vmin/Vnom/Vmax;
- capacity Ah;
- nominal kWh;
- usable kWh;
- charge/discharge current limits;
- continuous/peak/charge power limits;
- peak duration;
- C-rate/charge-C/discharge-C;
- DoD;
- SOC minimum/maximum;
- round-trip efficiency;
- cycle life;
- series/parallel limits;
- BMS description;
- CAN/RS485/Modbus metadata;
- firmware/protocol metadata where documented;
- compatible/incompatible inverter evidence;
- IP rating;
- temperature limits;
- warranty.

If a field is absent in the source, it remains NULL.

## Provenance requirements

Every source record should preserve:

- source type;
- source reference;
- source date if known;
- document SHA-256 where a document is ingested;
- document revision;
- verification status;
- confidence;
- last verified timestamp;
- notes.

Important parameter-level values should also retain parameter provenance including page/raw
label/raw value/normalized value/unit/extraction method when available.

## Verification workflow

A new source does not automatically make a record VERIFIED.

Suggested controlled sequence:

SOURCE_REGISTERED
→ INGESTED_UNVERIFIED
→ IDENTITY_CONFIRMED
→ PARAMETER_CONFLICT_CHECK
→ ENGINEERING_REVIEW
→ VERIFIED or REMAIN_UNVERIFIED

Conflicting new revisions remain CONFLICTING until explicitly resolved.

## Non-goals

This backlog does not authorize:

- scraping arbitrary retailer/marketplace specifications;
- copying values across sibling models;
- filling missing battery limits from generic chemistry assumptions;
- assuming BMS compatibility from CAN/RS485 presence;
- treating record existence as verification;
- silently replacing legacy records.

