# Source Register and Selection Decisions

The following decisions are based on the uploaded archives inspected for this build.

## Incorporated as runtime ideas / clean implementation

| Uploaded source | Useful area | License observed | Build decision |
|---|---|---|---|
| `earthengine-api-master.zip` | Earth Engine Python/REST auth and geospatial access | Apache-2.0 | Use official PyPI dependency; copy only small licensed reference material. |
| `js-solar-potential-main.zip` | Google Solar Building Insights, Data Layers, GeoTIFF visualization | Apache-2.0 | Keep selected reference files; implement backend proxy independently. |
| `forecast_solar-master.zip` | PV production forecast API concepts | MIT | Keep README/license reference; no external call required by runtime. |
| `solaredge-main.zip` | SolarEdge monitoring API concepts | MIT | Keep README/license reference; runtime uses neutral telemetry schema. |
| `FusionSolar-master.zip` | Huawei FusionSolar client concepts | MIT | Keep README/license reference only; old client is not runtime dependency. |
| `PVSystemCalc-main(1).zip` | PV electrical sizing concepts | MIT | Keep license/reference; do not trust as final engineering authority. |
| `PVSystems-master(1).zip` | Modelica PV/converter/storage dynamics | MIT | Architecture reference; not bundled into web runtime. |
| `deye-inverter-mqtt-main(1).zip` | Deye Modbus/MQTT telemetry | Apache-2.0 | Reference docs only; no write/control code in backend. |
| `home_assistant_solarman-main(1).zip` | Solarman local telemetry | Apache-2.0 | Reference docs only. |
| `home-assistant-goodwe-inverter-master(1).zip` | GoodWe local telemetry | MIT | Reference docs only. |
| `solariot-master(1).zip` | Generic Modbus/MQTT/Influx/Prometheus patterns | MIT | Reference docs only. |
| `mpp-solar-master(1).zip` | MPP Solar device telemetry patterns | MIT | Reference docs only. |
| `SolarPanelDefectDetect-master(1).zip` | PV defect classification concepts | CC0-1.0 | Reference only; no model weights bundled. |
| `solar-panel-segmentation-master(1).zip` | Aerial PV segmentation | MIT | Reference only; no model weights bundled. |
| `DeepSolar-master(1).zip` | Solar panel recognition/segmentation | MIT | Reference only; legacy TensorFlow code not runtime. |
| `Deep-Learning-for-Solar-Panel-Recognition-main.zip` | PV recognition research | MIT top-level, embedded YOLOv5 GPL-3 | Do not copy model subtree; avoid mixed-license runtime. |

## Used for file-format understanding but not redistributed as source

| Uploaded source | Reason |
|---|---|
| `pvsyst_tools-master(1).zip` | Very useful PAN/OND parser and fixtures, but no repository license was found in the uploaded archive. A new clean parser was written in this package instead. |
| `PVsyst_Seattle_Residential_Project-main(1).zip` | Useful `.PRJ/.SHD/.MET` validation sample, but no redistribution license was found. Not copied. |
| `PVsyst-main (1)(1).zip` | Useful `.PRJ/.VC0/.SIT/.MET` sample, but no redistribution license was found. Not copied. |
| `Solar-Roof-AI-main(1).zip` | Useful roof segmentation/polygon/panel packing ideas, but no repository license was found. New geometric packing code was written instead. |
| `PVSystemEvaluation-main(1).zip` | Useful O&M/performance concepts, but no repository license was found. Not copied. |
| `PVresearch-master(2).zip` | Useful PVsyst/NREL/TMY/row-to-row research code and data, but no repository license was found. Not copied. |
| `thermography-master(1).zip` | Useful thermography concepts, but no repository license was found. Not copied. |
| `google-maps-solar-api-main.zip` | Useful wrapper/proxy ideas, but no repository license was found in the uploaded archive. The backend uses a fresh HTTP client instead. |
| `pvsystPanelAutomation-master(1).zip` | Useful surrogate-ML concept, but no repository license was found. Not copied. |
| `PVSystemPerf-master(2).zip` | Useful performance-monitoring concepts, but old bundled dependencies and no clean redistribution path were suitable for the runtime. Not copied. |
| `growatt2mqtt-main(1).zip` | Useful Growatt telemetry ideas, but no root license was found in the uploaded archive. Not copied. |
| `Machine-Learning-for-Solar-Energy-Prediction` (GitHub link) | Useful forecasting methodology (weather preprocessing, PCA, boosting, RNN/LSTM), but no clear root repository license was identified during inspection. No code was copied; the generated ridge baseline is independent. |

