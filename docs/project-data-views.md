# Owned project loads and views

The saved SolarSanj snapshot is the source of imported load rows. Presence of a
project, summary totals, or a transfer receipt does not establish that individual
appliances were supplied. No production snapshot was inspected for this change.

## Loads

`GET /panel/api/projects/{id}/loads?offset=0&limit=50` reads the authenticated
owner's snapshot. It supports the full stages 1–3 snapshot and the legacy stage-3
snapshot. Pagination is limited to 100 rows per request. Each row preserves saved
names, count, power and schedule. Individual energy and operating hours are read
from SolarSanj's indexed device summary; Wh is converted to kWh. Missing values
remain unknown. Duplicate summary indices are treated as ambiguous.

The chat context includes a preview of 20 rows, the total and next offset. The
registered `read_project_loads` lookup reads additional rows and is bound to the
server-selected user and project. The model cannot select another project. An
empty snapshot returns an empty list, not invented appliance details. The project
panel displays the same reader's paginated table. These changes do not recover
fields that were never saved.

## Map and geometry

The project view reads latitude/longitude from saved stage 1. Satellite imagery
is requested from Esri only when the user explicitly opens the map. A point and
area are insufficient to reconstruct a roof or panel layout.

The JSON upload connects VIDA's existing `project_layout_to_plane` engine to an
owned project. It requires `input_crs: "metric"` (or `LOCAL_METRIC`), a GeoJSON
`feature_collection` of module-footprint Polygons and a `plane` with coefficients
`a`, `b`, `c` for z = a*x + b*y + c, all in a local metric frame. The interface
renders the engine's saved XYZ polygons and exports the same geometry as OBJ.
It does not synthesize panels from load totals or site area. This is geometric
projection, not roof reconstruction, structural approval or shading analysis.

Uploads are capped at 1 MB, 2,000 footprints and 16 exterior vertices per
footprint. Ownership and CSRF apply. Identical retries do not add duplicate
records. Changed source/site/system/constraint data marks geometry stale and
blocks OBJ export pending review.

## Validation

Local suite: 84 Python tests passed, including isolated HTTP/SQLite ownership,
CSRF, pagination, source-energy preservation, exact plane projection, OBJ export,
deduplication and stale-result checks. Four Node rendering/grid tests passed.
The model-context inspection uses a mocked provider; it proves request content,
not live model quality. No production import, live model evaluation, browser
visual review or live satellite availability is certified by these tests.
