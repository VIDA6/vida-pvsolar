# Nested source review: `vida-pvsolar/`

Review date: 2026-10-02. Scope: the nested project at `C:/Users/PAVILION PLUS/vida-pvsolar/vida-pvsolar`, its 12 embedded repositories, and comparison with the parent application. Paths below are relative to the parent workspace unless explicitly stated otherwise.

This is a static source and provenance review. README files, licenses, package manifests, representative implementations and test sources were inspected. No downloaded scripts, installers, library test suites, native applications or network connectors were executed. Presence of a test source is not a passing test result. Recommendations describe future integration work, not capabilities already installed in Vida.

## Conclusions

- The nested backend is a duplicate of the existing backend for all 44 files under its `app/` and all 16 files under its `tests/`: SHA-256 comparisons found every matching file identical. It is not an additional implemented 3D/PV engine.
- Its primary new value is the collection of 12 upstream repositories: PV physics, bifacial irradiance, power-system optimization, PVsyst file examples, SketchUp development references, and two geometry research projects.
- The strongest engineering additions are a version-pinned optional `pvlib` adapter and then `solarfactors` for suitable row geometries. They fill explicitly documented gaps in the current screening model, after input contracts and validation are added.
- PyPSA is valuable for a separate optimization/study execution path. It has a materially heavier dependency set than the current backend and should not be treated as a drop-in replacement for the deterministic dispatch service.
- The six SketchUp repositories support a future SketchUp extension. They are not a server-side SketchUp runtime or an existing Vida bridge.
- The collection does not demonstrate a complete automatic, terrain-aware, electrically constrained 3D PV layout engine. The presence of its ingredients must not be advertised as that capability.

## Duplicate and additional material

The following compares files present in the nested tree against their same-relative-path counterparts in the parent. It is not a count of files found only in the parent.

| Nested section | Byte-identical | Changed | Nested-only | Classification |
|---|---:|---:|---:|---|
| `app/` | 44 | 0 | 0 | Duplicate backend; no merge needed |
| `tests/` | 16 | 0 | 0 | Duplicate application tests |
| `docs/` | 11 | 6 | 1 | Mostly duplicate documentation; reconcile claims against source |
| `scripts/` | 5 | 1 | 1 | Additional acquisition helpers, not runtime functionality |
| `upstream_reference/` | 40 | 0 | 0 | Existing curated reference collection, already present in parent |
| `plugin_overlay/` | 23 | 0 | 0 | Existing plugin overlay, already present in parent |
| `fixtures/` | 4 | 0 | 0 | Existing fixtures |
| `artifacts/` | 20 | 0 | 0 | Historical evidence, already present in parent |
| `release/` | 10 | 5 | 0 | Generated release evidence; do not merge as proof of current execution |
| `dist/` | 1 | 0 | 0 | Duplicate packaged overlay |

Both nested `VERSION:1` and `README.md:3` declare `1.1.0-rc2`. The six changed nested documentation files are `ARCHITECTURE.md`, `FEATURE_MATRIX.md`, `IMPLEMENTATION_PROOF.md`, `MASTER_ENGINEERING_MATRIX.md`, `MCP.md`, and `PROFESSIONAL_MATURITY_MATRIX.md`. The nested-only document is `docs/3D_PV_LAYOUT_ENGINE_RESEARCH.md`.

That research document explicitly marks itself preliminary at line 3. Its universal claim that no unified engine exists at lines 8-12, estimated popularity at line 58, and a 95% readiness assessment at line 86 are not verified findings of this review. Use it as a research backlog; re-derive technical/API claims from primary source implementations before implementation.

The acquisition helpers are `vida-pvsolar/scripts/download_research_repos.sh` and `vida-pvsolar/scripts/download_repos.py`. Their repository lists are useful provenance starting points (`.sh:20-33`, `.py:13-26`), but they clone current HEAD rather than pinned revisions (`.py:49`) and remove `.git` metadata before packaging (`.py:54-58`, `118-125`). Preserve an explicit source revision/license manifest before using such an acquisition workflow. They were not run.

`vida-pvsolar/python-installer.exe` is an installation artifact, not reusable engineering source. Its authenticity and runtime behavior were not verified. The nested `dist/`, ZIP checksums, build reports and release reports belong in a historical-artifact category, not the backend dependency list.

## Complete classification of embedded repositories

Priority meanings: **P1** = highest-value next engineering work; **P2** = useful second-stage integration or a bounded proof of concept; **P3** = reference, research or developer tooling. These are recommendations for this project, not upstream quality ratings.

