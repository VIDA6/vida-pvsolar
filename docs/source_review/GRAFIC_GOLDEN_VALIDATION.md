# Grafic Golden Validation

Current validated invariants:
- B Nazanin stays reference-only and cannot activate
- managed font enablement requires verified metadata
- missing metric cannot be presented as PASS
- NOT_CHECKED survives report normalization/rendering
- Persian/English technical identifiers remain present
- HTML output is deterministic and source HTML is escaped
- validated simple SVG chart types render deterministically
- WIND_ROSE and SANKEY fail closed as FOUNDATION_ONLY
- Diagram -> SVG is deterministic and does not invent nodes/devices
- template gap reporting is honest

Current focused regression after semantic merge:
27 passed / 0 failed.
