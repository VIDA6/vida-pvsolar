# Engineering platform architecture

```mermaid
flowchart TD
    Models[Validated unit-explicit inputs and catalogs] --> Legacy[Existing app/services engineering core]
    Models --> SolarPhysics[Local screening solar physics]
    SolarPhysics --> Simulation[Constant-timestep AC-bus simulation]
    Models --> Simulation
    Legacy --> Constraints[Reusable hard and soft constraints]
    Constraints --> Workflow[Bounded design compiler]
    Simulation --> Workflow
    Legacy --> Workflow
    Workflow --> Optimization[Explicit objectives and Pareto filtering]
    Workflow --> QA[QA and NOT_CHECKED boundaries]
    Workflow --> Graph[Evidence and dependency lineage]
    Optimization --> Package[Canonical EngineeringPackage]
    QA --> Package
    Graph --> Package
    Package --> MCP[Thin MCP tools and API adapters]
    Package --> Exports[JSON and CSV; future renderer protocols]
```

`app/services` retains authoritative sizing/electrical/yield/finance/geometry,
forecasting/normalization and real provider adapters. `app/platform` adds cohesive
typed models, unit normalization, local screening solar physics, constant-timestep dispatch, constraints, analytics,
bounded optimization, workflow, evidence/revisions, graph invalidation and package
assembly. MCP imports these services and paginates; it contains no authoritative
engineering formula. `/capabilities` and get_capabilities use the same registry.

The professional maturity layer in `professional.py` and `lifecycle_records.py` adds authority, requirements/compliance, interfaces, controlled records, independent verification, validation registries, configuration/baseline management, QA/inspection gates, project controls, uncertainty, TCO, FMEA/RAM foundations, SCADA/cybersecurity architecture, reconciliation and traceable lifecycle feedback. These controls wrap the deterministic core; they do not duplicate its physics formulas or create unsupported solvers.

The compiler is request-local and stateless: no shared project mutation or cached
engineering result. Explicit source conflicts block compilation. Missing hard
constraints produce incomplete candidates. Hard violations are rejected before
expensive simulation. Valid partial results survive; no infeasible design is
selected. Stages are SUCCESS, PARTIAL, SKIPPED or BLOCKED; typed stage schemas also
prepare FAILED for future explicit pipeline error handling.

Package input hashes and calculation references identify the exact normalized
inputs. Reports copy authoritative core values; BOM derives from the selected
topology. No pricing or approval is inferred. Clock-dependent generation metadata
is separate from deterministic engineering values. Schema 1.0 rejects incompatible
packages; automatic migration is deferred. Immutable revision snapshots, scenario
references and typed project models are local building blocks, not a persistent
project-management service.

Graph edges DEPENDS_ON point from result to input. Module changes propagate to
electrical/layout, yield/simulation, finance and QA. The graph does not recompute
anything: a stale current package is rejected, and full workflow recomputation
is required. There is no unsafe incremental cache or graph database.

Advanced physical shading/horizon/AOI-IAM/bifacial/tracker solvers, structural/
network study solvers, advanced BESS/EMS, multi-meter tariff accounting,
calibration solvers and heavy renderers remain foundation/deferred domains. Their typed interfaces are in foundations.py;
they are never returned as operational capabilities. [The generated feature
matrix](FEATURE_MATRIX.md) states one status and limitation for every domain and
every numbered requested item.

The existing official MCP transport, `/mcp`, parent lifespan/session manager,
health endpoints, configurable Host/Origin/CORS and trusted proxy settings remain.
Provider outages do not affect offline deterministic calculations. Google LIVE
states require actual successful requests. Read-only telemetry has no plant
control interface. See SECURITY.md for preserved authentication boundaries.
