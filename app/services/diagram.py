"""Deterministic source-linked engineering diagram builders/renderers."""
from __future__ import annotations

import hashlib

from ..platform.diagram import Diagram, DiagramEdge, DiagramMetadata, DiagramNode
from ..platform.evidence import canonical_json
from ..platform.grid import GridNetwork
from ..platform.foundations import Topology
from ..platform.professional import SCADAArchitecture


def _edge_id(*parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:20]
    return f"edge.{digest}"


def _ref(kind: str, identifier: str) -> str:
    return f"{kind}:{identifier}"


def diagram_from_grid_network(network: GridNetwork) -> Diagram:
    nodes: list[DiagramNode] = []
    edges: list[DiagramEdge] = []

    for bus in sorted(network.buses, key=lambda x: x.bus_id):
        nodes.append(DiagramNode(
            node_id=f"bus.{bus.bus_id}",
            type="BUS",
            label=bus.bus_id,
            engineering_reference=_ref("GridBus", bus.bus_id),
            status="IN_SERVICE",
            metadata={"nominal_voltage_kv": bus.nominal_voltage_kv, "zone": bus.zone},
        ))

    for item in sorted(network.external_grids, key=lambda x: x.external_grid_id):
        nid = f"grid.{item.external_grid_id}"
        nodes.append(DiagramNode(
            node_id=nid,
            type="GRID_SOURCE",
            label=item.external_grid_id,
            engineering_reference=_ref("GridExternalGrid", item.external_grid_id),
            metadata={"voltage_pu": item.voltage_pu, "angle_deg": item.angle_deg},
        ))
        edges.append(DiagramEdge(
            edge_id=_edge_id("external_grid", item.external_grid_id, item.bus_id),
            from_node=nid,
            to_node=f"bus.{item.bus_id}",
            type="ELECTRICAL_CONNECTION",
            direction="BIDIRECTIONAL",
            engineering_reference=_ref("GridExternalGrid", item.external_grid_id),
        ))

    for line in sorted(network.lines, key=lambda x: x.line_id):
        edges.append(DiagramEdge(
            edge_id=_edge_id("line", line.line_id),
            from_node=f"bus.{line.from_bus}",
            to_node=f"bus.{line.to_bus}",
            type="LINE",
            label=line.line_id,
            direction="BIDIRECTIONAL",
            engineering_reference=_ref("GridLine", line.line_id),
            metadata={
                "length_km": line.length_km,
                "max_current_ka": line.max_current_ka,
                "in_service": line.in_service,
            },
        ))

    for trafo in sorted(network.transformers, key=lambda x: x.transformer_id):
        nid = f"transformer.{trafo.transformer_id}"
        nodes.append(DiagramNode(
            node_id=nid,
            type="TRANSFORMER",
            label=trafo.transformer_id,
            engineering_reference=_ref("GridTransformer2W", trafo.transformer_id),
            status="IN_SERVICE" if trafo.in_service else "OUT_OF_SERVICE",
            metadata={
                "rated_power_mva": trafo.rated_power_mva,
                "hv_voltage_kv": trafo.hv_voltage_kv,
                "lv_voltage_kv": trafo.lv_voltage_kv,
            },
        ))
        for side, bus_id in (("HV", trafo.hv_bus), ("LV", trafo.lv_bus)):
            edges.append(DiagramEdge(
                edge_id=_edge_id("transformer", trafo.transformer_id, side),
                from_node=f"bus.{bus_id}" if side == "HV" else nid,
                to_node=nid if side == "HV" else f"bus.{bus_id}",
                type="ELECTRICAL_CONNECTION",
                label=side,
                direction="BIDIRECTIONAL",
                engineering_reference=_ref("GridTransformer2W", trafo.transformer_id),
            ))

    for load in sorted(network.loads, key=lambda x: x.load_id):
        nid = f"load.{load.load_id}"
        nodes.append(DiagramNode(
            node_id=nid,
            type="LOAD",
            label=load.load_id,
            engineering_reference=_ref("GridLoad", load.load_id),
            metadata={"p_mw": load.p_mw, "q_mvar": load.q_mvar},
        ))
        edges.append(DiagramEdge(
            edge_id=_edge_id("load", load.load_id, load.bus_id),
            from_node=f"bus.{load.bus_id}",
            to_node=nid,
            type="ENERGY_FLOW",
            direction="FORWARD",
            engineering_reference=_ref("GridLoad", load.load_id),
        ))

    for generator in sorted(network.generators, key=lambda x: x.generator_id):
        nid = f"generator.{generator.generator_id}"
        nodes.append(DiagramNode(
            node_id=nid,
            type="GENERATOR",
            label=generator.generator_id,
            engineering_reference=_ref("GridGenerator", generator.generator_id),
            metadata={"p_mw": generator.p_mw, "q_mvar": generator.q_mvar, "kind": generator.kind},
        ))
        edges.append(DiagramEdge(
            edge_id=_edge_id("generator", generator.generator_id, generator.bus_id),
            from_node=nid,
            to_node=f"bus.{generator.bus_id}",
            type="ENERGY_FLOW",
            direction="FORWARD",
            engineering_reference=_ref("GridGenerator", generator.generator_id),
        ))

    for storage in sorted(network.storage, key=lambda x: x.storage_id):
        nid = f"bess.{storage.storage_id}"
        nodes.append(DiagramNode(
            node_id=nid,
            type="BESS",
            label=storage.storage_id,
            engineering_reference=_ref("GridStorage", storage.storage_id),
            metadata={
                "p_mw": storage.p_mw,
                "energy_capacity_mwh": storage.energy_capacity_mwh,
                "soc_fraction": storage.soc_fraction,
                "power_sign_convention": storage.power_sign_convention,
            },
        ))
        edges.append(DiagramEdge(
            edge_id=_edge_id("storage", storage.storage_id, storage.bus_id),
            from_node=nid,
            to_node=f"bus.{storage.bus_id}",
            type="ENERGY_FLOW",
            direction="BIDIRECTIONAL",
            engineering_reference=_ref("GridStorage", storage.storage_id),
        ))

    return Diagram(
        diagram_id=f"diagram.sld.{network.network_id}",
        type="SLD",
        title=f"SLD — {network.network_id}",
        metadata=DiagramMetadata(
            source_type="GridNetwork",
            source_reference=_ref("GridNetwork", network.network_id),
            limitations=[
                "Logical SLD only; no protection devices, meters or switches are added unless present in the source model.",
                "GridGenerator is rendered as GENERATOR without guessing inverter/PV technology.",
            ],
        ),
        nodes=nodes,
        edges=edges,
    )


