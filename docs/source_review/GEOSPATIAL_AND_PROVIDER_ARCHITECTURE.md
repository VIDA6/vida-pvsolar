# Geospatial and Provider Architecture

Date: 2026-10-05

## Scope

Vida reuses the existing CRS-safe GIS engine in:

- `app/platform/gis.py`
- `app/services/gis.py`
- `app/services/roof.py`
- `app/services/kml.py`
- `app/site_api.py`

No second GIS engine is introduced.

## Canonical facade

The canonical backend facade now covers:

- `geocode`
- `reverse_geocode`
- `get_map_bbox`
- `roof_polygon_from_points`
- `measure_polygon`
- `measure_distance`
- `coordinate_to_local_xy`
- `export_kml`
- `true_scale_layout`

The geometry/layout functions are backend executable and validated.

Geocoding is a provider-neutral contract only. No provider is hard-coded or enabled by default.

## CRS rules

Metric engineering calculations never use raw latitude/longitude degree deltas as metres.

Vida:

1. accepts an explicit CRS;
2. validates geographic coordinate bounds;
3. uses a supplied metre-based projected CRS directly when valid;
4. otherwise transforms to a local UTM projection when the geometry fits one UTM zone;
5. falls back to a local azimuthal-equidistant projection when appropriate;
6. preserves the selected working CRS in results.

Cross-UTM geometries are explicitly identified.

These calculations are engineering/screening geometry and are not survey certification.

## Map bounding boxes

`get_map_bbox` supports:

- point + radius;
- polygon or other supported geometry.

Point-radius bounds are created in a local metric projection and transformed back to EPSG:4326.
Vida does not approximate metres using latitude/longitude degree offsets.

Output CRS is explicit.

## Roof polygon from ordered points

`roof_polygon_from_points` requires:

- at least three distinct ordered points;
- explicit CRS;
- explicit `GeometrySource`;
- finite coordinates.

The polygon is closed by the geometry engine.

Invalid geometry fails closed unless `allow_safe_repair=true`.
Safe repair uses the existing explicit geometry validation path and must still resolve to one Polygon.

Returned metadata includes:

- area;
- perimeter;
- WGS84 centroid;
- working CRS;
- source;
- accuracy note.

## Polygon and distance measurement

`measure_polygon` wraps the existing metric geometry path.

`measure_distance` supports any supported Shapely geometry pair that can be measured in the same
declared CRS, including point-point and point/geometry use cases.

Distance output is metres and is never negative.

## Local XY

`coordinate_to_local_xy` builds a local azimuthal-equidistant frame centered on the supplied origin.

Output convention:

- x = east-positive metres;
- y = north-positive metres.

The working CRS/local-frame definition is returned explicitly.

This frame is suitable for roof fitting, obstacle geometry and layout coordination, subject to the
accuracy of the original coordinates.

## KML

KML output is always transformed to EPSG:4326 before serialization.

Supported facade input includes:

- GeoJSON geometry;
- Feature;
- FeatureCollection.

The existing KML serializer remains the renderer.

## True-scale module layout

`true_scale_layout` is a facade around the existing `app/services/roof.py::pack_modules` engine.

Inputs include:

- roof/usable boundary;
- explicit CRS;
- module width/height;
- orientation;
- x/y gaps;
- setback;
- exclusion polygons;
- maximum module count.

Returned data include:

- module polygons;
- module count;
- gross area;
- usable area;
- packed module area;
- coverage fraction;
- orientation;
- input and working CRS;
- accuracy note.

The facade does not claim survey accuracy.

## Geocode provider contract

`GeocodeProvider` defines:

- `geocode(query)`
- `reverse_geocode(latitude, longitude)`

No provider is selected in domain logic.

Without a configured provider the runtime returns:

`GEOCODE_PROVIDER_UNCONFIGURED`

This is intentional fail-closed behavior.

Possible future provider adapters may include Google Maps, Bing, Esri, OSM/Nominatim-compatible
services or country-specific providers. Provider-specific credentials/readiness must remain separate
from static capability maturity.

## REST surface

Current REST routes:

