---
name: solar-coordinate-to-layout
description: Convert a project coordinate into the best defensible metric roof/site geometry, preferring authorized Google Solar API data when live and falling back automatically when unavailable.
---
# Coordinate-to-Layout Engine v5.8

When the user provides coordinates, proceed autonomously.

## Preferred route
1. capability self-audit;
2. Google Solar API coverage/quality probe if authorized;
3. Building Insights;
4. Data Layers when useful;
5. DSM/RGB/mask geospatial QA;
6. roof-plane reconstruction;
7. spatial-confidence classification;
8. exact module SKU/dimensions;
9. true-scale roof-plane packing;
10. string/MPPT/inverter reconciliation;
11. clean engineering overlay;
12. KML/KMZ export.

## Fallback
If Google Solar API is unavailable or insufficient, route to:
`../solar-geospatial-fallback-router/SKILL.md`

Do not ask the expert user for dimensions that can be derived defensibly from georeferenced data.
Do not generate an artistic panel image before the numerical/geometric layout is solved.
