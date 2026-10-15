---
name: solar-spatial-accuracy-engine
description: Quantify and communicate geometry confidence, spatial resolution, source age and error propagation for coordinate-to-layout engineering.
---
# Spatial Accuracy & Confidence

Record separately:
- provider imagery quality
- pixel resolution
- imagery date
- georeferencing/source type
- roof-plane fit residual
- footprint confidence
- vertical/DSM confidence
- user/survey corroboration

Never translate 0.1 m/pixel imagery into ±0.1 m survey accuracy.

Classify outputs:
- SCREENING
- PRELIMINARY
- DESIGN-ASSIST
- SURVEY-VERIFIED

Only project survey/CAD/BIM or equivalent verified control may support `SURVEY-VERIFIED`.
