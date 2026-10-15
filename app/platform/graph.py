"""Lightweight request-local lineage graph. DEPENDS_ON points from result to input."""
from typing import Literal

from pydantic import Field, model_validator

from .models import Model, Identifier

NodeType = Literal['PROJECT', 'SITE', 'STUDY', 'RESOURCE_DATASET', 'ROOF', 'LAND_AREA', 'ARRAY', 'MODULE',
                   'STRING', 'MPPT', 'INVERTER', 'CABLE', 'TRANSFORMER', 'GRID', 'BESS', 'BATTERY',
                   'BMS', 'PCS', 'LOAD', 'SIMULATION', 'FINANCIAL_MODEL', 'SCENARIO', 'QA_CHECK',
                   'ASSUMPTION', 'SOURCE', 'CALCULATION', 'REPORT', 'DESIGN_REVISION', 'ASSET',
                   'DOCUMENT', 'DRAWING', 'EVIDENCE', 'COMMISSIONING', 'PROPOSAL', 'QUOTE',
                   'ASSET_REGISTRY', 'REQUIREMENT', 'REQUIREMENT_TRACEABILITY', 'INPUT', 'RESULT', 'TEST', 'TOPOLOGY', 'CAD_DOCUMENT', 'DIGITAL_TWIN', 'VISUAL_ASSET', 'VISUAL_ANNOTATION']
EdgeType = Literal['CONTAINS', 'USES', 'CONNECTED_TO', 'SUPPLIED_BY', 'DERIVED_FROM', 'DEPENDS_ON',
                   'VALIDATED_BY', 'CONSTRAINED_BY', 'ASSUMES', 'SOURCED_FROM', 'INVALIDATES',
                   'GENERATED_BY', 'COMPARED_WITH']


class Node(Model):
    node_id: Identifier
    type: NodeType
    revision: int = Field(ge=1, strict=True)
    input_hash: str | None = None
    stale: bool = False


class Edge(Model):
    source: Identifier
    target: Identifier
    relation: EdgeType


class KnowledgeGraph(Model):
    nodes: list[Node] = Field(max_length=10000)
    edges: list[Edge] = Field(max_length=30000)

    @model_validator(mode='after')
    def valid(self):
        ids = [n.node_id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate graph node IDs')
        if any(e.source not in ids or e.target not in ids for e in self.edges):
            raise ValueError('Dangling graph edge')
        dependencies = {node: [] for node in ids}
        for edge in self.edges:
            if edge.relation == 'DEPENDS_ON': dependencies[edge.source].append(edge.target)
        # Kahn traversal avoids recursion depth limits for large dependency chains.
        degrees = {node: len(deps) for node, deps in dependencies.items()}
        reverse = {node: [] for node in ids}
        for node, deps in dependencies.items():
            for dep in deps: reverse[dep].append(node)
        ready = [node for node, degree in degrees.items() if degree == 0]
        visited = 0
        while ready:
            node = ready.pop()
            visited += 1
            for nxt in reverse[node]:
                degrees[nxt] -= 1
                if degrees[nxt] == 0: ready.append(nxt)
        if visited != len(ids): raise ValueError('Calculation dependency cycle')
        return self

    def impact(self, changed_ids: list[str]) -> dict:
        ids = {n.node_id for n in self.nodes}
        if not set(changed_ids) <= ids: raise ValueError('Unknown changed node')
        reverse = {node: set() for node in ids}
        for edge in self.edges:
            if edge.relation == 'DEPENDS_ON': reverse[edge.target].add(edge.source)
        direct = set().union(*(reverse[node] for node in changed_ids)) if changed_ids else set()
        affected, pending = set(direct), list(direct)
        while pending:
            for downstream in reverse[pending.pop()]:
                if downstream not in affected:
                    affected.add(downstream)
                    pending.append(downstream)
        new = self.model_copy(deep=True)
        for node in new.nodes:
            if node.node_id in affected or node.node_id in changed_ids: node.stale = True
        return {'changed_inputs': sorted(set(changed_ids)), 'direct_dependencies': sorted(direct),
                'transitive_dependencies': sorted(affected - direct), 'stale_results': sorted(affected),
                'required_recalculation': sorted(affected), 'graph': new.model_dump(),
                'recalculation_policy': 'Full workflow recomputation; incremental result reuse is not implemented'}

    def trace(self, result_id: str) -> list[str]:
        if result_id not in {n.node_id for n in self.nodes}: raise ValueError('Unknown result node')
        links = {}
        for edge in self.edges:
            if edge.relation in {'DEPENDS_ON', 'SOURCED_FROM', 'DERIVED_FROM', 'ASSUMES'}:
                links.setdefault(edge.source, []).append(edge.target)
        found, pending = set(), [result_id]
        while pending:
            node = pending.pop()
            if node not in found:
                found.add(node)
                pending.extend(links.get(node, []))
        return sorted(found)
