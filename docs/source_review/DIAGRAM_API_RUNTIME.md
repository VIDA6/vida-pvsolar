# Diagram API Runtime v1

Date: 2026-10-05

## Scope

Vida now owns a typed engineering diagram model and deterministic renderers.

Primary implementation:

- `app/platform/diagram.py`
- `app/services/diagram.py`

The diagram layer is a projection of existing engineering source models. It is not a second
electrical/project database.

## Canonical model

`Diagram` contains:

- diagram_id;
- type;
- title;
- metadata;
- nodes;
- edges;
- optional groups;
- optional ports.

`DiagramNode` preserves:

- stable node_id;
- typed node class;
- label;
- engineering_reference;
- optional status;
- metadata.

`DiagramEdge` preserves:

- stable edge_id;
- from/to node;
- typed edge class;
- label;
- direction;
- engineering_reference;
- optional ports/metadata.

Duplicate IDs and dangling references are rejected.

Secret-like metadata is rejected through the existing package/evidence safety path.

## Supported diagram types

The canonical type vocabulary includes:

- SLD
- PV_DESIGN_WORKFLOW
- ENERGY_FLOW
- PROJECT_WORKFLOW
- EMS_ARCHITECTURE
- SCADA_ARCHITECTURE
- GENERIC_ENGINEERING_FLOW

Not every type has a dedicated source mapper yet. The common model supports them without claiming an
unimplemented engineering engine.

## GridNetwork to SLD

`diagram_from_grid_network()` maps the existing solver-neutral GridNetwork.

Rendered source assets:

- GridBus -> BUS node
- GridExternalGrid -> GRID_SOURCE node
- GridLine -> LINE edge
- GridTransformer2W -> TRANSFORMER node with HV/LV connections
- GridLoad -> LOAD node
- GridGenerator -> GENERATOR node
- GridStorage -> BESS node

The mapper does not invent:

- breaker;
- switch;
- meter;
- inverter;
- PV array;
- protection device.

GridGenerator remains GENERATOR because the GridNetwork source model does not identify PV/inverter
technology.

## Project workflow

`project_workflow_diagram()` supports the canonical sequence:

CRM -> Technical Intake -> Data Sufficiency -> Study Orchestrator -> Engineering Engines -> Review ->
Proposal -> Project -> Commissioning -> Support.

Only explicitly supplied stage references are rendered.

Missing stages are not manufactured.

## SCADA architecture

`diagram_from_scada_architecture()` maps the existing SCADAArchitecture.asset_chain.

It is visualization only.

The source contract explicitly has `live_protocol_driver=False`, therefore the diagram does not
claim live Modbus/RS485/Ethernet operation or control.

Monitoring points are not converted into extra devices unless represented in the asset chain.

## Deterministic output

Two backend renderers are implemented:

- canonical JSON;
- Mermaid flowchart text.

JSON sorts nodes/edges/groups/ports by stable IDs before canonical serialization.

Mermaid uses deterministic hashed renderer IDs so arbitrary engineering identifiers do not become
unsafe Mermaid identifiers.

Stable edge IDs are derived from source identity and connection role.

Equivalent source models with reordered input lists produce identical JSON and Mermaid output.

## Source-of-truth rule

Engineering values belong to source engineering models.

Diagram metadata may mirror values for display, but every mapped node/edge preserves an
`engineering_reference`.

The diagram layer does not create a parallel equipment/network datastore.

## Outputs not implemented

The current runtime does not claim:

- SVG rendering;
- Graphviz DOT;
- draw.io XML;
- browser editor;
- live SCADA controls;
- protection design;
- inferred breakers/meters/switches.

## Public exposure

Phase 16 exposes the implemented diagram runtime through authenticated public surfaces:

- REST: `POST /v1/diagrams/generate`
- MCP: `diagram_generate`

Both surfaces use the canonical `DiagramGenerateRequest` contract and the same deterministic backend
renderers.

This public exposure does not change the engineering boundary: SVG/DOT/draw.io, live SCADA control,
protection design and inferred devices remain unimplemented.

## Tests

Primary golden validation:

- `tests/test_diagram_api.py`

Tests cover:

- deterministic JSON;
- deterministic Mermaid;
- stable node/edge identities;
- duplicate-node rejection;
- dangling-edge rejection;
- source-reference preservation;
- no invented SLD devices;
- GridNetwork SLD mapping;
- project-workflow mapping;
- SCADA architecture mapping;
- secret-like metadata rejection.
