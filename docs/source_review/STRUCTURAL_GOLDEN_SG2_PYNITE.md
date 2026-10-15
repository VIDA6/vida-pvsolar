# Structural Golden S-G2 — PyNite Isolated Frame Validation

Date: 2026-10-06
Status: GREEN_COMPLETE

## Purpose

Validate a bounded linear-elastic frame case with PyNiteFEA while keeping
PyNite outside the main Vida runtime.

## Curated source

- PyNiteFEA 3.2.0
- curated source-pack commit:
  4afc9f1719c03de0e1e5879e4ac2ef0321d6c073
- license: MIT
- Python >=3.11
- source pyproject requires numpy>=2.4.0

Because this dependency requirement can affect the main scientific stack,
PyNite remains validation-only in a separate environment.

## Independent benchmark

Benchmark reference:
Daryl L. Logan, A First Course in the Finite Element Method,
4th edition, Problem 5.30.

The curated PyNite upstream test suite also references this benchmark.

Fixture:
- 2D frame in XY plane
- fixed supports at N1 and N6
- linear elastic analysis
- two vertical 30 kip nodal loads
- units: kip and inch

Independent expected reactions:
- N1: FX = 11.6877 kip
- N1: FY = 30 kip
- N1: MZ = -1810.0745 kip-in
- N6: FX = -11.6877 kip
- N6: FY = 30 kip
- N6: MZ = 1810.0745 kip-in

Acceptance:
maximum relative error <= 0.5%.

Global force balance in X and Y must also close.

## Isolation

Validation environment:
.venv-pynite-sg2

Requirement file:
requirements-structural-validation.txt

Evidence generator:
scripts/validation/validate_pynite_frame_sg2.py

Evidence:
artifacts/validation/SG2_PYNITE_FRAME_RESULT.json

Main runtime must not import or require PyNiteFEA.

## Scope boundary

This validates only the bounded linear-elastic frame fixture.

It does not establish:
- member capacity
- connection design
- buckling resistance
- P-Delta validity outside the fixture
- wind/seismic/code compliance
- construction approval

No REST/MCP surface.
No capability promotion before the isolated gate is green.
