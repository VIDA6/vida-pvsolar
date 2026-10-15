"""Vida-owned source-linked engineering diagram contracts."""
from __future__ import annotations

from typing import Any, Annotated, Literal

from pydantic import Field, model_validator

from .evidence import safe_tree
from .models import Identifier, Model


DiagramType = Literal[
    "SLD",
    "PV_DESIGN_WORKFLOW",
    "ENERGY_FLOW",
    "PROJECT_WORKFLOW",
    "EMS_ARCHITECTURE",
    "SCADA_ARCHITECTURE",
    "GENERIC_ENGINEERING_FLOW",
]

DiagramNodeType = Literal[
    "GRID_SOURCE",
    "BUS",
    "TRANSFORMER",
    "INVERTER",
    "PV_ARRAY",
    "BESS",
    "LOAD",
    "GENERATOR",
    "BREAKER",
    "SWITCH",
    "METER",
    "SENSOR",
    "WEATHER_STATION",
    "DATA_LOGGER",
    "GATEWAY",
    "SCADA",
    "HISTORIAN",
    "CLOUD_BACKEND",
    "CRM",
    "TECHNICAL_INTAKE",
    "DATA_SUFFICIENCY",
    "STUDY_ORCHESTRATOR",
    "ENGINEERING_ENGINE",
    "REVIEW",
    "PROPOSAL",
    "PROJECT",
    "COMMISSIONING",
    "SUPPORT",
    "GENERIC",
]

DiagramEdgeType = Literal[
    "LINE",
    "CABLE",
    "ELECTRICAL_CONNECTION",
    "ENERGY_FLOW",
    "WORKFLOW",
    "DATA_FLOW",
    "CONTROL_SIGNAL",
    "GENERIC",
]

DiagramDirection = Literal["FORWARD", "REVERSE", "BIDIRECTIONAL", "UNDIRECTED"]


class DiagramMetadata(Model):
    source_type: Annotated[str, Field(min_length=1, max_length=128)]
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    source_revision: str | int | None = None
    generated_by: Literal["VIDA_DIAGRAM_V1"] = "VIDA_DIAGRAM_V1"
    limitations: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def safe(self):
        safe_tree(self.model_dump(mode="python"))
        return self


class DiagramPort(Model):
    port_id: Identifier
    node_id: Identifier
    label: str | None = Field(default=None, max_length=256)
    kind: Annotated[str, Field(min_length=1, max_length=128)]
    engineering_reference: str | None = Field(default=None, max_length=1024)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def safe(self):
        safe_tree(self.metadata)
        return self


class DiagramNode(Model):
    node_id: Identifier
    type: DiagramNodeType
    label: Annotated[str, Field(min_length=1, max_length=256)]
    engineering_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    status: Annotated[str | None, Field(max_length=128)] = None
    group_id: Identifier | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def safe(self):
        safe_tree(self.metadata)
        return self


class DiagramEdge(Model):
    edge_id: Identifier
    from_node: Identifier
    to_node: Identifier
    type: DiagramEdgeType
    label: str | None = Field(default=None, max_length=256)
    direction: DiagramDirection = "FORWARD"
    engineering_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    from_port_id: Identifier | None = None
    to_port_id: Identifier | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def safe(self):
        if self.from_node == self.to_node:
            raise ValueError("Diagram edge cannot connect a node to itself")
        safe_tree(self.metadata)
        return self


class DiagramGroup(Model):
    group_id: Identifier
    label: Annotated[str, Field(min_length=1, max_length=256)]
    engineering_reference: str | None = Field(default=None, max_length=1024)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def safe(self):
        safe_tree(self.metadata)
        return self


class Diagram(Model):
    schema_version: Literal["1.0"] = "1.0"
    diagram_id: Identifier
    type: DiagramType
    title: Annotated[str, Field(min_length=1, max_length=256)]
    metadata: DiagramMetadata
    nodes: list[DiagramNode] = Field(default_factory=list, max_length=100000)
    edges: list[DiagramEdge] = Field(default_factory=list, max_length=200000)
    groups: list[DiagramGroup] = Field(default_factory=list, max_length=10000)
    ports: list[DiagramPort] = Field(default_factory=list, max_length=200000)

    @model_validator(mode="after")
    def integrity(self):
        node_ids = [node.node_id for node in self.nodes]
        edge_ids = [edge.edge_id for edge in self.edges]
        group_ids = [group.group_id for group in self.groups]
        port_ids = [port.port_id for port in self.ports]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("Duplicate diagram node IDs")
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("Duplicate diagram edge IDs")
        if len(group_ids) != len(set(group_ids)):
            raise ValueError("Duplicate diagram group IDs")
        if len(port_ids) != len(set(port_ids)):
            raise ValueError("Duplicate diagram port IDs")

        known_nodes = set(node_ids)
        known_groups = set(group_ids)
        known_ports = {port.port_id: port for port in self.ports}
        if any(edge.from_node not in known_nodes or edge.to_node not in known_nodes for edge in self.edges):
            raise ValueError("Dangling diagram edge")
        if any(node.group_id is not None and node.group_id not in known_groups for node in self.nodes):
            raise ValueError("Diagram node references unknown group")
        if any(port.node_id not in known_nodes for port in self.ports):
            raise ValueError("Diagram port references unknown node")
        for edge in self.edges:
            if edge.from_port_id is not None:
                port = known_ports.get(edge.from_port_id)
                if port is None or port.node_id != edge.from_node:
                    raise ValueError("Diagram edge from_port_id does not belong to from_node")
            if edge.to_port_id is not None:
                port = known_ports.get(edge.to_port_id)
                if port is None or port.node_id != edge.to_node:
                    raise ValueError("Diagram edge to_port_id does not belong to to_node")
        return self
