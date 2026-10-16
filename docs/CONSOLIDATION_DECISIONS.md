# A+B+C consolidation decisions

## Authority

Route A (repository root) remains the only authoritative runtime architecture. Route B (`_upgrade_candidates/route_b_rc4`) and Route C (`_upgrade_candidates/route_c`) were inspected as donors. No donor directory was copied wholesale and no parallel engineering engine was retained.

## Selected/adapted behavior

| Domain | Decision | Rationale |
|---|---|---|
| Legacy MCP surface | Keep Route A | It preserves the exact 21 legacy names and seven Route A orchestration tools. |
| Design compiler | Keep/harden Route A | Route A has bounded catalog generation, evidence, graph lineage, package assembly and authoritative-service orchestration. Donor compilers are explicit-input orchestrators but would create a second workflow truth. |
| Simulation/BESS dispatch | Keep/harden Route A; adapt useful donor ideas | Constant timestep, strict timestamp continuity, peak-reduction dispatch, explicit outage reliability and energy conservation are integrated into `app/platform/simulation.py`. |
| Solar physics | Implement in Route A | The consolidation specification names a Route B `solar_physics.py`, but that file is not present in the supplied Route B donor tree. A documented screening chain was therefore implemented directly in Route A rather than pretending a donor port occurred. |
| Losses | Keep Route A | `app/platform/analytics.py` already provides a sequential explicit-factor loss tree integrated with packages and provenance. Solar physics consumes it to prevent duplicate formulas. |
| Optimization | Keep Route A | Route A has bounded candidate metrics and real non-dominated Pareto filtering. Donor wrappers would duplicate objective/ranking logic. |
| Evidence/provenance | Keep Route A | Route A has typed evidence, conflicts, canonical hashes, revision snapshots and calculation lineage. |
| Dependency/invalidation | Keep Route A | Route A has typed DAG validation, transitive impact and stale-result protection. |
| EngineeringPackage/reporting | Keep Route A | One canonical package is already consumed by report/MCP workflows and contains topology-derived BOM plus authoritative results. |
| Feature registry | Keep Route A; harden semantics | Registry is the source for operational features and generated matrices/docs. Semantic tests now verify modules/tests and generated matrix equality. |

## Donor MCP tool decisions

`compare_design_variants` was **not added** as a separate MCP tool because Route A `optimize_pv_system` already compares authoritative candidate metrics and Pareto relationships. Adding another wrapper would enlarge the public surface without distinct engineering behavior.

`audit_pv_design` was **not added** because legacy `validate_pv_design` plus Route A compiler QA/package registers already provide the authoritative validation path. A second audit tool backed by donor-specific QA logic would violate the single-source-of-truth rule.

The current intended MCP surface is 53 tools: 21 frozen legacy tools, 28 previously added operational/read-only tools, and four bounded Phase H tools (`layout_project_3d`, `shading_obstacle_scene_3d`, `tracker_singleaxis`, `bifacial_infinite_sheds`). Runtime transport verification still requires the official `mcp==2.2.0` dependency.

## Explicitly deferred boundaries

The core solar-position/transposition chain remains screening-grade for AOI/IAM and arbitrary anisotropic-diffuse treatment. Bounded Phase H capabilities now include local-metric direct 3D/horizon shading, single-axis tracker/backtracking, infinite-sheds bifacial irradiance and metric roof-plane 3D layout projection. Automated terrain/roof reconstruction, arbitrary-scene diffuse view factors, tracker stow/wind/controller behavior and full shading-constrained layout optimization remain deferred. DC-coupled or multi-bank storage, a generic EMS/generator microgrid engine, tariff-optimal dispatch, detailed battery degradation/LCOS, structural approval and power-system protection/study solvers are not advertised as operational.
