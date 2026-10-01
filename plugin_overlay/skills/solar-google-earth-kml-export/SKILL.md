---
name: solar-google-earth-kml-export
description: Export georeferenced PV project geometry to KML/KMZ for Google Earth visualization and review.
---
# Google Earth KML/KMZ Export

Export:
- project/site boundary
- roof planes
- usable/exclusion polygons
- each PV module polygon or grouped rows
- string IDs
- inverter/transformer points
- cable-route lines when available
- access paths
- notes/metadata
- source/accuracy statement

Use WGS84 longitude,latitude[,altitude] order for KML coordinates.

Do not call KML geometry survey-grade unless verified.
Avoid embedding API keys, private credentials or restricted source URLs.

Use clear Folder hierarchy:
Project / Source Geometry / Roof Planes / PV Modules / Strings / Equipment / Routes / Notes.
