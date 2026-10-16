# Offline platform use

High-level MCP input schemas are discoverable via tools/list. The same strict
models and core are available from Python without network access:

```python
from app.platform.models import DesignRequirements
from app.platform.workflow import compile_design
from app.platform.package import EngineeringPackage

requirements = DesignRequirements.model_validate(project_inputs)
result = compile_design(requirements)
if result['engineering_package'] is not None:
    package = EngineeringPackage.model_validate(result['engineering_package'])
    serialized = package.to_json()
    restored = EngineeringPackage.from_json(serialized)
```

`project_inputs` must contain actual supplied component values, temperatures,
catalog revisions, evidence and a bounded design space. A complete synthetic
rooftop example lives in `fixtures/platform_rooftop.json`; it is test data, not
a manufacturer specification or site recommendation. PV+BESS acceptance uses
the explicitly synthetic 8760 profile in test_platform_workflow.py.

The compiler returns feasible `valid_candidates`, `incomplete_candidates`,
rejection reasons, selection/Pareto data, stages and the canonical package.
Missing data is not feasible. Requested dimensions are required for layout;
missing structural approval remains NOT_CHECKED even when packing succeeds.
Component locks filter the catalog; unmatched locks block rather than guessing.
No objective-independent overall best candidate is asserted.

Simulation input must supply aware interval-start timestamps, net AC average
kW PV/load, grid connectivity, explicit strategy/time basis/timezone/source and
all battery energy/power/efficiency/SOC values if storage is present. Full-year
yield excludes curtailment. Partial periods do not create an annual finance
case. No local weather-to-generation conversion is supplied. The legacy
specific-yield input and simulation are mutually exclusive in one compilation.

Standalone core modules also expose cable_calculation, loss_tree,
energy_percentiles, monte_carlo, performance, evaluate_constraints, optimize,
freeze_revision and revision_diff. These consume typed inputs and return
authoritative results. They are deliberately not all exposed as individual MCP
functions. They do not imply a persistent project service or advanced physical
solver.

For current MCP report data call generate_engineering_report with the same
requirements. Default output is a manifest of populated sections. Request
`18_yield`, `21_financial_analysis`, `qa_register`, `evidence_register`,
`calculation_register`, `topology`, `dependency_graph` or `normalized_inputs`
where present. List sections have offset/limit paging. `JSON` returns the full
canonical package only within the MCP response bound; Python serialization is
available for larger local artifacts. No formula is rerun in a renderer.

Changes to module parameters require a new component revision and project
revision. Graph impact marks downstream results stale. It does not update those
results; rerun the workflow with revised requirements. Frozen snapshots retain
the old design/as-built payload and hash for explicit comparison.

No deployment or external service mutation is needed to use these offline APIs.
