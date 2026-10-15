"""Canonical package and exports. Renderers copy core results; they calculate nothing."""
import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import Field, model_validator

from .. import __version__
from .models import Model, Identifier, Evidence
from .foundations import Topology
from .graph import KnowledgeGraph
from .evidence import canonical_json, input_hash, safe_tree

UNVERIFIED_DOMAINS = ['structural_approval', 'geotechnical_approval', 'grid_approval',
                      'protection_coordination', 'short_circuit_approval', 'harmonics_approval',
                      'grounding_approval', 'lightning_protection_approval', 'construction_approval',
                      'manufacturer_approval', 'code_compliance', 'bank_approval']


class EngineeringPackage(Model):
    schema_version: Literal['1.0'] = '1.0'
    project_id: Identifier
    revision: int = Field(ge=1, strict=True)
    software_version: str
    calculation_version: str = '1.0'
    generated_at: datetime
    input_hash: str
    normalized_inputs: dict[str, Any]
    status: Literal['SUCCESS', 'PARTIAL', 'BLOCKED']
    sections: dict[str, Any]
    calculation_register: list[dict]
    evidence: list[Evidence]
    graph: KnowledgeGraph
    topology: Topology
    qa: list[dict]
    blockers: list[dict]
    limitations: list[str]
    construction_ready: Literal[False] = False

    @model_validator(mode='after')
    def safe(self):
        safe_tree(self.model_dump(mode='json'))
        if any(node.stale for node in self.graph.nodes): raise ValueError('Stale results cannot be exported as a current engineering package')
        return self

    def to_json(self) -> str:
        # Revalidate a potentially mutated caller-owned object before serialization.
        self.safe()
        return canonical_json(self)

    @classmethod
    def from_json(cls, text: str):
        if len(text.encode('utf-8')) > 16 * 1024 * 1024: raise ValueError('Package exceeds 16 MiB')
        def no_duplicates(pairs):
            out = {}
            for key, value in pairs:
                if key in out: raise ValueError('Duplicate JSON field')
                out[key] = value
            return out
        value = json.loads(text, object_pairs_hook=no_duplicates)
        return cls.model_validate(value)


def bom(topology: Topology) -> list[dict]:
    groups = {}
    for component in topology.components:
        if component.kind in {'STRING', 'MPPT', 'BUS', 'GRID', 'LOAD'}: continue
        key = (component.kind, component.catalog_id, component.catalog_revision)
        groups[key] = groups.get(key, 0) + component.quantity
    return [{'kind': key[0], 'catalog_id': key[1], 'catalog_revision': key[2], 'quantity': count, 'unit': 'each'}
            for key, count in sorted(groups.items(), key=lambda item: str(item[0]))]


def boq(topology: Topology) -> list[dict]:
    return [{'instance_id': c.instance_id, 'quantity': c.length_m * c.quantity, 'unit': 'm'}
            for c in topology.components if c.kind == 'CABLE' and c.length_m is not None]


def traceable_boq(topology: Topology) -> list[dict]:
    """Project explicit installed/purchasable topology items with stable instance identity.

    This is additive to the legacy cable-only boq() projection. Logical-only
    topology constructs are intentionally excluded, and no missing quantity,
    length, model, cost or procurement data is inferred.
    """
    logical_only = {'STRING', 'MPPT', 'BUS', 'GRID', 'LOAD'}
    rows: list[dict] = []
    for component in topology.components:
        if component.kind in logical_only:
            continue
        if component.kind == 'CABLE':
            if component.length_m is None:
                continue
            rows.append(
                {
                    'instance_id': component.instance_id,
                    'kind': component.kind,
                    'quantity': component.length_m * component.quantity,
                    'unit': 'm',
                }
            )
            continue
        rows.append(
            {
                'instance_id': component.instance_id,
                'kind': component.kind,
                'quantity': component.quantity,
                'unit': 'each',
            }
        )
    return sorted(rows, key=lambda row: row['instance_id'])


