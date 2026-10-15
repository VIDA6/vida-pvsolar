from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.platform.diagram import (
    Diagram,
    DiagramEdge,
    DiagramMetadata,
    DiagramNode,
)
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridGenerator,
    GridLine,
    GridLoad,
    GridNetwork,
    GridStorage,
)
from app.platform.professional import SCADAArchitecture
from app.services.diagram import (
    diagram_from_grid_network,
    diagram_from_scada_architecture,
    diagram_json,
    diagram_mermaid,
    project_workflow_diagram,
)


def _network(reverse_order: bool = False) -> GridNetwork:
    buses = [
        GridBus(bus_id="mv", nominal_voltage_kv=20),
        GridBus(bus_id="lv", nominal_voltage_kv=0.4),
    ]
    loads = [GridLoad(load_id="load.1", bus_id="lv", p_mw=0.08)]
    generators = [
        GridGenerator(
            generator_id="gen.1",
            bus_id="lv",
            p_mw=0.05,
            kind="STATIC_GENERATOR",
        )
    ]
    storage = [
        GridStorage(
            storage_id="storage.1",
            bus_id="lv",
            p_mw=0.01,
            energy_capacity_mwh=0.1,
            soc_fraction=0.5,
        )
    ]
    if reverse_order:
        buses = list(reversed(buses))
        loads = list(reversed(loads))
        generators = list(reversed(generators))
        storage = list(reversed(storage))
    return GridNetwork(
        network_id="grid.demo",
        buses=buses,
        lines=[
            GridLine(
                line_id="line.1",
                from_bus="mv",
                to_bus="lv",
                length_km=0.2,
                r_ohm_per_km=0.2,
                x_ohm_per_km=0.08,
                max_current_ka=0.3,
            )
        ],
        loads=loads,
        generators=generators,
        storage=storage,
        external_grids=[
            GridExternalGrid(external_grid_id="utility", bus_id="mv")
        ],
        source="synthetic golden fixture",
    )


def test_diagram_model_rejects_duplicate_and_dangling_nodes():
    metadata = DiagramMetadata(
        source_type="fixture",
        source_reference="fixture:1",
    )
    node = DiagramNode(
        node_id="n.1",
        type="BUS",
        label="Bus",
        engineering_reference="bus:1",
    )
    with pytest.raises(ValidationError, match="Duplicate diagram node IDs"):
        Diagram(
            diagram_id="diagram.bad.dup",
            type="GENERIC_ENGINEERING_FLOW",
            title="bad",
            metadata=metadata,
            nodes=[node, node],
        )

    with pytest.raises(ValidationError, match="Dangling diagram edge"):
        Diagram(
            diagram_id="diagram.bad.edge",
            type="GENERIC_ENGINEERING_FLOW",
            title="bad",
            metadata=metadata,
            nodes=[node],
            edges=[
                DiagramEdge(
                    edge_id="e.1",
                    from_node="n.1",
                    to_node="n.missing",
                    type="GENERIC",
                    engineering_reference="edge:1",
                )
            ],
        )


def test_grid_network_sld_is_source_linked_and_does_not_invent_devices():
    diagram = diagram_from_grid_network(_network())
    assert diagram.type == "SLD"

    node_types = {node.type for node in diagram.nodes}
    assert {"BUS", "GRID_SOURCE", "LOAD", "GENERATOR", "BESS"} <= node_types
    assert not {"BREAKER", "SWITCH", "METER", "INVERTER", "PV_ARRAY"} & node_types

    by_id = {node.node_id: node for node in diagram.nodes}
    assert by_id["generator.gen.1"].engineering_reference == "GridGenerator:gen.1"
    assert by_id["bess.storage.1"].engineering_reference == "GridStorage:storage.1"

    line_edges = [edge for edge in diagram.edges if edge.type == "LINE"]
    assert len(line_edges) == 1
    assert line_edges[0].engineering_reference == "GridLine:line.1"
    assert line_edges[0].label == "line.1"

    assert any("no protection devices" in text for text in diagram.metadata.limitations)


def test_grid_sld_output_and_ids_are_deterministic_under_input_reordering():
    first = diagram_from_grid_network(_network(False))
    second = diagram_from_grid_network(_network(True))

    assert diagram_json(first) == diagram_json(second)
    assert diagram_mermaid(first) == diagram_mermaid(second)
    assert [edge.edge_id for edge in sorted(first.edges, key=lambda x: x.edge_id)] == [
        edge.edge_id for edge in sorted(second.edges, key=lambda x: x.edge_id)
    ]


def test_json_and_mermaid_serialization_are_stable_and_parseable():
    diagram = diagram_from_grid_network(_network())
    encoded = diagram_json(diagram)
    parsed = json.loads(encoded)
    assert parsed["diagram_id"] == "diagram.sld.grid.demo"
    assert parsed["metadata"]["source_reference"] == "GridNetwork:grid.demo"

    mermaid = diagram_mermaid(diagram)
    assert mermaid.startswith("flowchart LR\n")
    assert "line.1" in mermaid
    assert mermaid == diagram_mermaid(diagram)


def test_project_workflow_uses_only_explicit_stage_references():
    refs = {
        "CRM": "crm:deal.1",
        "TECHNICAL_INTAKE": "intake:1",
        "DATA_SUFFICIENCY": "sufficiency:1",
        "STUDY_ORCHESTRATOR": "study:1",
        "ENGINEERING_ENGINES": "engines:run.1",
        "REVIEW": "review:1",
        "PROPOSAL": "proposal:1",
        "PROJECT": "project:1",
        "COMMISSIONING": "commissioning:1",
        "SUPPORT": "support:1",
    }
    diagram = project_workflow_diagram("wf.1", refs)
    assert diagram.type == "PROJECT_WORKFLOW"
    assert len(diagram.nodes) == len(refs)
    assert len(diagram.edges) == len(refs) - 1
    assert {node.engineering_reference for node in diagram.nodes} == set(refs.values())
    assert diagram.nodes[0].node_id == "workflow.crm"
    assert diagram.nodes[-1].node_id == "workflow.support"

    partial = project_workflow_diagram(
        "wf.partial",
        {"CRM": "crm:2", "PROJECT": "project:2"},
    )
    assert [node.node_id for node in partial.nodes] == [
        "workflow.crm",
        "workflow.project",
    ]
    assert not any(node.type == "PROPOSAL" for node in partial.nodes)


def test_scada_diagram_visualizes_architecture_without_live_driver_claim():
    architecture = SCADAArchitecture(
        architecture_id="scada.1",
        asset_chain=["METER", "INVERTER", "DATA_LOGGER", "GATEWAY", "SCADA", "HISTORIAN"],
        timezone="Asia/Tehran",
    )
    diagram = diagram_from_scada_architecture(architecture)
    assert diagram.type == "SCADA_ARCHITECTURE"
    assert [node.type for node in diagram.nodes] == [
        "METER",
        "INVERTER",
        "DATA_LOGGER",
        "GATEWAY",
        "SCADA",
        "HISTORIAN",
    ]
    assert all(node.status == "ARCHITECTURE_ONLY" for node in diagram.nodes)
    assert any("no live protocol/control claim" in item.lower() for item in diagram.metadata.limitations)


def test_secret_like_metadata_is_rejected_by_diagram_contract():
    with pytest.raises(ValidationError, match="Credential fields are forbidden"):
        DiagramNode(
            node_id="n.secret",
            type="GENERIC",
            label="Secret",
            engineering_reference="fixture:secret",
            metadata={"api_key": "do-not-store"},
        )