| Repository / observed local revision | What is useful | Recommended category and priority | Observed license / local tests | Limits and prerequisites |
|---|---|---|---|---|
| `pvlib-python` / `ddcc776134f5` | Solar position; anisotropic irradiance transposition; IAM; wind-dependent cell temperature; single-axis/backtracking; bifacial models; PVGIS/TMY readers; module/inverter model chain | Optional PV physics engine and independent benchmark, **P1** | BSD-3-Clause; 59 `test_*.py` files under `tests/` | Add explicit model choices, parameters, timestamp/unit handling and evidence metadata. No automatic terrain/roof layout engine. Package adds pandas, SciPy, h5py, requests and timezone dependencies. |
| `solarfactors` / `ecbfc863657e` | Front/rear row irradiance, view factors and interreflection, serial/parallel time-series runs | Optional bifacial/row shading adapter after pvlib, **P1/P2** | BSD-3-Clause; 12 `test_*.py` files under `pvfactors/tests/` | A 2D row model, not arbitrary 3D obstacle shading. Distribution name is `solarfactors`; import namespace remains `pvfactors`. Requires row height/width/GCR, azimuth/tilt, weather and albedo. |
| `PyPSA` / `ae2ce7f73dea` | Storage dispatch/capacity optimization; multi-component energy networks; linear and nonlinear power flow; optimization and subsequent power-flow tests | Separate optimization/study worker, **P2** | MIT; 88 `test_*.py` files under `test/` | Requires explicit network/load/tariff/asset constraints, solver status handling and validation. Local manifest requires pandas >=3.0, linopy >=0.9.0, highspy and many data/plotting libraries. Does not establish protection coordination or construction approval. |
| `pvsyst_tools` / `f6e8e4b9e181` | PAN/OND structure examples; module parameter mapping into pvlib; 71 PAN and 2 OND sample files | Parser compatibility research and fixture candidates, **P2** | `setup.py:45` declares BSD 3-clause, but no standalone license file observed; manual sandbox, no standard `test_*.py` suite found | Version 0.0.1, alpha metadata and Python 3.6 classifier. Do not overwrite Vida's existing parser. Source/data redistribution provenance should be resolved before copying. `.MET` is advertised in package description but no dedicated MET reader was identified in inspected source. |
| `htmldialog-examples` / `130205067a7e` | Ruby-to-JavaScript callbacks, JSON synchronization, dialog lifecycle, selection/material observers | SketchUp UI patterns, **P2/P3** | MIT; no automated test files observed | Examples, not a finished Vida UI or backend bridge. Bundled JS/CSS must be reviewed and versioned if reused. Needs testing within supported SketchUp versions. |
| `ruby-api-docs` / `3f48e302fca9` | Offline reference for Model/Entities/Geometry/ShadowInfo/HtmlDialog, extension requirements, import/export and release notes | Documentation/reference, **P3** | No standalone repository license file observed; `file.TOS.html` points to Trimble developer terms; no tests expected | Documentation, not executable SketchUp. Do not infer that documentation may be redistributed under the licenses of separate example repositories. |
| `ruby-api-stubs` / `ec2e0bff9c3e` | IDE completion/static understanding of SketchUp Ruby API; Solargraph setup | Developer-only dependency, **P3** | MIT; gem metadata version 0.7.11; no automated tests observed | Stubs do not implement SketchUp. README says API only runs inside SketchUp and interactions must be on its main thread. |
| `sketchup-ai-skill` / `10e1e0fb47ab` | Checklists/examples for extension namespaces, tool lifecycles, observers, HtmlDialog and geometry safeguards | Reviewed developer guidance, **P3** | MIT; Markdown example tests only, no executable test suite observed | Community guidance, not an API implementation or validated engineering solver. Its instructions are source content under review, not authority over this task. Confirm concrete API/version claims against official docs. |
| `sketchup-ruby-api-tutorials` / `f9827d173c6f` | Extension registration, geometry creation, interactive tools, inference locking, selection, examples with and without explanatory comments | SketchUp extension scaffolding/reference, **P2/P3** | MIT; no automated test files observed | Examples are training material. A project-specific namespace, units/CRS contract, undo lifecycle and import/export bridge remain to be built. |
| `solar-north` / `004c8174b30d` | Solar north alignment, NorthAngle access, compass/interactive tool UX and localized angle input | Small SketchUp north/orientation adapter, **P2** | MIT; no automated test files observed | Helps preserve north conventions between SketchUp and Vida. Does not calculate PV energy yield or validate an entire shading model. |
| `self-shadowing-analysis` / `d22c1b98f08c` | DXF/CSV 2D line extraction; sampled illuminated intervals; solar-vector projection; plotting/export research | Bounded 2D shading experiment, **P3** | MIT; no automated test files observed | Structural cross-section model, not full-site 3D shade/irradiance. DXF importer discards z; arc/spline approximation and fixed ray length require characterization. Desktop GUI dependency stack is unsuitable as a direct server requirement. |
| `topo-tessellate` / `f6232d00e6c7` | GeoTIFF/SRTM loading, OSM footprints/heights, terrain/building mesh generation, clustering and spatial filtering | Terrain preprocessing research/separate tool, **P3** | GPL-3.0 text; 1 `test_*.py` source file | Oriented toward 3D printing, including mesh scaling/simplification. Estimated/default heights cannot become measured engineering inputs. Python 3.10 Conda environment with GDAL/rasterio/MeshLib is a separate stack. Resolve licensing approach before copying into the MIT project. |