## Deliberately not incorporated

- `OpenDTU-master(1).zip`: GPL-2.0. Valuable project, but kept outside the core backend to avoid coupling the permissive backend distribution to GPL code.
- `huawei_solar-main(1).zip`: AGPL-3.0. Kept outside the core web service for licensing separation.
- Sketchub/Skelion look-alike repositories that were unrelated to Trimble SketchUp / PV Skelion.
- `NearFutureSolar`: game mod, unrelated to PV engineering runtime.
- Large raw datasets/model weights that would make Docker hosts builds needlessly heavy.

## Generated code in this repository

Everything under `app/`, `tests/`, most of `docs/`, `Dockerfile`, and the plugin overlay additions were generated specifically for Vida PVSolar Cloud Backend. They do not copy unlicensed upstream implementation code.


## Engineering dependency promotions — 2026-10-02

| Source Repository | License | Exact File / Function | Reason | Integration Method | Vida boundary |
|---|---|---|---|---|---|
| `https://github.com/pvlib/pvlib-python` (local research snapshot `ddcc776`; runtime package pinned separately) | BSD-3-Clause, read from upstream `LICENSE` | `pvlib/solarposition.py` → `get_solarposition`; `pvlib/irradiance.py` → `get_total_irradiance`, `get_extra_radiation`, `aoi_projection`; `pvlib/atmosphere.py` → `get_relative_airmass` | Replace/benchmark only solar-position and POA-transposition portions of the screening chain with a maintained physics library while preserving Vida provenance and loss boundaries. | `DEPENDENCY` + Vida-owned `app/platform/pvlib_physics.py` adapter | Runtime pin `pvlib==0.16.1`; selectable `PVLIB` engine. NOCT temperature, linear DC power, inverter conversion/clipping, loss accounting, QA and provenance remain Vida-native. |

No pvlib source file is copied into Vida Core. The adapter calls public package APIs and records the selected engine/model and library version in simulation output.


## Phase 7 load-profile source review — 2026-10-02

| Source Repository | License observed | Exact File / Function | Decision | Vida use |
|---|---|---|---|---|
| `https://github.com/NatLabRockies/resstock` — local commit `dd25369f41a83a0767aefeeac0b6f8a0b0edd649` | Custom Alliance for Energy Innovation ResStock license in `LICENSE.md`; redistribution conditions apply | `resources/hpxml-measures/BuildResidentialScheduleFile/resources/schedules.rb` → `ScheduleGenerator`, `create_stochastic_schedules`, `simulate_occupant_activities`, `generate_occupancy_schedules`, `fill_plug_loads_schedule`, `generate_plug_load_schedule`; `resources/hpxml-measures/HPXMLtoOpenStudio/resources/schedules.rb` → `HourlyByMonthSchedule`, `HourlyByDaySchedule`, `MonthWeekdayWeekendSchedule`, `Schedule.annual_equivalent_full_load_hrs`, `SchedulesFile.import/export`, `calc_design_level_from_annual_kwh` | **REFERENCE_ONLY / future ADAPT after license review** | Architecture and validation reference for future stochastic/building-stock schedule adapters. No ResStock source copied into Vida Core. |
| `https://github.com/NatLabRockies/ComStock` | Not evaluated from source in this phase | Local checkout contained only `.git` metadata; no usable working tree | **REVIEW_REQUIRED** | No runtime/code reuse claim. |
| RAMP / RichardsonPy / AMPED / household load-profile generators / EnergyPlus / OpenStudio / FLEX / MEASUR / eCalc | Not evaluated because no usable matching checkout was found in the current workspace | N/A | **NOT_INTEGRATED** | Future research candidates only. |

Phase 7 implementation under `app/platform/loads.py`, `app/services/load_catalog.py`, `app/services/load_profile.py` and `app/services/motor_starting.py` is Vida-native and does not copy ResStock/ComStock implementation code.


## Phase 8 bill / document intelligence source review — 2026-10-03

