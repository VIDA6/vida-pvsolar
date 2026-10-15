# Engineering Chart Rendering

Implemented deterministic SVG:
LINE, BAR, STACKED_BAR, AREA, SCATTER, HISTOGRAM, HEATMAP, WATERFALL.

Charts are presentation only and consume explicit canonical values.

Missing/invalid values are not manufactured.

Still FOUNDATION_ONLY:
- WIND_ROSE: requires canonical validated wind-direction/speed-bin semantics and golden tests.
- SANKEY: requires canonical explicit energy-flow values and conservation validation.

The renderer must escape labels/titles and remain bounded in dimensions/data size.