def tabular_csv(rows: list[dict]) -> str:
    if len(rows) > 10000: raise ValueError('CSV row limit exceeded')
    fields = sorted({key for row in rows for key in row})
    if len(fields) > 100: raise ValueError('CSV column limit exceeded')
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    def cell(value):
        if isinstance(value, (dict, list)): value = canonical_json(value)
        if isinstance(value, str) and (value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n'))):
            return "'" + value
        return value
    for row in rows: writer.writerow({key: cell(value) for key, value in row.items()})
    return output.getvalue()


def assemble(requirements, selected, candidates, rejected, graph, calculations, blockers) -> EngineeringPackage:
    topology = Topology.model_validate(selected['topology']) if selected else Topology(components=[], connections=[])
    qa = selected['qa'] if selected else [{'category': d, 'status': 'NOT_CHECKED'} for d in UNVERIFIED_DOMAINS]
    sections = {'02_design_basis': {'project_type': requirements.project_type, 'intent': requirements.intent},
                '03_assumptions': requirements.assumptions,
                '25_candidate_comparison': [{'candidate_id': c['candidate_id'], 'metrics': c['metrics'],
                                              'status': c['constraint_status']} for c in candidates],
                '27_qa_validation': qa, '29_not_checked_domains': [c['category'] for c in qa if c['status'] == 'NOT_CHECKED']}
    if selected:
        sections['01_executive_summary'] = selected['metrics']
        sections['07_module_selection'] = selected['module']
        sections['08_inverter_selection'] = selected['inverter']
        sections['09_string_design'] = selected['string_schedule']
        sections['10_mppt_assignment'] = selected['strings_per_mppt']
        sections['30_bom'] = bom(topology)
        if boq(topology): sections['31_boq'] = boq(topology)
        if selected.get('layout'): sections['06_geometry_layout'] = selected['layout']
        if selected.get('solar_physics'):
            physics = selected['solar_physics']
            sections['04_solar_resource'] = {k: physics.get(k) for k in ('method', 'method_version', 'source', 'poa_irradiation_kwh_m2', 'warnings', 'assumptions', 'limitations')}
            sections['13_loss_analysis'] = physics.get('losses')
            sections['14_pv_physics'] = {k: physics.get(k) for k in ('array_dc_kwp', 'gross_ac_energy_kwh', 'annual_energy_kwh', 'specific_yield_kwh_per_kwp', 'performance_ratio', 'capacity_factor')}
        if selected.get('yield'): sections['18_yield'] = selected['yield']['result']
        if selected.get('finance'): sections['21_financial_analysis'] = selected['finance']['result']
        if selected.get('simulation'):
            sections['15_hourly_simulation'] = selected['simulation']
            sections['16_energy_flow'] = {'monthly': selected['simulation']['monthly'], 'annual': selected['simulation']['annual']}
            sections['19_reliability'] = selected['simulation']['reliability']
            if selected['simulation'].get('resilience') is not None:
                sections['20_resilience'] = selected['simulation']['resilience']
    if blockers: sections['28_blockers'] = blockers
    # No empty fake sections.
    sections = {key: value for key, value in sections.items() if value is not None and value != [] and value != {}}
    limitations = ['LOCAL release candidate; preliminary engineering data, no professional or construction approval.',
                   'Unsupported physical studies remain NOT_CHECKED.',
                   'One inverter per candidate and one AC-coupled storage bank; PV may be supplied as net AC or generated by the documented local screening physics chain.',
                   'No manufacturer specifications, tariffs, standards compliance or uncertainty values are invented.',
                   'Credential-shaped fields are rejected; callers must not put secrets in free-text evidence.']
    if selected:
        for domain in ('electrical', 'solar_physics', 'yield', 'finance', 'simulation'):
            limitations.extend(selected.get(domain, {}).get('limitations', []) if selected.get(domain) else [])
    return EngineeringPackage(project_id=requirements.project_id, revision=requirements.revision,
                              software_version=__version__, generated_at=datetime.now(timezone.utc),
                              input_hash=input_hash(requirements),
                              normalized_inputs=requirements.model_dump(mode='json'),
                              status='BLOCKED' if not candidates else 'PARTIAL' if blockers or not selected or any(c['status'] == 'NOT_CHECKED' for c in qa) else 'SUCCESS',
                              sections=sections, calculation_register=calculations, evidence=requirements.evidence,
                              graph=graph, topology=topology, qa=qa, blockers=blockers,
                              limitations=list(dict.fromkeys(limitations)))
