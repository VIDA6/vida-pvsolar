# Vida PVSolar Engineering Platform

Backend version: **1.1.0-rc2**. Target: **v1.1.0-rc2 PROFESSIONAL MATURITY RELEASE CANDIDATE**.
This extends the existing vida-pvsolar architecture; the original MCP tool names and
REST routes are preserved while the authoritative registry now exposes additional
read-only catalog/GIS/site/integration/market/PAN-OND tools. The plugin package
reviewed for Stage G is independently versioned **1.0.4** and is not published by
this release workflow. No production release or deployment is performed by the
local acceptance workflow.

The deterministic engineering core is authoritative. Thin MCP adapters,
canonical packages, JSON/CSV exports and grounded explanations consume the same
results. The deterministic feature registry, original 317-item scope coverage, 145-item Master Engineering program, and 256-item Professional Maturity program are auditable in `release/` and `docs/`. No maturity item is omitted or silently promoted.

## Operational scope

- Existing PV sizing, temperature-corrected string/MPPT compatibility, explicit
  DC/AC ratios, preliminary BESS sizing, net-yield and unlevered financial models.
- Roof plane fitting, polygon packing with exclusions/setbacks, KML export,
  PVsyst text parsing, ridge forecast and read-only telemetry normalization.
- Explicit dimensional conversion and preliminary resistive DC/single/three
  phase cable calculations with caller-supplied resistance/ampacity data.
- Deterministic constant-timestep AC PV/load/BESS/grid dispatch with reserve,
  zero-export, off-grid and caller-targeted peak-reduction strategies; 8760/8784
  full-year validation, interval energy balance and explicit reliability metrics.
- Optional local screening solar-physics chain from explicit GHI/DNI/DHI through
  solar position, isotropic POA, NOCT temperature, temperature-corrected DC and
  constant-efficiency/clipped inverter AC. Missing required physics inputs remain
  NOT_CHECKED; no irradiance component is fabricated.
- Ordered explicit-factor loss waterfalls, explicit independent-normal energy
  P50/P75/P90 and bounded seeded uniform-multiplier Monte Carlo.
- Bounded catalog design compiler, hard/soft constraints, early rejection,
  explicit-objective ranking and Pareto comparison with no arbitrary weights.
- Typed evidence, conflicts, revision hashes, immutable comparison snapshots,
  dependency lineage, transitive invalidation and stale-result export rejection.
- Canonical EngineeringPackage with populated schedules/results, topology BOM,
  quantity-based BOQ when data exists, JSON round trips and safe CSV export.
- Measured/expected energy evaluation with MAE/RMSE/bias and evidence-bearing
  deviations. No hardware fault diagnosis is inferred.
- Optional real PVGIS, Google Solar and Earth Engine adapters. Google tools need
  authorized credentials; readiness is never advertised as LIVE.

## Professional maturity layer

- Evidence-driven engineering authority, design-basis freeze/revision, requirements compliance, interface, RFI/TQ/NCR, technical decision and technical-debt controls.
- Independent verification for selected critical identities/boundaries, calculation/model validation registry, configuration staleness and controlled Design → As-Built → Commissioning → Operational baselines.
- ITP/FAT/SAT/QCP, construction QA, punch/handover, controlled document/vendor/bid/asset/warranty/lessons/checklist/feedback records.
- Traceable SCADA point-list, metering, OT/IT cybersecurity and grid-study architectures remain foundations where no live driver/validated solver exists.
- Correlated-normal energy uncertainty budget with explicit contributor sources/correlations and P50/P75/P90 exceedance convention; no bankability approval is implied.
- Project controls/deliverables, lifecycle TCO, FMEA/RAM/spares foundations, energy reconciliation, registered-project KPI/benchmarking and release-readiness blockers.

Every `IMPLEMENTED` capability must carry module, method, tests and explicit limitations; see `docs/IMPLEMENTATION_PROOF.md`.

## Foundations and limitations