_SCADA_NODE_TYPES = {
    "METER": "METER",
    "INVERTER": "INVERTER",
    "BESS": "BESS",
    "PCS": "INVERTER",
    "TRANSFORMER_MONITOR": "SENSOR",
    "WEATHER_STATION": "WEATHER_STATION",
    "DATA_LOGGER": "DATA_LOGGER",
    "GATEWAY": "GATEWAY",
    "SCADA": "SCADA",
    "HISTORIAN": "HISTORIAN",
}


def diagram_from_scada_architecture(architecture: SCADAArchitecture) -> Diagram:
    nodes: list[DiagramNode] = []
    edges: list[DiagramEdge] = []
    previous: str | None = None
    for index, asset in enumerate(architecture.asset_chain):
        nid = f"scada.{index:04d}.{asset.lower()}"
        nodes.append(DiagramNode(
            node_id=nid,
            type=_SCADA_NODE_TYPES[asset],
            label=asset.replace("_", " ").title(),
            engineering_reference=f"SCADAArchitecture:{architecture.architecture_id}:asset_chain:{index}",
            status="ARCHITECTURE_ONLY",
            metadata={"chain_index": index},
        ))
        if previous is not None:
            edges.append(DiagramEdge(
                edge_id=_edge_id("scada", architecture.architecture_id, str(index - 1), str(index)),
                from_node=previous,
                to_node=nid,
                type="DATA_FLOW",
                direction="FORWARD",
                engineering_reference=f"SCADAArchitecture:{architecture.architecture_id}:asset_chain",
            ))
        previous = nid

    return Diagram(
        diagram_id=f"diagram.scada.{architecture.architecture_id}",
        type="SCADA_ARCHITECTURE",
        title=f"SCADA Architecture — {architecture.architecture_id}",
        metadata=DiagramMetadata(
            source_type="SCADAArchitecture",
            source_reference=f"SCADAArchitecture:{architecture.architecture_id}",
            limitations=[
                "Architecture visualization only.",
                "SCADAArchitecture.live_protocol_driver is false; no live protocol/control claim is implied.",
                "Monitoring points are not converted into extra devices unless represented in asset_chain.",
            ],
        ),
        nodes=nodes,
        edges=edges,
    )


