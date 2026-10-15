---
name: solar-bim-cad-gis-interoperability
description: Exchange solar geometry across Google Earth KML/KMZ, GeoJSON, GIS, CAD/DXF/DWG, IFC/BIM and engineering tools with CRS/unit/revision control.
---
# BIM / CAD / GIS Interoperability v5.8

For every exchange preserve:
source, CRS, datum, units, north convention, origin/elevation, layer names, precision, revision and ownership.

Preferred geospatial package:
GeoJSON for analysis + KML/KMZ for Google Earth visualization + DXF/IFC only when the downstream tool/workflow supports them.

Google Earth is a visualization/review environment here, not a substitute for survey control.

Route KML/KMZ output through:
`../solar-google-earth-kml-export/SKILL.md`
