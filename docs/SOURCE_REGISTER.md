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
