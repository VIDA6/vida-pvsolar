# Phase 9 — GIS / Site Intelligence / Solar Resource / Site Suitability

Date: 2026-10-03
Repository: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`

## Baseline

Repository-wide baseline before Phase 9:

- 373 passed
- 0 failed
- 1 known Starlette/anyio warning

No deploy, push main, merge main, Render-live mutation, or Production DB mutation was performed.

## GIS Engine

Implemented in:

- `app/platform/gis.py`
- `app/services/gis.py`
- `app/site_api.py`

Capabilities:

- GeoJSON geometry validation
- explicit safe repair with `shapely.make_valid`
- CRS parsing and transformation with pyproj
- projected area/perimeter/centroid
- automatic UTM selection for single-zone sites
- explicit local AEQD fallback for cross-zone/high-latitude cases
- buffer
- intersection
- difference
- union
- contains
- intersects
- metric distance
- usable-area calculation from hard exclusions and setbacks

Metric operations never use raw longitude/latitude degrees.

Cross-UTM sites are explicitly flagged and use a local azimuthal-equidistant working CRS.

Results are engineering/screening geometry and are not cadastral or survey certification.
## Solar Resource

Implemented provider contract:

- PVGIS
- User Weather
- Measured Weather
- Earth Engine foundation/status only

Operational sources:

- PVGIS 5.3 TMY
- user-supplied timezone-aware resource points
- measured timezone-aware resource points

Normalized fields:

- timestamp
- GHI
- DNI
- DHI
- temperature
- wind speed
- timezone
- source
- quality
- confidence

PVGIS is explicitly pinned to the official versioned v5.3 TMY endpoint:

`https://re.jrc.ec.europa.eu/api/v5_3/tmy`

Official JRC documentation reviewed:

- `https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/api-non-interactive-service_en`
- `https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/pvgis-5-tools/pvgis-typical-meteorological-year-tmy-generator_en`

PVGIS 6 is treated as a separate/newer API family and no equivalence is claimed.

Current live smoke check at latitude 35.7 / longitude 51.4 returned:

- state: LIVE
- points: 8760
- annual GHI: 1813.41 kWh/m2
- minimum temperature: -13.29 °C
- maximum temperature: 36.8 °C
- mean wind speed: 1.70 m/s

These values are provider output for the smoke-test location and are not hard-coded design defaults.
## Terrain and Site Intelligence

Implemented in:

- `app/platform/site_intelligence.py`
- `app/services/site_intelligence.py`

Site model includes:

- site_id
- project_id
- latitude / longitude
- site_type
- geometry / CRS
- area / perimeter
- source / confidence
- observations
- terrain samples
- solar resource
- DesignConditions bridge

Terrain summary includes:

- minimum elevation
- maximum elevation
- mean elevation
- mean slope
- circular mean aspect
- terrain variability
- sample count
- source
- confidence

Missing terrain/resource layers are never synthesized.

Core completeness is based on evidenced availability of:

- mean elevation
- slope
- aspect
- annual GHI
- annual DNI
- annual DHI

Missing core metrics reduce completeness/confidence and are reported explicitly.
## DesignConditions Integration

Solar resource is converted into Compatibility `DesignConditions` without inventing values.

Mapped fields:

- minimum ambient temperature
- maximum ambient temperature
- altitude from evidenced terrain mean elevation when available
- source type
- source reference
- confidence

Measured weather remains MEASURED.

User weather remains USER_INPUT.

PVGIS/provider weather is marked PROVIDER.

## Suitability

Method:

`CONSTRAINT_MASKING_WEIGHTED_OVERLAY`

Criterion classes:

- HARD_CONSTRAINT
- SOFT_CRITERION

Hard constraints can:

- enforce numeric min/max
- exclude if a boolean is true
- exclude if a boolean is false

Soft criteria use explicit caller-supplied:

- MAXIMIZE or MINIMIZE mode
- weight
- score_min
- score_max

Statuses:

- SUITABLE
- CONDITIONALLY_SUITABLE
- EXCLUDED
- UNVERIFIED

Rules:

- blocked hard constraint -> EXCLUDED
- missing required metric -> UNVERIFIED
- complete soft score above suitable threshold -> SUITABLE
- score above conditional threshold -> CONDITIONALLY_SUITABLE
- score below conditional threshold -> EXCLUDED with explicit blocker

No permitting/environmental/land-use approval is inferred.
## Usable Area

Implemented formula:

`site - hard exclusions - boundary setback = usable area`

Output:

- gross_area_m2
- excluded_area_m2
- usable_area_m2
- usable_fraction
- usable_geometry
- working CRS
- exclusion IDs
- warnings

Soft exclusions are not silently subtracted.

## Phase 9 API

Implemented routes:

- POST `/v1/gis/geometry/validate`
- POST `/v1/gis/geometry/metrics`
- POST `/v1/gis/geometry/transform`
- POST `/v1/gis/geometry/buffer`
- POST `/v1/gis/geometry/operate`
- POST `/v1/site/intelligence`
- POST `/v1/site/suitability`
- POST `/v1/site/usable-area`
- POST `/v1/solar-resource/query`
- GET `/v1/site/providers/status`

Earth Engine solar-resource query returns explicit NOT_IMPLEMENTED/503 rather than pretending configuration is a live provider.

## Focused Tests

Phase 9 focused suite covers:

- projected CRS area/perimeter
- WGS84 -> local metric projection
- cross-UTM fallback
- invalid geometry repair
- CRS transform roundtrip
- buffer/distance/usable-area
- measured resource normalization
- DesignConditions mapping
- PVGIS TMY payload parsing
- provider status truth
- terrain aggregation
- circular aspect mean
- suitability hard/soft logic
- missing required metric -> UNVERIFIED
- API contracts
- Earth Engine resource failure

Focused result:

**14 passed, 0 failed, 1 known warning**
## Capability Truth

Phase 9 marks as IMPLEMENTED:

- resource_weather_models
- gis_geometry_engine
- site_intelligence
- site_suitability
- site_usable_area

Phase 9 keeps as FOUNDATION_ONLY:

- earth_engine_solar_resource

Registry after Phase 9:

- 91 total features
- 59 IMPLEMENTED
- 24 FOUNDATION_ONLY
- 8 NOT_IMPLEMENTED

## Known Limitations

Not claimed:

- cadastral/survey-grade geometry
- automatic DEM download
- automatic slope/aspect generation from DEM
- operational Earth Engine solar-resource queries
- protected-area database
- flood model
- road/grid GIS provider
- land-cover provider
- rooftop obstruction/shading solver
- structural suitability
- permitting/environmental approval
- automatic provider fusion or bias correction
- PVGIS 6 equivalence