File counts are specific to the checked-out local source. They are not numbers of executed tests or evidence of passing upstream CI. Local revisions identify the snapshots reviewed; upstream freshness was not checked online.

## Exact integration points and evidence

### 1. PV physics and benchmark path

Current Vida source:

- `app/platform/solar_physics.py:47`: screening solar position.
- `app/platform/solar_physics.py:89`: plane-of-array calculation.
- `app/platform/solar_physics.py:113`: NOCT temperature.
- `app/platform/solar_physics.py:119`: DC power.
- `app/platform/solar_physics.py:127`: inverter AC/clipping.
- `app/platform/solar_physics.py:152`: profile simulation orchestration.
- `app/platform/solar_physics.py:238`: explicit missing IAM, spectral, near-shading, bifacial, tracker, terrain and dynamic inverter-efficiency models.
- `app/platform/models.py:159` and `:167`: weather/profile input contracts; `:226-235`: timestamp, length and time-basis consistency checks.

Useful upstream entry points:

- `vida-pvsolar/pvlib-python/pvlib/solarposition.py:30` (`get_solarposition`).
- `vida-pvsolar/pvlib-python/pvlib/irradiance.py:278` (`get_total_irradiance`) and `:1159` (`perez`).
- `vida-pvsolar/pvlib-python/pvlib/iam.py:30` (`ashrae`) and `:97` (`physical`).
- `vida-pvsolar/pvlib-python/pvlib/temperature.py:329` (`pvsyst_cell`) and `:434` (`faiman`).
- `vida-pvsolar/pvlib-python/pvlib/tracking.py:14` (`singleaxis`); backtracking/horizon test cases at `tests/test_tracking.py:169`, `:326`, `:344`.
- `vida-pvsolar/pvlib-python/pvlib/modelchain.py:248` (`ModelChain`) and `:1582` (`run_model`).
- `vida-pvsolar/pvlib-python/pvlib/iotools/pvgis.py:434` (TMY) and `:721` (horizon).
- `vida-pvsolar/pvlib-python/pyproject.toml:12-22` (Python >=3.11, dependencies, license), `:48-56` (optional dependencies, including solarfactors).

Recommended integration contract: preserve the current screening path; add an explicit model/provider selector and convert results to the existing typed profile/package. Record library version, model identifier, parameter sources, timezone and unit conventions. Missing required weather/model inputs remain unknown. First validate against independent known cases, then compare representative project profiles without relabeling numerical agreement as certification.

### 2. Bifacial irradiance and row shading

- `vida-pvsolar/solarfactors/README.rst:4-17` describes its 2D scope and the retained `pvfactors` namespace.
- `vida-pvsolar/solarfactors/pvfactors/run.py:19` offers `run_timeseries_engine`; `:117` offers parallel execution.
- `vida-pvsolar/solarfactors/pvfactors/engine.py:10` defines `PVEngine`.
- `vida-pvsolar/solarfactors/pvfactors/tests/test_engine.py:281` tests back shading, `:328` a full-year fast mode, and `:502`/`:565` shading/zero-tilt continuity.
- `app/platform/foundations.py:45-59` already has Scene/horizon/tracker metadata; `app/platform/models.py:46` has module bifaciality.

Those foundations are useful input destinations, but an operational bridge still needs geometry validation, front/rear absorbed irradiance mapping, albedo provenance and checks against double-counting losses. For an infinite-row approximation, also assess `vida-pvsolar/pvlib-python/pvlib/bifacial/infinite_sheds.py:376` before adding a separate model dependency.

### 3. Dispatch optimization and network studies

