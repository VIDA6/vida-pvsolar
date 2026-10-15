---
name: solar-roof-plane-layout-engine
description: Place exact selected PV modules on reconstructed 3D roof planes in true scale while respecting roof-plane geometry and exclusions.
---
# Roof-Plane True-Scale Layout

Inputs:
- roof plane polygon in metric coordinates
- pitch and azimuth
- exact module L x W from official SKU datasheet
- module gap
- edge/setback/access rules
- obstructions
- mounting orientation

Aerial horizontal projection is not the same as roof-plane distance.

Place rectangular modules in the local coordinate system of the roof plane.
Require every complete module footprint to remain within the usable roof-plane polygon.

Evaluate:
- portrait
- landscape
- row offset where applicable
- electrical string feasibility
- visual/constructability regularity

Final module count must reconcile with string/MPPT design.