| Source / dependency | Observed version / evidence | Decision | Vida boundary |
|---|---|---|---|
| `pypdf` | Runtime pinned to `pypdf==6.19.0` | **DEPENDENCY** | Used only through Vida-owned native PDF text/layout adapter. No PDF scripts/actions are executed. |
| `jdatetime` | Runtime pinned to `jdatetime==6.1.0` | **DEPENDENCY** | Used only for explicit Solar-Hijri/Gregorian date normalization; raw date evidence is preserved. |
| Local `vida/vida-pvsolar/PaddleOCR-main` | Local LICENSE states Apache License 2.0 | **REFERENCE_ONLY / OPTIONAL SERVICE CANDIDATE** | No PaddleOCR source is copied into Core and no heavy OCR runtime is bundled. Core uses an engine-neutral optional HTTP OCR adapter. |

The installed wheel metadata for pypdf/jdatetime did not expose a license field/classifier in this environment, so this audit does not invent a package-license assertion from absent metadata. Redistribution/license claims should use authoritative upstream license files when that becomes a release requirement.


## Phase 8 bill / consumption intelligence sources - 2026-10-03

| Source / dependency | Version / evidence | License observed | Decision | Vida use |
|---|---|---|---|---|
| `pypdf` | Runtime package `6.19.0`; package metadata inspected with `pip show` | BSD-3-Clause | **DEPENDENCY** | Native PDF text/layout extraction through Vida-owned `app/adapters/pdf_text.py`; no pypdf source copied into Core. |
| `jdatetime` | Runtime package `6.1.0`; package metadata inspected with `pip show` | PSF-2.0 | **DEPENDENCY** | Solar-Hijri date normalization in `app/services/bill_normalization.py`; raw bill date remains preserved separately. |
| Local `vida/vida-pvsolar/PaddleOCR-main` snapshot | Local `LICENSE` states Apache License 2.0; local nested Git origin currently resolves to the Vida repository rather than a trustworthy upstream identity | Apache-2.0 file observed locally; repository identity requires caution | **REFERENCE_ONLY / OPTIONAL SERVICE** | No PaddleOCR source or model is copied into Vida Core. OCR is isolated behind `app/adapters/ocr.py` and may be provided by an external HTTP OCR service. |

Phase 8 implementation under `app/platform/bills.py`, `app/platform/document_intelligence.py`, `app/adapters/`, and the bill/consumption services is Vida-owned integration code. OCR runtime availability is not claimed unless the optional service health check succeeds.

## Phase 9 GIS / Site Intelligence sources — 2026-10-03

| Source / dependency | Observed version / endpoint | Decision | Vida boundary |
|---|---|---|---|
| `shapely` | local runtime 2.1.2 | **DEPENDENCY** | Geometry validation/repair and topological operations. Results are not survey certification. |
| `pyproj` | local runtime 3.7.2 | **DEPENDENCY** | Explicit CRS transformations, UTM and local metric projections. |
| PVGIS JRC API | official versioned `/api/v5_3/tmy` | **LIVE PROVIDER** | TMY GHI/DNI/DHI/temperature/wind adapter. LIVE only after successful current request. |
| PVGIS JRC API documentation | official European Commission JRC API documentation | **AUTHORITATIVE REFERENCE** | Confirms versioned API entry points, TMY tool and JSON output contract. |
| PVGIS 6 | separate JRC API family | **REFERENCE_ONLY / FUTURE ADAPT** | No equivalence with the current v5.3 adapter is claimed. |
| Google Earth Engine | existing initialization/status adapter | **FOUNDATION_ONLY for Phase 9 resource queries** | Configuration/readiness is not treated as live resource data. |

## Stage E TSETMC market-data source — 2026-10-03

- Local HAR reviewed read-only: `C:\Users\Technical1\Downloads\tsetmc.ir(2).har`
- Runtime provider host: `https://cdn.tsetmc.com`
- Decision: **ADAPT public response schema; DO NOT COPY browser/session metadata**
- Sanitization excludes cookies, session tokens, temporary auth, browser fingerprints and personal identifiers.
- Live read-only smoke on 2026-10-03 returned 2 energy-market snapshots for trading date 2026-10-03.

## Stage F PVsyst PAN/OND — 2026-10-03

