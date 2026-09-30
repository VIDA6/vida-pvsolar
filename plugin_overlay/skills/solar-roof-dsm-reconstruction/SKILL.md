---
name: solar-roof-dsm-reconstruction
description: Reconstruct roof planes, elevations, slope and azimuth from georeferenced DSM/imagery and building masks with confidence and error checks.
---
# DSM Roof Reconstruction

## Inputs
- georeferenced DSM
- building/analysis mask
- RGB imagery
- affine transform / CRS
- building footprint where available

## Workflow
1. clip DSM to building mask;
2. remove invalid/no-data pixels;
3. detect candidate planar regions;
4. fit roof planes;
5. identify ridges/valleys/eaves where evidence supports them;
6. calculate plane normal;
7. derive pitch and azimuth;
8. compare plane boundaries with RGB edges/footprint;
9. report residual/RMSE and sample support;
10. classify confidence.

For a plane:
`z = a*x + b*y + c`

Gradient magnitude:
`s = sqrt(a^2 + b^2)`

Pitch:
`tilt = atan(s)`

Azimuth derives from the horizontal direction of the plane normal, using an explicitly stated north/clockwise convention.

Do not claim exact roof pitch from weak/noisy DSM.
Do not infer structural capacity from DSM.
