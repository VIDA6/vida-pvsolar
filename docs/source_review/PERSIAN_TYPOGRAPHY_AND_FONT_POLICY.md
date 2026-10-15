# Persian Typography and Font Policy

Persian is the first-class report language target.

Requirements:
- real RTL document direction
- readable mixed Persian/English engineering strings
- SI units/model numbers remain technically intact
- source text is escaped before HTML/SVG emission

Font policy:
- font registry is license-aware
- B Nazanin = REFERENCE_ONLY, disabled, non-embeddable
- arbitrary request-supplied font filesystem paths are prohibited
- managed activation requires a controlled asset reference and SHA-256 plus license/embedding/glyph evidence
- no arbitrary font binaries are vendored by this integration

Reviewed safe-font candidates remain subject to actual redistribution/embedding and glyph verification.
