# Reference / Inspiration Register

REFERENCE means source/test/golden/design evidence only. No donor runtime path or wholesale code copy is approved.

| Source | Final class | Decision / purpose |
|---|---|---|
| simbench | **REFERENCE** | External/golden validation fixtures for the future grid-study adapter; do not copy database wholesale into Vida Core without dataset-license handling. |
| pvlib-python | **REFERENCE** | Reference and golden-test source only for existing app/platform/pvlib_physics.py and app/services/tracker_bifacial.py. |
| solarfactors | **REFERENCE** | Reference benchmark only unless a future explicit higher-fidelity 2D row model is approved. |
| self-shadowing-analysis | **REFERENCE** | Reference-only for edge-case ideas and possible 2D golden examples. |
| REopt.jl | **REFERENCE** | Reference/golden model for future microgrid_ems and battery_degradation design decisions. |
| reV | **REFERENCE** | Reference for future batch/resource-scale workflows and SAM comparison only. |
| reVX | **REFERENCE** | Reference only for future hybrid-statistics or transmission-cost study modules. |
| SAM | **REFERENCE** | External validation and interoperability reference for SAM/PySAM adapters and datasheet/model mapping. |
| ssc | **REFERENCE** | Reference/golden source only until legal/packaging review; future external SSC/PySAM adapter if explicitly approved. |
| htmldialog-examples | **REFERENCE** | SketchUp HtmlDialog patterns only; future UI bridge, not backend solver. |
| plugin-samples-main | **REFERENCE** | Composite copied bundle with mixed origins/licenses; never absorb wholesale. |
| pvsyst_tools | **REFERENCE** | Vida already has PAN/OND parsing. No standalone repository license was found in the local snapshot; use only as parser/fixture research. |
| ruby-api-docs | **REFERENCE** | Documentation/terms reference; no standalone repo license observed. |
| ruby-api-stubs | **REFERENCE** | MIT developer stubs; useful for IDE/static work only, not runtime implementation. |
| sketchup-ai-skill | **REFERENCE** | Community guidance/checklists, not authoritative runtime code. |
| sketchup-ruby-api-tutorials | **REFERENCE** | MIT extension tutorials; patterns only. |
| topo-tessellate | **REFERENCE** | Terrain/OSM preprocessing concepts only; GPL-3.0 makes Core copying inappropriate and assumptions are 3D-print oriented. |