- `app/platform/simulation.py:51` is the existing deterministic simulation path; `app/platform/optimization.py:25` ranks supplied candidate metrics, not a power-system solver.
- `app/platform/foundations.py:93` defines Topology; `:115`, `:125`, `:132` define StudyRequest, StudyResult and StudyAdapter.
- `vida-pvsolar/PyPSA/pypsa/optimization/optimize.py:697` builds the optimization model; `:936` solves it.
- `vida-pvsolar/PyPSA/pypsa/network/power_flow.py:841` and `:861` expose linear/nonlinear network flow.
- `vida-pvsolar/PyPSA/test/test_lopf_storage.py:26` and `:32` contain storage optimization and energy marginal-cost test sources; `test/test_lopf_and_subsequent_power_flow.py:6` covers optimization followed by flow.
- `vida-pvsolar/PyPSA/pyproject.toml:30-52` is the observed dependency contract.

Recommended design: a bounded job interface with explicit input snapshots, solver limits/status, infeasibility reporting and result evidence, rather than allowing an optimization solver to silently alter the existing deterministic service behavior. Validate storage efficiency/SOC/time-step conventions before using results as Vida design metrics.

### 4. PVsyst interchange

- Existing Vida `app/services/pvsyst.py:27`, `:80`, `:165` already implements parsing, normalization and the public parser function.
- Existing `docs/SOURCE_REGISTER.md:30` already records a decision to write a clean parser because no repository license was found in a supplied pvsyst_tools archive.
- New reference `vida-pvsolar/pvsyst_tools/pvsyst/module.py:323-353` maps PAN values to pvlib names and performs temperature-coefficient unit conversion.
- `vida-pvsolar/pvsyst_tools/pvsyst/inverter.py:21-47` parses OND sections, with a comment targeting PVsyst 6.7.6.
- `vida-pvsolar/pvsyst_tools/pvsyst/core.py:14-30` parses two-space indentation; `:35` uses a fixed ten-level temporary structure; `:41-45` splits at `=` and silently skips parse exceptions. These are concrete reasons not to substitute it blindly for a validated parser.
- `vida-pvsolar/pvsyst_tools/pvsyst/test/ipython_sandbox.py:41` provides `test_io`, but this is a manual sandbox rather than a standard pytest suite. The directory contains exactly 71 PAN and 2 OND fixtures.
- `vida-pvsolar/pvsyst_tools/setup.py:32`, `:45`, `:53`, `:64` show version, declared license, alpha status and older Python classifier.

Recommended use: build a compatibility matrix of PAN/OND field names, nesting, encodings, coefficients and unsupported sections. Retain unknown fields and explicit parsing issues. Test the existing parser with properly sourced fixtures; do not imply execution of proprietary PVsyst or validation against all PVsyst versions.

### 5. SketchUp development bundle

- `vida-pvsolar/htmldialog-examples/README.md:44-69` documents JSON/UI synchronization. `src/step05.rb:24-39` registers ready/accept/cancel/apply callbacks; `:57` updates the JavaScript view.
- `vida-pvsolar/ruby-api-stubs/README.md:5-7` states the in-SketchUp runtime and main-thread requirement. `sketchup-api-stubs.gemspec:4` declares version 0.7.11.
- `vida-pvsolar/ruby-api-docs/file.TOS.html:152-154` is the observed terms pointer. Its release notes include 2026.2 entries, but the local docs do not establish the user's installed SketchUp version.
- `vida-pvsolar/sketchup-ruby-api-tutorials/README.md:19-25` distinguishes explanatory tutorials from shorter example code. Relevant scaffolds include `examples/01_hello_cube`, `02_custom_tool`, `03_press_drag_release_tool`, `04_vcb_tool`, `05_tool_inference_lock` and `99_in_tool_selection`.
- `vida-pvsolar/solar-north/src/su_solarnorth/north_tool.rb:114`, `:124`, `:159` show NorthAngle writing/reading and angle conversion. Its `README.md:5-15` explains north/shadow and UX purposes.
- `vida-pvsolar/sketchup-ai-skill/sketchup_api_skill.md:316` covers HtmlDialog, `:364` discusses inches, and `:458-473` contains example tests. These are guidance examples; their existence is not executed validation.

Recommended future bridge: a SketchUp extension extracts roof faces, obstacles, transforms and solar north, converts SketchUp lengths into explicit SI units, and submits a bounded geometric package to Vida. Vida's `app/services/roof.py:11` (plane fitting), `:56` (packing), `app/platform/foundations.py:37-59` (obstacles/scene) and package/geometry services are natural destinations. Return layout geometry and evidence for drawing inside a single controlled SketchUp operation. No such bridge was identified by a search of current `app/` and requirement files.

### 6. Geometry research with limited direct reuse

`self-shadowing-analysis`:

