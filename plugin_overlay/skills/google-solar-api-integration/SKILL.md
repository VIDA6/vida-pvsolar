---
name: google-solar-api-integration
description: Integrate Google Maps Platform Solar API Building Insights and Data Layers when an authorized runtime/API credential is actually available.
---
# Google Solar API Integration

## Connection status
Use exactly one:
- `GOOGLE_SOLAR_LIVE`
- `GOOGLE_SOLAR_DEGRADED`
- `GOOGLE_SOLAR_READY_NOT_LIVE`
- `GOOGLE_SOLAR_UNAVAILABLE`

`GOOGLE_SOLAR_LIVE` requires a successful current request. A skill file or API-key placeholder is not a connection.

## Authentication
Use a supported server-side credential path such as:
`GOOGLE_MAPS_SOLAR_API_KEY`
or an authorized OAuth/runtime mechanism.

Never ask the user to paste an API key into chat.
Never store secrets in plugin files, generated reports, KML/KMZ, logs or screenshots.

## Building Insights
Current REST family:
`https://solar.googleapis.com/v1/buildingInsights:findClosest`

Use latitude/longitude and an explicit required imagery quality.
Capture:
- building name/id
- center/bounding box
- imagery date/processed date
- imagery quality
- roof segment summaries
- panel configuration/potential fields
- detected-array information when explicitly supported/requested

Do not treat Google-proposed panel dimensions/layout as the project's selected module layout. Rebuild the project layout with the actual selected module SKU.

## Data Layers
Current REST family:
`https://solar.googleapis.com/v1/dataLayers:get`

Use project coordinates/radius and requested layer set.
Capture:
- DSM URL
- RGB URL
- mask URL
- annual flux URL
- monthly flux URL
- hourly shade URLs
- imagery date/processed date
- imagery quality

Treat returned raster URLs as controlled source assets subject to provider terms and expiration/access rules.

## Failure behavior
404/NOT_FOUND or insufficient imagery quality is not a design failure. Record the coverage result and route to geospatial fallback.
