# Duplicate / Stale Register

This is a classification register, not deletion authorization.

| Component | Status | Canonical target | Evidence/handling |
|---|---|---|---|
| vida-pvsolar-plugin-1.0.4-websites | STALE_EXTRACTED_PLUGIN | Immutable plugin ZIP baseline when available | PC-06 extracted tree differs from historical immutable package counts; use only for drift review. |
| plugin_overlay | LEGACY_PLUGIN_IDENTITY | Current plugin identity/backend contract | Old solar-engineer-advisor v5.9.0 overlay; not a second current plugin. |
| downloads/_sources/plugin-samples-main | COMPOSITE_BUNDLE | Individual upstream repositories | Contains copied/mixed repositories/assets; no wholesale reuse. |
| nested vida-pvsolar historical trees | LEGACY/NONCANONICAL | D:/vida-pvsolar | Historical nested trees are not authoritative runtime root. |
| SOURCE_MANIFEST_VERIFIED copy under downloads/_sources | NONAUTHORITATIVE_VERIFIED_COPY | VIDA_PVSOLAR_GITHUB_SOURCE_ACQUISITION_2026-10-04/SOURCE_MANIFEST_VERIFIED_2026-10-04.* | Hash differs from immutable acquisition snapshot; preserve but do not use as authoritative historical evidence. |