- Installed software verified: `C:\Program Files\PVsyst8.1.4\PVsyst.exe`
- File/Product version: `8.1.4.48838`
- Vida use: **text-file parsing/import only**
- No undocumented native PVsyst execution, reverse engineering, or simulation-equivalence claim.
- PAN/OND file SHA-256 is stored as source provenance; source-specific conflicts use the existing `equipment_spec_conflict` workflow.

## Stage E — TSETMC market-data source review — 2026-10-03

| Source | Decision | Vida boundary |
|---|---|---|
| Local HAR: `C:\Users\Technical1\Downloads\tsetmc.ir(2).har` | **READ-ONLY REVIEW** | Endpoint/schema discovery only. Full HAR is not copied into repo because it may contain browser/session metadata. |
| `https://cdn.tsetmc.com` public JSON endpoints observed in HAR | **IMPLEMENTED PROVIDER SOURCE** | Public energy-market daily snapshot/instrument data only; no auth bypass, browser automation, investment advice or order execution. |

## Stage F — PVsyst PAN / OND — 2026-10-03

| Source / software | Observed version | Decision | Vida boundary |
|---|---|---|---|
| Local PVsyst executable | 8.1.4.48838 | **INSTALLED SOFTWARE** | Verified at `C:\Program Files\PVsyst8.1.4\PVsyst.exe`; installation does not imply backend native execution. |
| PVsyst PAN files | parser bridge v1 | **IMPLEMENTED INPUT SOURCE** | Supported mapped text fields only; provenance retained; unknown/ambiguous units are not guessed. |
| PVsyst OND files | parser bridge v1 | **IMPLEMENTED INPUT SOURCE** | Supported mapped text fields only; no native PVsyst execution/equivalence claim. |


## Stage G — Plugin package and MCP truth sync — 2026-10-03

| Source / artifact | Observed version / evidence | Decision | Vida boundary |
|---|---|---|---|
| User-supplied final `vida-pvsolar-plugin-1.0.4-websites(4).zip` | v1.0.4; 159 skills; 230 files; SHA-256 `a38375ea2a31ea14f1765e9709e2931bfb9084656f981546ff729494992039a4`; ZIP/JSON validation PASS; `.app.json` contains only Vida's valid `asdk_app_...` mapping | **FINAL PLUGIN SYNC BASELINE** | Internal plugin identity and MCP endpoint preserved. Public web identity is `https://solarsanj.ir`; private provider metadata is intentionally excluded from the public register. Package text alone does not prove live website/API/software access. |
| Current local MCP surface | registry reports 53 MCP tools | **IMPLEMENTED LOCALLY** | 21 frozen legacy + 28 previously added catalog/GIS/site/integration/market/PAN-OND/orchestration tools + 4 bounded Phase H 3D/tracker/bifacial tools; not deployed. |
| Historical plugin truth-sync candidate | v1.0.5; 159 skills; SHA-256 `b7fb0f9fcf7da41aae696f9c4faf85231516692f35b59879eecc972f30111606` | **SUPERSEDED / NOT CURRENT** | Never published or deployed. The user-declared final 1.0.4 websites(4) package is the sole current baseline. |

## Stage H — GitHub / Render operational source — 2026-10-03

| Source | Observed state | Decision | Vida boundary |
|---|---|---|---|
| GitHub `VIDA6/vida-pvsolar` | Render tracks `main`; local hardening branch remains separate | **INSPECTION SOURCE** | No push/merge performed. |
| Render service `vida-pvsolar` | live commit `99ac22e`; auto-deploy on commit; repeated `/health` 200 | **LIVE DEPLOYMENT EVIDENCE** | Inspection only. Current local A-H development tree is not production. |

## Stage I — Supabase / PostgreSQL references — 2026-10-03

| Source | Observed state | Decision | Vida boundary |
|---|---|---|---|
| Connected Supabase account | project list empty | **NO LIVE PROJECT** | No project creation or external DDL. |
| Supabase Data API / RLS documentation | current 2026 guidance requires explicit grants and RLS for exposed data | **ARCHITECTURE REFERENCE** | Migration plan only; SQLite remains active. |
| Supabase 2026 Data API exposure change | automatic new-table exposure is becoming opt-in/enforced platform-wide | **ARCHITECTURE CONSTRAINT** | Future migrations must not depend on implicit public grants. |
