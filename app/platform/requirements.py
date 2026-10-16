"""Numbered user-request coverage; each item has exactly one implementation status.

Broad item status describes the supported subset stated in its limitations, not
an assertion that every possible advanced model exists.
"""
from .capabilities import FEATURES

TITLES = '''Primary objective
Non-destructive development
Production safety boundary
Autonomous execution
Implementation depth
Priority order
Core architecture
Units and dimensional consistency
Unknown data
Solar resource
Solar position and irradiance
Weather and time handling
Site and geometry
3D and shading
Module engine
Datasheet ingestion
Temperature coefficient conventions
PV electrical model
Inverter engine
String and MPPT design
Inverter compatibility
DC/AC ratio
Bifacial foundation
Tracker foundation
BOS electrical
Cable ampacity
DC/LV/MV network
Transformer
Power flow adapter
Short-circuit interface
Protection study interface
Harmonics interface
Earthing foundation
Lightning/SPD foundation
BESS engine
BESS compatibility
BESS dispatch
BESS degradation
BESS warranty
AC/DC coupling
Multiple storage banks
8760 simulation
Energy balance invariant
Off-grid reliability
Resilience
Microgrid/EMS foundation
EV/flexible load
Loss engine
Loss double-counting prevention
Soiling foundation
Snow foundation
Spectral mismatch
Yield engine
Multi-year yield
Uncertainty
P50/P75/P90
Monte Carlo
Sensitivity
Finance engine
Currency safety
Financial metrics
Nominal/real finance
Multi-currency foundation
Financing foundation
Tax foundation
Replacement schedule
COD/schedule foundation
Bankability
Break-even
Financial waterfall
Component catalog
Component versioning
Compatibility matrix
Procurement foundation
Tender/RFQ comparison
Site screening
Cable routing
SLD data model
SLD-ready export
BOM
BOQ
Structural input
Structural screening boundary
Roof safety constraints
Construction package boundary
Commissioning model
Commissioning evidence
As-built model
Design/as-built diff
Performance guarantee
Monitoring architecture
SCADA read-only boundary
Performance KPIs
Performance baseline
Anomaly detection
Fault diagnostics
Predictive O&M
Reliability model
FMEA/FMECA
Fleet management
Digital twin maturity
Calibration
Model validation
Forecasting
Forecast evaluation
AI/ML boundary
ML registry
ML fallback
RL boundary
Optimization
Optimization objectives
Multiobjective optimization
Optimization reproducibility
Design surrogate safety
Design locks
Hard/soft constraints
Constraint engine
Constraint states
Electrical constraint library
Geometry constraints
BESS constraints
Operational constraints
Financial constraints
Reliability constraints
Constraint explanation
Infeasibility
Corrective design search
Design compiler
Design requirements
Design intent
Compiler stages
Candidate generation
Early pruning
Compiler output
Engineering knowledge graph
Graph nodes
Graph edges
Dependency graph
Invalidation
Revision safety
Selective recalculation
Change impact
Evidence system
Evidence record
Result quality
Quality levels
Evidence chain
Conflicting evidence
Data lineage
Assumption impact
Provenance
Standards registry
IEC/IEEE/NEC boundary
Regulatory versioning
Iran-specific adapters
Freshness
Project model
Scenarios
Design revision
Design freeze
Project package
Package versioning
Migration
Calculation trace
Assumption registry
Issue/blocker registry
QA engine
Fail propagation
NOT_CHECKED invariant
Engineering package
Package sections
Executive summary
String schedule
Inverter schedule
BESS schedule
Cable schedule
Energy balance table
Loss waterfall
Financial tables
Optimization comparison
Calculation register
Evidence register
QA register
Limitations
Export architecture
JSON export
Tabular export
DOCX/PDF renderer
Report consistency
Report revision metadata
Multilingual/RTL
Jalali adapter
High-level MCP tools
MCP compatibility
MCP capabilities
MCP response size
MCP input discoverability
MCP output semantics
MCP transport
MCP end-to-end
Security
Secrets
Safe ingestion
Archive safety
CSV safety
Provider architecture
Provider failure
PVGIS
Google Solar
Earth Engine
PVsyst interoperability
SAM interoperability
HOMER interoperability
SketchUp/Skelion interoperability
Open formats
Data quality
Input hashing
Result IDs
Cache safety
Determinism
Numerical robustness
Precision
Error model
Partial results
Performance
Large time series
Concurrency
Async jobs
Observability
Health
Configuration
Docker
Reproducible build
Dependency hygiene
Type quality
Code quality
Formula references
Method registry
Model applicability
External validation
PVsyst cross-check
SAM cross-check
Golden tests
String golden test
BESS golden test
Finance golden test
Energy balance golden test
Solar position test
Geometry golden test
Optimization golden test
Property tests
Malformed input tests
Extreme cases
Regression
Rooftop end-to-end
PV/BESS end-to-end
Infeasible design test
Change impact test
Evidence trace test
Conflicting datasheet test
Package consistency test
Structural safety test
Provider mocks
Offline mode
Research mode
Experiment model
Response surface
Environmental metrics
Embodied carbon
ESG boundary
Grid connection
P/Q/S
Curtailment
Zero export
Demand/tariff
Multi-meter
Energy community
Utility-scale
Block design
String/central inverter
ILR
MV collection
Terrain layout
Tracker backtracking
GIS export
Area calculations
Azimuth convention
Tilt convention
Financial time basis
Degradation start
Lifecycle
Repowering
Design comparison
Pareto explorer
Candidate identifiers
Infeasibility explanation
AI explanation
Human selection/locks
No silent fallback
No fake integration
Capability registry
Feature matrix
README
Architecture docs
Method docs
Deployment docs
Security docs
MCP docs
Versioning
Release manifest
Dependency inventory
Release gate
MCP count
Acceptance report
Source-of-truth
Final safety
Final execution'''.splitlines()