- `POST /v1/gis/geocode`
- `POST /v1/gis/reverse-geocode`
- `POST /v1/gis/map-bbox`
- `POST /v1/gis/roof-polygon`
- `POST /v1/gis/measure-polygon`
- `POST /v1/gis/measure-distance`
- `POST /v1/gis/local-xy`
- `POST /v1/gis/export-kml`
- `POST /v1/gis/true-scale-layout`

Phase 16 exposes the mature provider-independent GIS operations through authenticated
MCP: `get_map_bbox`, `roof_polygon_from_points`, `measure_polygon`,
`measure_distance`, `coordinate_to_local_xy` and `true_scale_layout`.
Geocode/reverse-geocode remain excluded from MCP because the canonical geocode provider
contract is still FOUNDATION_ONLY.

## Capability status

- `gis_geometry_engine`: IMPLEMENTED
- `geocode_provider_contract`: FOUNDATION_ONLY

No geocoding provider is claimed IMPLEMENTED merely because a contract exists.

## Tests

Primary validation:

- `tests/test_geospatial_facade.py`
- `tests/test_phase9_site_intelligence.py`

Validation includes deterministic layout, projected/geographic measurement, point-radius bbox,
ordered roof polygon creation, KML CRS conversion, local XY conversion, fail-closed geocoding, and
Hypothesis property tests for non-negative symmetric distance.


## Phase 10 provider abstraction

The shared provider contract is now defined in:

- `app/platform/providers.py`
- `app/services/provider_adapters.py`

Canonical provider interfaces are:

- `ImageryProvider`
- `BuildingGeometryProvider`
- `TerrainProvider`
- `ElevationProvider`
- `GeocodeProvider`
- `SolarResourceProvider`

Providers are not required to implement every interface.

### Normalized provider metadata

`ProviderMetadata` preserves:

- provider;
- dataset/product;
- timezone-aware retrieved_at;
- source reference;
- license/usage metadata where known;
- resolution in metres where supplied;
- CRS where known;
- acquisition date where supplied;
- confidence only when evidenced;
- coverage;
- raw provider ID.

`ProviderResult` separates normalized geometry/data from provider state.

Supported normalized states are:

- LIVE
- CONFIGURATION_REQUIRED
- NO_COVERAGE
- NO_USABLE_GEOMETRY
- ERROR
- FOUNDATION_ONLY

No provider state is inferred as LIVE from configuration alone.

### Google Solar normalized adapter

The existing `app/services/google_solar.py` contract remains backward compatible.

`GoogleSolarProvider` wraps it without replacing its current functions.

Behavior:

- missing API credential -> CONFIGURATION_REQUIRED;
- HTTP 404 -> NO_COVERAGE;
- successful data-layer response with supported layer references -> LIVE;
- building-insights response with no explicit validated provider footprint ->
  NO_USABLE_GEOMETRY;
- an explicit provider-supplied Polygon/MultiPolygon may be normalized after the
  normal Vida GIS validation path.

Vida does not convert a Google Solar bounding box into a building/roof footprint.

API keys are never copied into normalized provider responses.

### Earth Engine boundary

Earth Engine initialization/status remains separate from data queries.

`EarthEngineProviderBoundary` exposes imagery/terrain/elevation interface boundaries but returns
FOUNDATION_ONLY until a concrete dataset is selected, queried and validated.

Configured project/credentials do not make unsupported Earth Engine queries operational.

### Provider maturity

Static capability registry:

- `geospatial_provider_abstraction`: IMPLEMENTED
- `google_solar`: EXTERNAL_CREDENTIAL_REQUIRED
- `earth_engine`: EXTERNAL_CREDENTIAL_REQUIRED for initialization/authorization
- `earth_engine_geospatial_provider_boundary`: FOUNDATION_ONLY
- `earth_engine_solar_resource`: FOUNDATION_ONLY
- `geocode_provider_contract`: FOUNDATION_ONLY

Provider readiness remains distinct from these static states.

### Phase 10 tests

Primary tests:

- `tests/test_provider_abstraction.py`
- `tests/test_platform_security.py`
- `tests/test_geospatial_facade.py`
- `tests/test_phase9_site_intelligence.py`

Synthetic provider payloads validate failure semantics and normalization without requiring live
credentials or external network access.
