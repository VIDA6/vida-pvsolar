# Electrical Golden E-G6 — AltDSS / DSS-CAPI Cross-check

Date: 2026-10-06
Status: DEPENDENCY_AUDIT_COMPLETE / ISOLATED_RUNTIME_GATE_PENDING

## Purpose

Use AltDSS only as an independent distribution-system validation engine for a bounded Vida golden case.

Vida pandapower remains the primary implemented power-flow runtime.

## Curated source-pack evidence

AltDSS-Python:
- source-pack commit: 2b6fa7e5961cedaf8482c07d377b20bdab4a1bee
- source-pack commit date: 2024-03-29
- source-pack license classification: BSD-3-Clause
- pyproject declares Python >=3.7 and Python 3.12 support
- source-pack pyproject pins dss_python_backend==0.14.5

DSS-CAPI:
- source-pack commit: f5728aec36becd20c19ad2dfc98fa8cf181f8835
- source-pack commit date: 2024-07-11
- source-pack license classification: BSD-3-Clause
- role: engine/reference boundary only

## Package selection

Validation-only isolated environment:
- altdss==0.2.4
- dss-python==0.15.7
- dss-python-backend==0.14.5

Reason:
- altdss 0.2.4 is the stable release corresponding to the curated 2024 generation;
- 0.3.x available in 2026 remains pre-release and is not selected for this validation gate;
- the stable backend 0.14.5 provides Windows x86-64 ABI3 wheels and supports the project Python 3.12 environment.

## Isolation decision

Do NOT add AltDSS/DSS packages to requirements.txt.

Use:
- requirements-dss-validation.txt
- separate .venv-altdss-eg6 environment
- scripts/validation/validate_altdss_distribution_eg6.py

The validation script imports no Vida runtime modules.
It writes only:
artifacts/validation/EG6_ALTDSS_RESULT.json

The main Vida test then reads that evidence and independently executes the equivalent Vida/pandapower case.

## E-G6 fixture

Balanced three-phase:
- 20 kV line-line
- 50 Hz
- 1 km line
- R1 = 0.4 ohm/km
- X1 = 0.08 ohm/km
- no line capacitance
- 100 kW / 20 kvar load
- stiff AltDSS source to approximate the ideal pandapower slack bus

Cross-check:
- load-bus mean pu voltage
- line active loss
- Vida active/reactive balance closure

Tolerance:
- voltage: abs <= 2e-5 pu
- line active loss: <= 1% relative (plus 1e-7 MW absolute)

## Capability boundary

This validation does NOT promote:
- AltDSS to Vida primary runtime
- DSS-CAPI to public Vida API
- short-circuit
- protection
- coordination
- code compliance

No REST/MCP surface is added.

## Security / dependency note

No claim of zero CVEs is made because a dedicated advisory scanner has not yet been executed.
The gate requires pip check after isolated installation.

## Next gate

1. create isolated validation environment;
2. install requirements-dss-validation.txt;
3. pip check;
4. execute AltDSS evidence generator;
5. run Vida E-G6 comparison tests;
6. require 0 failed / 0 errors.