# Defaults are deliberately deferred rather than pretending an interface exists.
FEATURE_ITEMS = {
    'existing_engineering_services': [13, 17, 18, 20, 21, 22, 53, 54, 73, 84, 104, 211, 215, 244, 249, 285, 286, 287, 288, 281],
    'resource_weather_models': [10, 216],
    'solar_position_transposition': [11, 248],
    'direct_3d_shading': [14],
    'tracker_bifacial': [23, 24, 284],
    'site_suitability': [76],
    'layout_3d_shading': [283],
    'evidence_revisions': [72, 88, 89, 143, 144, 147, 148, 149, 151, 156, 159, 160, 165, 217, 218, 259, 260],
    'cable_bos': [25, 26, 176],
    'network_studies': [27, 28, 29, 30, 31, 32, 33, 34, 78, 152, 153, 154, 271, 282],
    'hourly_simulation': [12, 42, 43, 122, 177, 226, 247, 253, 256, 273, 274],
    'bess_sizing_compatibility': [35, 36],
    'bess_dispatch': [37, 245],
    'outage_resilience': [45],
    'microgrid_ems': [46],
    'bess_constraint_library': [121],
    'financial_reliability_constraint_libraries': [123, 124],
    'off_grid_reliability': [44],
    'advanced_battery_degradation_lcos': [38],
    'dc_coupled_multiple_banks': [40, 41],
    'loss_tree': [48, 49, 50, 178],
    'advanced_weather_loss_models': [51, 52],
    'energy_uncertainty': [55, 56],
    'monte_carlo': [57],
    'one_way_sensitivity': [58],
    'finance': [59, 60, 61, 66, 69, 70, 179, 246, 289, 290, 291],
    'financing_tax_fx': [62, 63, 64, 65],
    'bankability': [68, 145, 146],
    'procurement_commissioning': [39, 74, 75, 86, 87, 90],
    'engineering_package': [79, 80, 81, 85, 161, 162, 170, 171, 172, 173, 181, 182, 183, 184, 185, 186, 187, 189, 190, 261, 262],
    'structural': [82, 83],
    'performance_analytics': [93, 94, 95, 105],
    'digital_twin_ml_reliability': [96, 97, 98, 99, 100, 101, 102, 103, 107, 278, 279],
    'optimization': [110, 111, 112, 113, 180, 250, 293, 294, 295],
    'constraints': [116, 117, 118, 125, 126, 168, 169, 257, 296],
    'design_compiler': [1, 7, 15, 19, 71, 115, 119, 120, 127, 128, 129, 130, 131, 132, 133, 134, 164, 166, 167, 224, 225, 255, 264, 280, 298, 299],
    'dependency_graph': [135, 136, 137, 138, 139, 140, 141, 142, 150, 219, 258],
    'flexible_load_jobs_research': [47, 157, 158, 228, 265, 266],
    'interoperability': [212, 213, 214, 240, 241, 242, 292],
    'document_localization': [188, 191, 192],
    'units': [8],
    'pvgis': [208, 263],
    'google_solar': [209, 300],
    'earth_engine': [210],
    'automatic_datasheet_ingestion': [16],
    'reinforcement_learning_surrogates': [109, 114],
    'environmental_metrics': [268, 269, 270],
    'grid_network_model': [272],
    'production_postgres_supabase': [163],
    'tariffs_multi_meter_community': [275, 276, 277],
}

POLICY_ITEMS = [2, 3, 4, 5, 6, 9, 91, 92, 106, 108, 193, 194, 195, 196, 197, 198, 199, 200,
                201, 202, 203, 205, 206, 207, 220, 221, 222, 227, 230, 231, 232, 233, 234,
                235, 236, 237, 238, 239, 243, 251, 252, 254, 297, 301, 302, 303, 304, 305,
                306, 307, 308, 309, 310, 311, 312, 313, 314, 315, 316, 317]


def requirement_matrix() -> list[dict]:
    assert len(TITLES) == 317
    lookup = {}
    for feature in FEATURES:
        for number in FEATURE_ITEMS.get(feature.feature, []):
            if number in lookup: raise ValueError('Requirement assigned twice')
            lookup[number] = feature.model_dump()
    rows = []
    for number, title in enumerate(TITLES, start=1):
        if number in lookup:
            row = {**lookup[number], 'feature': title}
        elif number in POLICY_ITEMS:
            row = {'feature': title, 'status': 'IMPLEMENTED', 'module': 'app/platform; app/services; tests; scripts; docs',
                   'method': 'documented release policy and acceptance checks',
                   'tests': ['tests/test_platform_mcp.py', 'tests/test_platform_security.py', 'scripts/acceptance.py'],
                   'limitations': 'Applies to this local candidate; no assertion of unsupported physical studies. Docker requires a running daemon. '
                                  'Monitoring preserves original normalization; additional device-specific telemetry schemas are deferred. '
                                  'MCP errors retain SDK isError semantics; a separate application-wide structured error taxonomy is deferred.',
                   'external_dependency': None}
        else:
            row = {'feature': title, 'status': 'NOT_IMPLEMENTED', 'module': None, 'method': None, 'tests': [],
                   'limitations': 'Intentionally deferred; no operational capability advertised. See domain feature registry for supported adjacent behavior.',
                   'external_dependency': None}
        rows.append({'requirement_id': number, **row})
    return rows
