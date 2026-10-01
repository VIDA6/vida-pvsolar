---
name: solar-geospatial-fallback-router
description: Keep coordinate-first solar design working when Google Solar API or Google Earth services are unavailable.
---
# Geospatial Fallback Router

Fallback order should use the best actually available evidence:
1. project survey/CAD/BIM/GIS
2. authorized Google Solar API
3. other georeferenced high-resolution imagery/building data
4. user KML/KMZ/GeoJSON/DXF/orthophoto
5. public GIS/DEM/footprint data
6. calibrated screenshot/map
7. user-provided measured dimensions

Do not stop the project merely because one provider returns no coverage.
Every fallback must update the spatial accuracy class.
