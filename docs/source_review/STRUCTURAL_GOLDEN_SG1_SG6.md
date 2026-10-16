# Structural Golden S-G1 to S-G6

Date: 2026-10-06
Status: GREEN_COMPLETE

## Scope

Vida-native bounded structural screening calculations.

Added:
- app/platform/structural.py
- app/services/structural.py
- tests/test_structural_golden_analytical.py

No external structural runtime dependency is added in this stage.

## S-G1 Simply supported beam

Closed-form Euler-Bernoulli solution for a full-span UDL.

Outputs:
- left/right reactions
- maximum bending moment
- maximum midspan deflection

Golden hand case:
- w = 1000 N/m
- L = 4 m
- E = 200 GPa
- I = 8e-6 m4

Expected:
- reactions = 2000 N each
- Mmax = 2000 N.m
- dmax = 0.0020833333333333333 m

No shear deformation, buckling, connection flexibility or code capacity is inferred.

## S-G2 Portal/frame

Deferred to an isolated PyNiteFEA validation environment.

Curated source:
- PyNiteFEA 3.2.0
- source-pack commit: 4afc9f1719c03de0e1e5879e4ac2ef0321d6c073
- license: MIT
- Python >=3.11
- requires numpy>=2.4.0

PyNite is not added to the main Vida runtime before isolated audit/cross-check.

## S-G3 Section properties

Vida closed-form ideal section properties:
- rectangle
- RHS
- CHS
- symmetric I section

Outputs:
- area
- centroid
- Ix / Iy
- elastic section modulus
- radius of gyration

Golden values are explicit closed-form reference values.
No fillets, corner radii, fabrication tolerance, material strength or code capacity is inferred.

## S-G4 PV table wind uplift

Uniform uplift pressure over a rectangular tributary area.

Outputs:
- total uplift
- centroid/resultant location
- two-support statics reaction demands

Boundary:
- aerodynamic coefficients and pressure zoning must come from upstream evidence;
- reactions are demands, not connection capacities.

## S-G5 Sliding / overturning

Rigid-body static screening:
- friction resistance
- sliding factor
- resisting / overturning moments
- overturning factor

PASS/FAIL is emitted only when caller supplies explicit minimum acceptance factors.
Without acceptance factors, status remains NOT_CHECKED.

## S-G6 Thermal expansion

Free expansion:
Delta L = alpha * L * Delta T

Thermal force is always None in this bounded model.
A restraint/stiffness model is required before thermal force can be calculated.

## Safety / promotion boundary

These are screening/golden-validation calculations, not construction approval.
No structural-code compliance is claimed.
No existing-roof capacity is inferred.
No REST/MCP exposure.
No capability-registry promotion before green targeted regression.

Required gate:
0 failed / 0 errors.