_PROJECT_STAGE_TYPES = {
    "CRM": "CRM",
    "TECHNICAL_INTAKE": "TECHNICAL_INTAKE",
    "DATA_SUFFICIENCY": "DATA_SUFFICIENCY",
    "STUDY_ORCHESTRATOR": "STUDY_ORCHESTRATOR",
    "ENGINEERING_ENGINES": "ENGINEERING_ENGINE",
    "REVIEW": "REVIEW",
    "PROPOSAL": "PROPOSAL",
    "PROJECT": "PROJECT",
    "COMMISSIONING": "COMMISSIONING",
    "SUPPORT": "SUPPORT",
}
_PROJECT_STAGE_ORDER = tuple(_PROJECT_STAGE_TYPES)


def project_workflow_diagram(workflow_id: str, stage_references: dict[str, str]) -> Diagram:
    unknown = set(stage_references) - set(_PROJECT_STAGE_TYPES)
    if unknown:
        raise ValueError(f"Unknown project workflow stage: {sorted(unknown)[0]}")
    if not stage_references:
        raise ValueError("At least one project workflow stage reference is required")

    included = [stage for stage in _PROJECT_STAGE_ORDER if stage in stage_references]
    nodes = [
        DiagramNode(
            node_id=f"workflow.{stage.lower()}",
            type=_PROJECT_STAGE_TYPES[stage],
            label=stage.replace("_", " ").title(),
            engineering_reference=stage_references[stage],
        )
        for stage in included
    ]
    edges = [
        DiagramEdge(
            edge_id=_edge_id("workflow", workflow_id, left, right),
            from_node=f"workflow.{left.lower()}",
            to_node=f"workflow.{right.lower()}",
            type="WORKFLOW",
            direction="FORWARD",
            engineering_reference=f"workflow:{workflow_id}:{left}->{right}",
        )
        for left, right in zip(included, included[1:])
    ]
    return Diagram(
        diagram_id=f"diagram.workflow.{workflow_id}",
        type="PROJECT_WORKFLOW",
        title=f"Project Workflow — {workflow_id}",
        metadata=DiagramMetadata(
            source_type="PROJECT_WORKFLOW_REFERENCES",
            source_reference=f"workflow:{workflow_id}",
            limitations=[
                "Only explicitly supplied stage references are rendered.",
                "Missing workflow stages are not manufactured.",
            ],
        ),
        nodes=nodes,
        edges=edges,
    )


def diagram_json(diagram: Diagram) -> str:
    data = diagram.model_dump(mode="json")
    data["nodes"] = sorted(data["nodes"], key=lambda item: item["node_id"])
    data["edges"] = sorted(data["edges"], key=lambda item: item["edge_id"])
    data["groups"] = sorted(data["groups"], key=lambda item: item["group_id"])
    data["ports"] = sorted(data["ports"], key=lambda item: item["port_id"])
    return canonical_json(data)


def _mermaid_node_id(node_id: str) -> str:
    return "n" + hashlib.sha256(node_id.encode("utf-8")).hexdigest()[:16]


def _mermaid_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", " ")
        .replace("\r", " ")
        .replace(chr(96), "'")
    )


