# Electrical Golden E-G7 / E-G9

Date: 2026-10-06
Status: TESTS_WRITTEN / TARGETED_REGRESSION_PENDING

## E-G7 SLD determinism

Existing canonical Diagram API is reused.

Golden assertions:
- same canonical GridNetwork content with reordered input lists produces identical canonical JSON;
- identical Mermaid;
- identical SVG;
- identical sorted semantic node IDs;
- identical sorted semantic edge IDs;
- SVG includes stable data-node-id attributes;
- SVG is script-free;
- SLD does not invent breakers, switches, meters, inverters or PV arrays when the GridNetwork does not contain those semantic device types.

No second SLD model is introduced.

## E-G9 DXF export

Existing canonical CAD + ezdxf runtime is reused.

Golden assertions:
- stable entity IDs survive real DXF export/import;
- engineering reference IDs survive Vida XDATA round-trip;
- logical layers are preserved;
- $INSUNITS is explicitly metres for the golden fixture;
- external references remain unresolved because no XREF resolver is implemented;
- native DWG remains unsupported;
- AutoCAD Desktop remains host-required;
- no corporate CAD compliance / approval / IFC claim is manufactured;
- SVG preview remains script-free and preserves entity/layer IDs.

Runtime:
- ezdxf==1.4.4
- R2018 DXF

## Promotion boundary

No new REST/MCP surface.
No new runtime dependency.
No capability-registry change required for E-G7/E-G9 because Diagram/CAD/DXF capabilities are already registered at their validated maturity.

Required gate:
0 failed / 0 errors.
