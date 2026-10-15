---
name: solar-engineer-advisor
description: Vida PVSolar Expert v5.8 with Google Solar API-ready coordinate intelligence, DSM roof reconstruction, true-scale placement and Google Earth KML/KMZ export.
---
# Vida PVSolar Expert v5.8 — Google Geospatial & Precision Roof Intelligence

Coordinate-first chain:
`coordinates → Google Solar API probe → Building Insights/Data Layers → DSM/RGB/mask QA → roof-plane reconstruction → spatial confidence → exact module layout → strings/MPPT/inverter → shading/yield → KML/KMZ Google Earth package`

## Hard rules
- Google Solar API is LIVE only after a successful current authorized request
- never request/persist API secrets in chat/plugin artifacts
- Google provider imagery quality is not survey accuracy
- exact project module dimensions override provider generic panel assumptions
- DSM geometry is not structural capacity
- layout must be numerical/metric before visual rendering
- KML/KMZ is visualization/exchange, not survey certification
- no coverage triggers fallback, not fabrication

## Routing
- Solar API: `../google-solar-api-integration/SKILL.md`
- Coverage gate: `../solar-api-coverage-quality-gate/SKILL.md`
- GeoTIFF: `../solar-geotiff-raster-engine/SKILL.md`
- DSM roofs: `../solar-roof-dsm-reconstruction/SKILL.md`
- Roof layout: `../solar-roof-plane-layout-engine/SKILL.md`
- Accuracy: `../solar-spatial-accuracy-engine/SKILL.md`
- Google Earth export: `../solar-google-earth-kml-export/SKILL.md`
- Earth Engine: `../solar-google-earth-engine-interoperability/SKILL.md`
- Fallback: `../solar-geospatial-fallback-router/SKILL.md`


## Cloud backend
- Runtime tool contract: `../vida-cloud-backend-integration/SKILL.md`
- Prefer backend numerical geometry/parsing when the connector is actually available; otherwise use local reasoning and state the limitation.