def diagram_mermaid(diagram: Diagram) -> str:
    lines = ["flowchart LR"]
    for node in sorted(diagram.nodes, key=lambda item: item.node_id):
        lines.append(f'    {_mermaid_node_id(node.node_id)}["{_mermaid_text(node.label)}"]')

    for edge in sorted(diagram.edges, key=lambda item: item.edge_id):
        left = _mermaid_node_id(edge.from_node)
        right = _mermaid_node_id(edge.to_node)
        if edge.direction == "REVERSE":
            left, right = right, left
            connector = "-->"
        elif edge.direction == "BIDIRECTIONAL":
            connector = "<-->"
        elif edge.direction == "UNDIRECTED":
            connector = "---"
        else:
            connector = "-->"
        if edge.label:
            lines.append(f'    {left} {connector}|"{_mermaid_text(edge.label)}"| {right}')
        else:
            lines.append(f"    {left} {connector} {right}")
    return "\n".join(lines) + "\n"


_TOPOLOGY_NODE_TYPES = {
    "MODULE": "PV_ARRAY",
    "STRING": "GENERIC",
    "MPPT": "GENERIC",
    "INVERTER": "INVERTER",
    "COMBINER": "GENERIC",
    "LV_BOARD": "BUS",
    "TRANSFORMER": "TRANSFORMER",
    "MV_BOARD": "BUS",
    "GRID": "GRID_SOURCE",
    "BATTERY": "BESS",
    "BMS": "GENERIC",
    "PCS": "INVERTER",
    "CABLE": "GENERIC",
    "LOAD": "LOAD",
    "METER": "METER",
    "BUS": "BUS",
}


def diagram_from_topology(
    topology: Topology,
    *,
    diagram_id: str,
    source_reference: str,
    title: str,
) -> Diagram:
    """Render only components/connections already present in canonical Topology."""
    nodes = []
    for component in sorted(topology.components, key=lambda item: item.instance_id):
        metadata = {
            "source_kind": component.kind,
            "quantity": component.quantity,
            "catalog_id": component.catalog_id,
            "catalog_revision": component.catalog_revision,
            "voltage_v": component.voltage_v,
            "power_kw": component.power_kw,
            "length_m": component.length_m,
        }
        metadata = {key: value for key, value in metadata.items() if value is not None}
        nodes.append(
            DiagramNode(
                node_id=f"topology.{component.instance_id}",
                type=_TOPOLOGY_NODE_TYPES[component.kind],
                label=component.instance_id,
                engineering_reference=_ref("TopologyComponent", component.instance_id),
                metadata=metadata,
            )
        )

    edges = []
    for index, connection in enumerate(
        sorted(
            topology.connections,
            key=lambda item: (item.from_id, item.to_id, item.circuit),
        ),
        start=1,
    ):
        edges.append(
            DiagramEdge(
                edge_id=_edge_id(
                    "topology",
                    connection.from_id,
                    connection.to_id,
                    connection.circuit,
                    str(index),
                ),
                from_node=f"topology.{connection.from_id}",
                to_node=f"topology.{connection.to_id}",
                type="ELECTRICAL_CONNECTION",
                label=connection.circuit,
                direction="FORWARD",
                engineering_reference=(
                    f"TopologyConnection:{connection.from_id}->{connection.to_id}:"
                    f"{connection.circuit}"
                ),
                metadata={"circuit": connection.circuit},
            )
        )

    return Diagram(
        diagram_id=diagram_id,
        type="SLD",
        title=title,
        metadata=DiagramMetadata(
            source_type="Topology",
            source_reference=source_reference,
            limitations=[
                "Logical topology diagram only.",
                "Only components and connections present in the canonical Topology are rendered.",
                "No breaker, switch, meter, protection device, cable route or grid asset is invented.",
                "Aggregate MODULE components are visualized as PV_ARRAY nodes while preserving source_kind=MODULE.",
            ],
        ),
        nodes=nodes,
        edges=edges,
    )
