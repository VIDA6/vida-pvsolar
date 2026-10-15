# Professional Persian Report Studio Architecture

Vida uses one canonical presentation model: app/platform/reporting.py.

Engineering truth flows only downstream:
Engineering Result -> Validation -> Engineering Review -> EngineeringReport -> Renderer -> Artifact.

Report Studio may format, group, order and visualize existing values. It may not calculate missing
engineering values, create missing engineering sections, or change evidence/validation semantics.

Implemented runtime:
- canonical typed EngineeringReport
- Persian-first RTL HTML
- mixed Persian/Latin engineering identifiers
- deterministic HTML artifacts
- deterministic SVG charts for validated simple chart families
- deterministic canonical Diagram -> SVG
- bounded report template registry
- license-aware font registry

Foundation boundaries:
- managed font binary ingestion/glyph QA
- Wind Rose
- engineering Sankey
- PDF renderer and PDF visual QA
- issued report artifact manifest/revision snapshot

PDF remains renderer-independent and FOUNDATION_ONLY until deployment-safe Persian visual QA passes.
