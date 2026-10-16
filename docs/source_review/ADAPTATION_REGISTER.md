# Adaptation Register

ADAPT means a bounded adapter/worker or selectively re-derived model with provenance and independent validation. Existing valid Vida implementations remain canonical.

| Source | Final class | Decision / purpose |
|---|---|---|
| bifacial_radiance | **ADAPT** | Optional external validation adapter/harness around app/services/shading_3d.py and app/services/tracker_bifacial.py; not a replacement core. |
| pandapower | **ADAPT** | Future isolated app/adapters/pandapower.py plus typed app/platform/grid_studies.py/service boundary; preferably separate solver environment/worker. |
| BLAST-Lite | **ADAPT** | Future app/platform/battery_degradation.py contract with either selected re-derived equations or an isolated BLAST worker; never silently replace existing dispatch. |
| PVDegradationTools | **ADAPT** | Reference/adapter material for future app/platform/pv_degradation.py and advanced_weather_loss_models; select only bounded models with provenance. |
| PyPSA | **ADAPT** | Future isolated optimization worker/adaptor behind typed microgrid EMS/study contracts. |
| PVMismatch | **ADAPT** | Future bounded app/platform/electrical_mismatch.py or isolated adapter, preserving current loss-boundary semantics. |
| solar-north | **ADAPT** | Small MIT SketchUp north-angle/orientation adapter candidate for a future explicit SketchUp bridge. |
