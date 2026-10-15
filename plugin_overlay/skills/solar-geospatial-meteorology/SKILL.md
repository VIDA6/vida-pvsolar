---
name: solar-geospatial-meteorology
description: Coordinate Google Solar API, optional Earth Engine, KML/KMZ, GIS/DEM and solar-resource/weather data with explicit accuracy and provider boundaries.
---
# Solar Geospatial & Meteorology v5.8

Geospatial route:
Google Solar API when authorized → DSM/RGB/mask/flux/shade → roof reconstruction → project GIS → KML/KMZ.

Optional Google Earth Engine is for broader regional GIS/remote-sensing analysis, not a live Google Earth desktop connector.

Weather/yield remains separate from code-design wind/snow/seismic data.

Always record source, date, resolution, units, CRS/time basis and accuracy class.
