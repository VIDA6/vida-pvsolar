# Grafic Report Studio Integration Register

Date: 2026-10-05
Source: D:\Vida_PVSolar_AI_Files\grafic
Authority: current D:\vida-pvsolar repository

| Source path | Target path | Classification | Useful functionality | Overlap / target difference | Decision | Merge | Tests | Final status |
|---|---|---|---|---|---|---|---|---|
| README.md | README.md | TARGET_NEWER / OBSOLETE_REFERENCE | standalone pack overview | Vida README contains broader current system truth | preserve target | no | no | skipped |
| app/platform/reporting.py | same | ALREADY_INTEGRATED | canonical EngineeringReport presentation model | byte-identical | preserve | no | existing | integrated |
| app/services/report_fonts.py | same | ALREADY_INTEGRATED | license-aware FontRegistry / managed activation | byte-identical | preserve | no | existing | integrated |
| app/services/report_studio.py | same | ALREADY_INTEGRATED | Persian RTL HTML, evidence/validation presentation, PDF boundary | byte-identical | preserve | no | existing | integrated |
| app/services/report_charts.py | same | SOURCE_NEWER | deterministic LINE/BAR/STACKED_BAR/AREA/SCATTER/HISTOGRAM/HEATMAP/WATERFALL SVG | target only supported LINE/BAR | merge source implementation | yes | port extension invariants | integrated |
| app/services/report_diagrams.py | same | NEW_FILE | deterministic canonical Diagram -> SVG without invented nodes | no report-specific SVG renderer existed | add Vida presentation adapter | yes | deterministic/no-invention | integrated |
| app/services/report_templates.py | same | NEW_FILE | bounded template registry, gap reporting, presentation-only ordering | no report template registry existed | add | yes | gap honesty | integrated |
| docs/STATUS_AND_HANDOFF.md | docs/STATUS_AND_HANDOFF.md | OBSOLETE_REFERENCE | standalone pack handoff | canonical Vida continuation files are newer/authoritative | do not copy | no | no | reference only |
| tests/conftest.py | tests/conftest.py | OBSOLETE_REFERENCE | standalone import-path helper | Vida pytest root/config already resolves app package | do not copy | no | no | skipped |
| tests/test_report_extensions.py | same | NEW_FILE | chart/template/diagram invariants | missing from Vida suite | port as real Vida tests | yes | itself | integrated |
| tests/test_report_studio.py | same | DIVERGED | shared reporting/font/security invariants | target differed only in old chart error expectation | preserve target tests and update assertion for explicit FOUNDATION_ONLY complex charts | selective | existing | integrated |

## Maturity preserved

Implemented SVG chart types after merge:
- LINE
- BAR
- STACKED_BAR
- AREA
- SCATTER
- HISTOGRAM
- HEATMAP
- WATERFALL

Still FOUNDATION_ONLY:
- WIND_ROSE
- SANKEY

PDF rendering remains FOUNDATION_ONLY.

B Nazanin remains REFERENCE_ONLY, disabled and non-embeddable.

No donor __pycache__, .pyc, archive, executable, arbitrary font binary or wholesale app tree was copied.

## Presentation-only boundary

Report charts, diagrams and templates visualize/reorder existing engineering truth only.
They do not calculate engineering values, invent missing report sections or create diagram devices
that are absent from canonical source models.