Typed weather/TMY metadata, 3D obstacles/horizon/tracker metadata, electrical
topology/study adapters, structural inputs, warranties, procurement/commissioning,
financing/tax/FX, digital-twin maturity, calibration periods, FMEA, jobs/experiments,
interoperability and document/localization interfaces are foundations. They do
not execute unsupported physical studies, professional approvals or external
proprietary programs.

There is no advanced AOI/IAM, anisotropic-diffuse, horizon/3D shading, bifacial or
tracker solver, DC-coupled or multiple-bank dispatch, electrochemical degradation,
LCOS, TOU/demand-tariff optimizer, automated PDF/OCR datasheet ingestion, advanced
ML/RL control, environmental model, DOCX/PDF/XLSX renderer or database service.
The compiler supports one inverter per candidate, one AC battery bank, at most
200 candidate evaluations and 5000 panels/layout. Geometry is not survey-grade
by default. Missing/unsupported engineering domains remain NOT_CHECKED.

This software prepares preliminary engineering data. It is not IFC, stamped,
construction approved, structurally certified, protection coordinated, legally
compliant or bank approved. See [equations and conventions](docs/ENGINEERING_METHODS.md).

## Local use and tests

Python 3.12 is the baseline. Runtime requirements are in requirements.txt;
requirements-dev.txt adds pytest. Existing NumPy/Shapely/PyProj/MCP dependencies
are reused. The only added dependency is pinned first-party tzdata for portable
IANA timezone/DST handling. No large solver or document dependency is added.

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe scripts/generate_release_assets.py
.venv\Scripts\python.exe scripts/acceptance.py
.venv\Scripts\python.exe -m app.run
```

For a fresh environment install `requirements-dev.txt` into an isolated venv.
`/health`, `/capabilities`, `/openapi.json`, existing `/v1/*` routes and `/mcp`
remain available. `/v1/*` accepts bearer authentication when VIDA_API_TOKEN is
configured; `/mcp` retains the existing unauthenticated contract. Defaults permit
loopback MCP hosts. No plant-control command exists.

## VIDA AI panel

The independent Persian product surface is served at `/panel` and does not replace `/mcp` or the ChatGPT OAuth settings. See [VIDA AI panel](docs/VIDA_AI_PANEL.md) for local run instructions, the three subscription plans, and which integrations stay disabled until credentials exist.

## GitHub -> Render deployment

This package includes `Dockerfile` and `render.yaml` at repository root. Push the
contents of this directory to the Git repository used by Render, then deploy the
existing `vida-pvsolar` service or create/sync a Blueprint from `render.yaml`. The
Blueprint configures Docker runtime, `/health`, the public MCP host/origins and
stateless HTTP. Secret values are intentionally not stored in Git and remain
manual Render environment variables. See `RENDER_DEPLOY_CHECKLIST.md` before
promoting the software version from `1.1.0-rc2` to `1.1.0`.

## Documentation and local release evidence

- [Architecture](docs/ARCHITECTURE.md)
- [Engineering methods](docs/ENGINEERING_METHODS.md)
- [Feature matrix and numbered scope](docs/FEATURE_MATRIX.md)
- [145-item Master Engineering matrix](docs/MASTER_ENGINEERING_MATRIX.md)
- [256-item Professional Maturity matrix](docs/PROFESSIONAL_MATURITY_MATRIX.md)
- [Implementation proof obligations](docs/IMPLEMENTATION_PROOF.md)
- [Professional maturity upgrade notes](docs/PROFESSIONAL_UPGRADE.md)
- [Exact MCP tool list and contracts](docs/MCP.md)
- [Security](docs/SECURITY.md)
- [Local/Docker/hosting portability](docs/DEPLOYMENT.md)
- [Local acceptance report](release/ACCEPTANCE_REPORT.md)
- [Machine acceptance results](release/acceptance.json)

BUILD_REPORT.md and older plugin overlay archives are historical baseline artifacts.
The Stage G reviewed plugin package is 1.0.4 and remains independently versioned
from the backend. Current backend acceptance evidence lives under release/. No push,
merge, Render deployment or production plugin modification is authorized or
performed by the release scripts.
