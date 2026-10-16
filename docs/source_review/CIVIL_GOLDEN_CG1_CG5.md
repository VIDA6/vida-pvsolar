# Civil Golden C-G1 to C-G5

Date: 2026-10-06
Status: GREEN_COMPLETE

## Scope

Vida-native bounded civil/foundation screening calculations.

Added:
- app/platform/civil.py
- app/services/civil.py
- tests/test_civil_golden.py

Existing Vida GIS remains the canonical geometry/CRS layer.
No duplicate GIS stack is introduced.

pyflwdir remains a reference/validation candidate only in this stage.
No new external civil runtime dependency is added.

## C-G1 Shallow footing bearing screening

Inputs:
- vertical load
- footing width/length
- optional allowable bearing pressure
- explicit design basis

Outputs:
- footing area
- applied gross bearing pressure
- required area when allowable pressure is supplied
- utilization
- PASS / FAIL / NOT_CHECKED

Golden case:
- V = 300 kN
- footing = 2.0 m x 1.5 m
- q_allow = 150 kPa

Expected:
- area = 3.0 m2
- applied pressure = 100 kPa
- required area = 2.0 m2
- utilization = 2/3
- PASS

Without allowable pressure:
status remains NOT_CHECKED.

## C-G2 Ballast sliding

Rigid-body friction screening:
R = mu * W
FoS = R / H

Golden case:
- H = 10 kN
- W = 40 kN
- mu = 0.4

Expected:
- friction resistance = 16 kN
- FoS = 1.6

PASS/FAIL only when an explicit minimum factor is supplied.

## C-G3 Ballast overturning

Rigid-body moments:
M_ot = H * h
M_res = W * a
FoS = M_res / M_ot

Golden case:
- H = 5 kN
- h = 1.2 m
- W = 20 kN
- resisting arm = 0.6 m

Expected:
- M_ot = 6 kN.m
- M_res = 12 kN.m
- FoS = 2.0

PASS/FAIL only when an explicit minimum factor is supplied.

## C-G4 Synthetic terrain

Method:
VIDA_D8_STEEPEST_DESCENT_V1

Rules:
- evaluates the 8 neighboring grid cells;
- slope = elevation drop / center-to-center distance;
- selects maximum positive slope;
- diagonal distance = sqrt(2) * cell size;
- no positive descent => SINK_OR_FLAT;
- deterministic row/column tie-break for equal slopes.

Golden 3x3 synthetic terrain has known center-cell drainage to the
south-east low cell and a known sink.

Boundary:
- no depression filling
- no breaching
- no multiple-flow-direction routing
- no channel hydraulics
- DEM/survey provenance remains mandatory

## C-G5 Rational drainage

Method:
Q = C * i * A

Explicit unit conversion:
i [mm/h] -> m/s

Golden case:
- C = 0.8
- i = 90 mm/h
- A = 10,000 m2

Expected:
Q = 0.2 m3/s

Boundary:
- no IDF selection is inferred
- no time-of-concentration is inferred
- no storage routing
- no pipe/channel sizing
- no flood-level calculation

## Geotechnical boundary

No soil parameter is inferred from imagery or geometry.
No settlement, groundwater, layered-soil, pile capacity, corrosion,
resistivity, CPT/SPT or foundation approval is claimed.

## Promotion boundary

No REST/MCP exposure.
No capability-registry promotion before targeted regression is green.
No construction approval claim.

Required gate:
0 failed / 0 errors.