- `README.md:3-9`, `:38-61`: structural cross-section analysis, solar position input, illuminated-segment CSV output, no thermal material model.
- `cad_utils.py:8-46`: DXF entities become 2D LineStrings; z coordinates are dropped at `:17` and `:23`, curves are sampled.
- `cad_utils.py:90-104`: DXF/CSV loading and optional translation to a local origin.
- `raytrace.py:19-33`: sampled interval interface; `:54-67`: scale-dependent tolerances and fixed 1000-unit ray length.
- `requirements.txt:6`, `:11-17`: pinned NumPy/Shapely and PySide6 stack differs from the current application dependencies.

Useful as an isolated 2D experiment and source of edge cases. A 3D engineering shading service still needs validated 3D geometry, sun vectors, occlusion tests, diffuse/ground effects and electrical mismatch treatment as applicable.

`topo-tessellate`:

- `README.md:3-8`: SRTM/GeoTIFF, OSM, tiling and adaptive mesh purpose; `:24-26`: GPL-3.0 notice.
- `terrain_generator/geotiff.py:58`: raster elevation input; `srtm.py:69`: HGT reader.
- `terrain_generator/buildingsextractor.py:310`: Overpass query; `:400-442`: height extraction, estimated 3 m per floor and default height fallback.
- `terrain_generator/modelgenerator.py:454`: elevation-to-mesh; `:658`: scaling to print dimensions; `:685`: terrain generation.
- `terrain_generator/elevation.py:18-70`: geographic-to-local coordinate handling; documentation says index coordinates, but implementation returns geodesic distances. A project integration must establish an explicit CRS and coordinate contract.
- `tests/test_buildings_processor.py:16-36`: bbox-related tests; this single test source does not establish DEM, vertical-datum or mesh accuracy.
- `environment.yml:6-21`: Python 3.10/GDAL/rasterio/MeshLib environment.

Use a separate experiment or independently designed adapter after licensing and data-provenance review. Preserve real-world scale, CRS, vertical datum, raster resolution and nodata behavior. Mark OSM inferred heights and simplification as assumptions; do not feed them into design approval as measured survey data.

## Dependency and packaging implications

The nested `requirements.txt:1-11` lists the existing FastAPI/MCP/NumPy/Shapely/PyProj/httpx/Earth Engine/tzdata stack. It does not declare pvlib, solarfactors, PyPSA, a Ruby bridge or the two geometry research applications. A scoped search of the parent's `app/`, `requirements.txt` and `requirements-dev.txt` found no references/imports for these libraries. Merely placing source repositories inside the workspace does not activate them.

Use maintained, pinned package dependencies for selected libraries rather than copying their entire source trees into the runtime. Keep documentation, IDE stubs, examples, installers, download helpers and legacy release artifacts outside deployed application content. Preserve notices for reused upstream code. Licensing observations here are a source inventory, not a legal compatibility conclusion.

The nested `.dockerignore:1-14` excludes existing references/overlay/dist/ZIPs but does not enumerate the 12 new repository directories or `python-installer.exe`. Any deployment from that nested directory should explicitly define what belongs in the build context; do not assume this review has validated or changed its packaging.

## Ordered next steps

1. Keep the parent application as the source of truth; retain the nested project as research input and record the listed source revisions.
2. Create an optional pvlib benchmark/adapter specification covering models, required inputs, units, time basis, evidence and output compatibility.
3. Extend the PVsyst compatibility matrix and evaluate fixture provenance, using the existing Vida parser as the implementation baseline.
4. Specify the SketchUp geometry/north/units exchange contract and prototype one roof/obstacle/layout round trip using the example bundle.
5. Evaluate bifacial row irradiance with explicit valid geometry and compare the pvlib infinite-sheds and solarfactors model scopes.
6. Prototype PyPSA in an isolated environment for a bounded storage/network case; validate model conventions and solver outcomes before backend adoption.
7. Treat self-shadowing-analysis and topo-tessellate as research tracks; close the geometry, data-quality, licensing and testing gaps before promoting any part into the engineering core.

## Review limitations and corrections

- No live upstream, release freshness, package installation, SketchUp runtime, solver run, irradiation benchmark, parsing execution or test execution was performed.
- The two geometry projects and SketchUp examples had no discovered standard automated test files; this does not prove that no testing exists upstream or outside the supplied copy.
- Exact PVsyst fixture count is **71 PAN + 2 OND**. The presence of its manual sandbox is acknowledged; it must not be described simply as having no tests of any kind.
- Reported automated test-source counts use `test_*.py` within the repositories' test directories. Broader filename matches also include data/workflow files and are intentionally not used.
- Historical release reports and copied README claims were not accepted as evidence that added capabilities work in the current parent application.
