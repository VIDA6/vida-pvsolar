"""Professional engineering governance and lifecycle models.

This module adds deterministic workflow/data controls around the authoritative
engineering core. It intentionally does NOT implement grid, structural, civil,
or OEM protocol solvers. Advanced studies remain external/foundation-only until
validated solvers and test cases exist.
"""
from __future__ import annotations

import math
from datetime import date, datetime
from statistics import NormalDist, median
from typing import Annotated, Literal

import numpy as np
from pydantic import Field, model_validator

from .models import Model, Identifier, NonNegative, Positive, Fraction


AuthorityBasis = Literal[
    'CALCULATED', 'VERIFIED_INPUT', 'MANUFACTURER_DERIVED', 'STANDARD_DERIVED',
    'SIMULATED', 'ESTIMATED', 'ASSUMED', 'EXTERNAL_APPROVAL_REQUIRED', 'NOT_CHECKED'
]
DesignMaturity = Literal['SCREENING', 'CONCEPT', 'PRELIMINARY', 'DETAILED_INPUT_REQUIRED', 'DETAILED', 'NOT_CHECKED']
DataQuality = Literal['VERIFIED', 'ENGINEERING_SOURCE', 'MANUFACTURER_SOURCE', 'MEASURED', 'SIMULATED', 'ESTIMATED', 'ASSUMED', 'UNKNOWN']
Discipline = Literal['PV', 'ELECTRICAL', 'GRID', 'BESS', 'CIVIL', 'STRUCTURAL', 'MECHANICAL', 'SCADA',
                     'FINANCE', 'PROCUREMENT', 'CONSTRUCTION', 'COMMISSIONING', 'O&M', 'CYBERSECURITY',
                     'ENERGY_SYSTEMS', 'GAS', 'THERMAL', 'INDUSTRIAL', 'PLANNING', 'RELIABILITY',
                     'ECONOMICS']
LifecycleStage = Literal['LEAD_OPPORTUNITY', 'PRE_FEASIBILITY', 'FEASIBILITY', 'SITE_ASSESSMENT', 'CONCEPT_DESIGN',
                         'BASIC_ENGINEERING', 'DETAILED_ENGINEERING', 'PROCUREMENT_SUPPORT', 'CONSTRUCTION_SUPPORT',
                         'PRE_COMMISSIONING', 'COMMISSIONING', 'HANDOVER', 'OPERATIONS', 'PERFORMANCE_REVIEW',
                         'REPOWERING_RETROFIT', 'DECOMMISSIONING']
ProjectClass = Literal['RESIDENTIAL_ROOFTOP', 'COMMERCIAL_ROOFTOP', 'INDUSTRIAL_ROOFTOP', 'GROUND_MOUNT',
                       'UTILITY_SCALE', 'CARPORT', 'PV_BESS', 'OFF_GRID', 'HYBRID', 'ZERO_EXPORT',
                       'SELF_CONSUMPTION', 'EXPORT_FIT_PPA']


class AuthorityRecord(Model):
    output_id: Identifier
    description: str
    basis: AuthorityBasis
    source_ids: list[Identifier] = Field(default_factory=list)
    method: str | None = None
    maturity: DesignMaturity = 'NOT_CHECKED'
    review_required: bool = True
    notes: str | None = None

    @model_validator(mode='after')
    def authority_evidence(self):
        evidence_required = {'VERIFIED_INPUT', 'MANUFACTURER_DERIVED', 'STANDARD_DERIVED', 'CALCULATED', 'SIMULATED'}
        if self.basis in evidence_required and not self.source_ids and not self.method:
            raise ValueError('Evidence source or method required for authoritative basis')
        if self.basis == 'ASSUMED' and self.maturity == 'DETAILED':
            raise ValueError('ASSUMED input cannot silently become a DETAILED conclusion')
        return self


class ResponsibilityRecord(Model):
    deliverable_id: Identifier
    discipline: Discipline
    calculation_owner: str | None = None
    input_owner: str | None = None
    review_requirement: str
    external_approval_required: bool = False
    dependencies: list[Identifier] = Field(default_factory=list)


class DesignBasis(Model):
    basis_id: Identifier
    revision: int = Field(ge=1, strict=True)
    state: Literal['DRAFT', 'UNDER_REVIEW', 'APPROVED_FOR_ANALYSIS', 'REVISED'] = 'DRAFT'
    project_classes: list[ProjectClass] = Field(min_length=1)
    lifecycle_stage: LifecycleStage
    design_life_years: Positive | None = None
    objectives: list[str] = Field(default_factory=list)
    site_conditions: dict[str, str | float | bool | None] = Field(default_factory=dict)
    resource_source_ids: list[Identifier] = Field(default_factory=list)
    electrical_architecture: str | None = None
    grid_requirements: list[str] = Field(default_factory=list)
    environmental_basis: dict[str, float | str | None] = Field(default_factory=dict)
    availability_assumptions: list[str] = Field(default_factory=list)
    loss_assumptions: list[str] = Field(default_factory=list)
    reliability_requirements: list[str] = Field(default_factory=list)
    financial_assumptions: list[str] = Field(default_factory=list)
    standard_ids: list[Identifier] = Field(default_factory=list)
    client_requirement_ids: list[Identifier] = Field(default_factory=list)
    manufacturer_constraint_ids: list[Identifier] = Field(default_factory=list)
    evidence_ids: list[Identifier] = Field(default_factory=list)
    approved_at: datetime | None = None

    @model_validator(mode='after')
    def frozen_state(self):
        if self.state == 'APPROVED_FOR_ANALYSIS' and self.approved_at is None:
            raise ValueError('Approved design basis requires approved_at')
        if self.approved_at is not None and self.approved_at.tzinfo is None:
            raise ValueError('approved_at must be timezone-aware')
        return self


def revise_design_basis(basis: DesignBasis, changed_fields: dict, *, evidence_id: Identifier) -> dict:
    if basis.state != 'APPROVED_FOR_ANALYSIS':
        raise ValueError('Impact-controlled revision is only required from APPROVED_FOR_ANALYSIS')
    forbidden = {'basis_id', 'revision', 'state', 'approved_at'}
    if forbidden & set(changed_fields):
        raise ValueError('Identity/state fields are controlled by revision workflow')
    updated = basis.model_copy(update={**changed_fields, 'revision': basis.revision + 1, 'state': 'REVISED', 'approved_at': None})
    return {'previous_revision': basis.revision, 'new_basis': updated.model_dump(mode='json'),
            'change_evidence_id': evidence_id, 'impact_analysis_required': True}


class SiteDataRecord(Model):
    record_id: Identifier
    category: Literal['BOUNDARY', 'COORDINATES', 'ELEVATION', 'SURVEY', 'ROOF_DRAWING', 'STRUCTURAL_DRAWING',
                      'SLD', 'UTILITY_DATA', 'LOAD_PROFILE', 'WEATHER', 'GEOTECHNICAL', 'DRAINAGE', 'ACCESS',
                      'PHOTO', 'EQUIPMENT_DATA', 'OTHER']
    source: str
    source_date: date | None = None
    revision: str | None = None
    quality: DataQuality
    status: Literal['AVAILABLE', 'MISSING', 'SUPERSEDED', 'CONFLICTING']
    limitations: list[str] = Field(default_factory=list)
    evidence_ids: list[Identifier] = Field(default_factory=list)


class MissingInformation(Model):
    item_id: Identifier
    description: str
    discipline: Discipline
    severity: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    affected_outputs: list[Identifier] = Field(default_factory=list)
    owner: str | None = None
    status: Literal['OPEN', 'RESOLVED'] = 'OPEN'


class AssumptionRecord(Model):
    assumption_id: Identifier
    statement: str
    discipline: Discipline
    basis: str
    evidence_ids: list[Identifier] = Field(default_factory=list)
    affected_outputs: list[Identifier] = Field(default_factory=list)
    status: Literal['ACTIVE', 'REPLACED', 'VERIFIED'] = 'ACTIVE'


class EngineeringRisk(Model):
    risk_id: Identifier
    description: str
    discipline: Discipline
    consequence: str
    likelihood: Literal['UNKNOWN', 'LOW', 'MEDIUM', 'HIGH'] = 'UNKNOWN'
    severity: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    mitigation: str | None = None
    evidence_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['OPEN', 'MITIGATED', 'CLOSED'] = 'OPEN'


class HoldPoint(Model):
    hold_id: Identifier
    stage: LifecycleStage
    description: str
    release_criteria: list[str] = Field(min_length=1)
    evidence_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['OPEN', 'RELEASED', 'WAIVED_EXTERNAL_APPROVAL'] = 'OPEN'


ComplianceStatus = Literal['COMPLIANT', 'PARTIALLY_COMPLIANT', 'NON_COMPLIANT', 'NOT_CHECKED', 'NOT_APPLICABLE']


class RequirementRecord(Model):
    requirement_id: Identifier
    source: str
    source_revision: str | None = None
    requirement: str
    discipline: Discipline
    priority: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'] = 'MEDIUM'
    verification_method: str | None = None
    evidence_ids: list[Identifier] = Field(default_factory=list)
    result: str | None = None
    status: ComplianceStatus = 'NOT_CHECKED'
    comments: str | None = None

    @model_validator(mode='after')
    def no_inferred_compliance(self):
        if self.status in {'COMPLIANT', 'PARTIALLY_COMPLIANT', 'NON_COMPLIANT'} and not self.evidence_ids:
            raise ValueError('Compliance conclusion requires evidence')
        return self


def compliance_summary(requirements: list[RequirementRecord]) -> dict:
    counts = {s: 0 for s in ('COMPLIANT', 'PARTIALLY_COMPLIANT', 'NON_COMPLIANT', 'NOT_CHECKED', 'NOT_APPLICABLE')}
    blockers = []
    for req in requirements:
        counts[req.status] += 1
        if req.priority == 'CRITICAL' and req.status in {'NON_COMPLIANT', 'NOT_CHECKED'}:
            blockers.append(req.requirement_id)
    return {'method': 'evidence_required_compliance_matrix_v1', 'counts': counts, 'critical_blockers': blockers,
            'release_blocked': bool(blockers), 'limitations': ['No compliance is inferred from missing evidence.']}


class InterfaceRecord(Model):
    interface_id: Identifier
    system_a: str
    system_b: str
    required_information: str
    owner: str | None = None
    dependency_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['OPEN', 'IN_REVIEW', 'RESOLVED', 'BLOCKED'] = 'OPEN'
    due_stage: LifecycleStage
    critical: bool = False
    evidence_ids: list[Identifier] = Field(default_factory=list)


class TechnicalQuery(Model):
    query_id: Identifier
    question: str
    discipline: Discipline
    originator: str
    affected_component_ids: list[Identifier] = Field(default_factory=list)
    reason: str
    raised_at: datetime
    required_response: str | None = None
    response: str | None = None
    evidence_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['OPEN', 'ANSWERED', 'CLOSED'] = 'OPEN'
    critical: bool = False
    affected_calculation_ids: list[Identifier] = Field(default_factory=list)
    affected_document_ids: list[Identifier] = Field(default_factory=list)


class NCRRecord(Model):
    ncr_id: Identifier
    requirement: str
    observed_condition: str
    location_or_asset: str
    evidence_ids: list[Identifier] = Field(min_length=1)
    severity: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    disposition: Literal['REWORK', 'REPAIR', 'USE_AS_IS_PENDING_APPROVAL', 'REJECT', 'REPLACE'] | None = None
    corrective_action: str | None = None
    verification: str | None = None
    status: Literal['OPEN', 'PENDING_EXTERNAL_APPROVAL', 'CLOSED'] = 'OPEN'

    @model_validator(mode='after')
    def concession_boundary(self):
        if self.disposition == 'USE_AS_IS_PENDING_APPROVAL' and self.status == 'CLOSED':
            raise ValueError('Use-as-is concession cannot be closed without explicit external approval workflow')
        return self


class TechnicalDecision(Model):
    decision_id: Identifier
    problem: str
    alternatives: list[str] = Field(min_length=2)
    constraints: list[str] = Field(default_factory=list)
    selected_alternative: str
    engineering_basis: str
    evidence_ids: list[Identifier] = Field(min_length=1)
    tradeoffs: list[str] = Field(default_factory=list)
    approvals_required: list[str] = Field(default_factory=list)
    affected_systems: list[str] = Field(default_factory=list)
    decided_at: datetime
    revision: int = Field(ge=1, strict=True)

    @model_validator(mode='after')
    def selected_is_option(self):
        if self.selected_alternative not in self.alternatives:
            raise ValueError('Selected alternative must be one of the recorded alternatives')
        return self


class TechnicalDebt(Model):
    debt_id: Identifier
    description: str
    reason: str
    impact: str
    affected_modules: list[str]
    owner: str | None = None
    required_resolution: str
    due_stage: LifecycleStage
    status: Literal['OPEN', 'ACCEPTED_TEMPORARILY', 'RESOLVED'] = 'OPEN'


class ScopeBoundary(Model):
    item_id: Identifier
    description: str
    scope: Literal['OWNER', 'EPC', 'SUPPLIER', 'UTILITY']
    interface_ids: list[Identifier] = Field(default_factory=list)
    evidence_ids: list[Identifier] = Field(default_factory=list)


class InspectionTestItem(Model):
    item_id: Identifier
    phase: Literal['ITP', 'FAT', 'SAT', 'INSTALLATION', 'PRE_COMMISSIONING', 'COMMISSIONING']
    asset_id: Identifier | None = None
    activity: str
    acceptance_criteria: str
    point_type: Literal['HOLD', 'WITNESS', 'REVIEW', 'SURVEILLANCE']
    required_evidence: list[str] = Field(default_factory=list)
    evidence_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['NOT_STARTED', 'PASS', 'WARNING', 'FAIL', 'NOT_APPLICABLE'] = 'NOT_STARTED'
    responsible_party: str | None = None


ProtocolName = Literal['MODBUS_RTU', 'MODBUS_TCP', 'RS485', 'ETHERNET', 'OTHER', 'NONE']


class MonitoringPoint(Model):
    point_id: Identifier
    asset_id: Identifier
    tag: str
    measurement: str
    unit: str
    protocol: ProtocolName
    address_or_register: str | None = None
    sampling_interval_seconds: Positive
    required: bool = True
    quality_status: Literal['GOOD', 'BAD', 'UNCERTAIN', 'NOT_CONNECTED'] = 'NOT_CONNECTED'
    manufacturer_map_evidence_id: Identifier | None = None

    @model_validator(mode='after')
    def register_provenance(self):
        if self.address_or_register and not self.manufacturer_map_evidence_id:
            raise ValueError('Address/register requires manufacturer map evidence; register maps are never invented')
        return self


class SCADAArchitecture(Model):
    architecture_id: Identifier
    asset_chain: list[Literal['METER', 'INVERTER', 'BESS', 'PCS', 'TRANSFORMER_MONITOR', 'WEATHER_STATION',
                              'DATA_LOGGER', 'GATEWAY', 'SCADA', 'HISTORIAN']]
    points: list[MonitoringPoint] = Field(default_factory=list)
    timezone: str
    data_quality_rules: list[str] = Field(default_factory=list)
    live_protocol_driver: Literal[False] = False


class MeterBoundary(Model):
    boundary_id: Identifier
    quantity: Literal['PV_DC', 'INVERTER_AC', 'PLANT_AC', 'GRID_IMPORT', 'GRID_EXPORT', 'LOAD', 'BESS_CHARGE', 'BESS_DISCHARGE']
    meter_id: Identifier | None = None
    source: str
    quality: DataQuality


class MeterHierarchy(Model):
    meters: list[MeterBoundary]
    parent_by_child: dict[Identifier, Identifier] = Field(default_factory=dict)

    @model_validator(mode='after')
    def acyclic(self):
        ids = {m.boundary_id for m in self.meters}
        for child, parent in self.parent_by_child.items():
            if child not in ids or parent not in ids:
                raise ValueError('Meter hierarchy contains unknown boundary')
        for start in ids:
            seen = set()
            node = start
            while node in self.parent_by_child:
                if node in seen:
                    raise ValueError('Meter hierarchy cycle')
                seen.add(node)
                node = self.parent_by_child[node]
        return self


class CybersecurityRequirement(Model):
    requirement_id: Identifier
    domain: Literal['OT_IT_SEGREGATION', 'ROLE_ACCESS', 'CREDENTIALS', 'AUDIT_LOG', 'REMOTE_ACCESS',
                    'NETWORK_ZONE', 'DEVICE_IDENTITY', 'BACKUP', 'PATCHING', 'INCIDENT_RESPONSE']
    requirement: str
    evidence_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['REQUIRED', 'VERIFIED', 'NOT_CHECKED'] = 'REQUIRED'

    @model_validator(mode='after')
    def verification_evidence(self):
        if self.status == 'VERIFIED' and not self.evidence_ids:
            raise ValueError('Verified cybersecurity requirement needs evidence')
        return self


class UncertaintyContributor(Model):
    contributor_id: Identifier
    category: Literal['SOLAR_RESOURCE', 'INTERANNUAL_VARIABILITY', 'TRANSPOSITION', 'TEMPERATURE', 'SOILING',
                      'SHADING', 'MODULE_MODEL', 'INVERTER_MODEL', 'AVAILABILITY', 'ELECTRICAL_LOSSES', 'DEGRADATION', 'OTHER']
    standard_deviation_fraction: NonNegative
    distribution: Literal['NORMAL']
    source: str
    correlation_group: str | None = None


class EnergyUncertaintyBudget(Model):
    expected_energy_kwh: Positive
    contributors: list[UncertaintyContributor] = Field(min_length=1, max_length=50)
    correlation_matrix: list[list[float]] | None = None
    independence_explicitly_justified: bool = False
    exceedance_convention: Literal['ENERGY_EXCEEDED_WITH_PROBABILITY'] = 'ENERGY_EXCEEDED_WITH_PROBABILITY'

    @model_validator(mode='after')
    def correlations(self):
        n = len(self.contributors)
        if self.correlation_matrix is None:
            if not self.independence_explicitly_justified:
                raise ValueError('Either a correlation matrix or explicit independence justification is required')
            return self
        if len(self.correlation_matrix) != n or any(len(row) != n for row in self.correlation_matrix):
            raise ValueError('Correlation matrix must match contributor count')
        matrix = np.array(self.correlation_matrix, dtype=float)
        if not np.allclose(matrix, matrix.T, atol=1e-10):
            raise ValueError('Correlation matrix must be symmetric')
        if not np.allclose(np.diag(matrix), 1.0, atol=1e-10):
            raise ValueError('Correlation diagonal must be 1')
        if np.any(matrix < -1) or np.any(matrix > 1):
            raise ValueError('Correlation coefficients outside [-1,1]')
        if np.linalg.eigvalsh(matrix).min() < -1e-9:
            raise ValueError('Correlation matrix must be positive semidefinite')
        return self


def probabilistic_energy_exceedance(budget: EnergyUncertaintyBudget) -> dict:
    s = np.array([c.standard_deviation_fraction for c in budget.contributors], dtype=float)
    corr = np.eye(len(s)) if budget.correlation_matrix is None else np.array(budget.correlation_matrix, dtype=float)
    variance_fraction = float(s @ corr @ s)
    if variance_fraction < -1e-12:
        raise ValueError('Negative variance from uncertainty model')
    sigma_fraction = math.sqrt(max(0.0, variance_fraction))
    sigma_kwh = budget.expected_energy_kwh * sigma_fraction
    values = {}
    for p in (50, 75, 90):
        value = budget.expected_energy_kwh + NormalDist().inv_cdf(1 - p / 100) * sigma_kwh
        if value < 0:
            raise ValueError('Normal uncertainty model produces negative energy; model is inapplicable')
        values[f'p{p}_energy_kwh'] = value
    return {'method': 'correlated_normal_energy_uncertainty_v1', **values,
            'standard_deviation_fraction': sigma_fraction, 'standard_deviation_kwh': sigma_kwh,
            'exceedance_convention': budget.exceedance_convention,
            'contributors': [c.model_dump() for c in budget.contributors],
            'correlation_treatment': 'IDENTITY_EXPLICIT_INDEPENDENCE' if budget.correlation_matrix is None else 'SUPPLIED_CORRELATION_MATRIX',
            'limitations': ['Normal energy uncertainty model only; distributions and correlations are caller/evidence supplied.',
                            'Not a bankability approval and not a substitute for resource assessment.']}


class ContractPerformanceModel(Model):
    contract_id: Identifier
    guaranteed_energy_kwh: NonNegative | None = None
    guaranteed_pr: Fraction | None = None
    availability_guarantee: Fraction | None = None
    acceptance_thresholds: dict[str, float] = Field(default_factory=dict)
    measurement_period: str
    exclusions: list[str] = Field(default_factory=list)
    correction_methods: list[str] = Field(default_factory=list)
    evidence_id: Identifier


class PerformanceState(Model):
    simulated_energy_kwh: NonNegative | None = None
    expected_energy_kwh: NonNegative | None = None
    contract_guaranteed_energy_kwh: NonNegative | None = None
    measured_energy_kwh: NonNegative | None = None


def performance_state_labels(state: PerformanceState) -> dict:
    return {'SIMULATED_ENERGY': state.simulated_energy_kwh, 'EXPECTED_ENERGY': state.expected_energy_kwh,
            'CONTRACT_GUARANTEE': state.contract_guaranteed_energy_kwh, 'MEASURED_ENERGY': state.measured_energy_kwh}


class ProjectActivity(Model):
    activity_id: Identifier
    wbs_code: str
    name: str
    planned_start: date | None = None
    planned_finish: date | None = None
    actual_start: date | None = None
    actual_finish: date | None = None
    progress_fraction: Fraction = 0.0
    responsibility: str | None = None
    predecessor_ids: list[Identifier] = Field(default_factory=list)
    milestone: bool = False

    @model_validator(mode='after')
    def date_order(self):
        if self.planned_start and self.planned_finish and self.planned_start > self.planned_finish:
            raise ValueError('Planned dates reversed')
        if self.actual_start and self.actual_finish and self.actual_start > self.actual_finish:
            raise ValueError('Actual dates reversed')
        if self.actual_finish and self.progress_fraction != 1:
            raise ValueError('Finished activity must be 100% complete')
        return self


class ProjectControls(Model):
    activities: list[ProjectActivity]

    @model_validator(mode='after')
    def dependencies(self):
        ids = {a.activity_id for a in self.activities}
        if len(ids) != len(self.activities):
            raise ValueError('Duplicate activity ID')
        pred = {a.activity_id: a.predecessor_ids for a in self.activities}
        if any(p not in ids for ps in pred.values() for p in ps):
            raise ValueError('Unknown predecessor')
        visiting, visited = set(), set()
        def visit(node):
            if node in visiting: raise ValueError('Activity dependency cycle')
            if node in visited: return
            visiting.add(node)
            for p in pred[node]: visit(p)
            visiting.remove(node); visited.add(node)
        for node in ids: visit(node)
        return self


def progress_summary(controls: ProjectControls) -> dict:
    if not controls.activities:
        return {'activity_count': 0, 'mean_progress_fraction': 0.0, 'limitations': ['No CPM/critical path engine.']}
    return {'activity_count': len(controls.activities),
            'mean_progress_fraction': math.fsum(a.progress_fraction for a in controls.activities) / len(controls.activities),
            'open_milestones': [a.activity_id for a in controls.activities if a.milestone and a.progress_fraction < 1],
            'limitations': ['Dependency graph and progress only; no CPM/Primavera equivalence claim.']}


class LongLeadItem(Model):
    item_id: Identifier
    description: str
    required_on_site: date
    quoted_lead_time_days: NonNegative
    source: str
    order_date: date | None = None


class LifecycleReplacement(Model):
    year: int = Field(ge=1, strict=True)
    cost: NonNegative
    description: str
    source: str


class LifecycleCostInput(Model):
    currency: str
    project_life_years: int = Field(gt=0, le=100, strict=True)
    discount_rate: NonNegative
    initial_capex: NonNegative
    annual_opex: NonNegative
    opex_escalation_fraction: float = Field(default=0.0, gt=-1)
    replacements: list[LifecycleReplacement] = Field(default_factory=list)
    decommissioning_cost: NonNegative = 0.0
    salvage_value: NonNegative = 0.0
    source: str


def lifecycle_cost(data: LifecycleCostInput) -> dict:
    replacement_by_year = {}
    for item in data.replacements:
        if item.year > data.project_life_years: raise ValueError('Replacement outside project life')
        replacement_by_year[item.year] = replacement_by_year.get(item.year, 0.0) + item.cost
    cash = [-data.initial_capex]
    for year in range(1, data.project_life_years + 1):
        opex = data.annual_opex * ((1 + data.opex_escalation_fraction) ** (year - 1))
        cost = opex + replacement_by_year.get(year, 0.0)
        if year == data.project_life_years:
            cost += data.decommissioning_cost
            cost -= data.salvage_value
        cash.append(-cost)
    discounted_cost = -math.fsum(value / ((1 + data.discount_rate) ** year) for year, value in enumerate(cash))
    return {'method': 'discounted_lifecycle_cost_v1', 'currency': data.currency,
            'undiscounted_tco': -math.fsum(cash), 'discounted_lifecycle_cost': discounted_cost,
            'annual_net_cost_cashflow': cash, 'replacement_cost_total': math.fsum(r.cost for r in data.replacements),
            'decommissioning_cost': data.decommissioning_cost, 'salvage_value': data.salvage_value,
            'limitations': ['All costs, timing, escalation, discount rate and salvage are caller supplied.',
                            'No tax, FX, inflation consistency or market forecast is inferred.']}


class FailureModeRecord(Model):
    failure_mode_id: Identifier
    asset_id: Identifier
    failure_mode: str
    effect: str
    criticality: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    detection: str | None = None
    mitigation: str | None = None
    failure_rate_per_year: NonNegative | None = None
    failure_rate_source: str | None = None

    @model_validator(mode='after')
    def rate_evidence(self):
        if self.failure_rate_per_year is not None and not self.failure_rate_source:
            raise ValueError('Failure rate requires a source')
        return self


class RedundancyRecord(Model):
    asset_group_id: Identifier
    philosophy: str
    required_units: int = Field(ge=1, strict=True)
    installed_units: int = Field(ge=1, strict=True)
    evidence_ids: list[Identifier] = Field(default_factory=list)


class SpareStrategyItem(Model):
    asset_id: Identifier
    criticality: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    lead_time_days: NonNegative | None = None
    redundancy_available: bool | None = None
    recommended_spare_quantity: int = Field(ge=0, strict=True)
    rationale: str
    source: str


class ConfigurationItem(Model):
    item_id: Identifier
    item_type: Literal['EQUIPMENT_MODEL', 'DATASHEET', 'CALCULATION', 'BOM', 'DRAWING', 'REPORT', 'BASELINE', 'MODEL']
    revision: str
    content_hash: str
    status: Literal['CURRENT', 'STALE', 'SUPERSEDED'] = 'CURRENT'


class ConfigurationLink(Model):
    upstream_id: Identifier
    downstream_id: Identifier
    relation: Literal['DEPENDS_ON', 'DERIVED_FROM', 'DOCUMENTS'] = 'DEPENDS_ON'


def configuration_impact(items: list[ConfigurationItem], links: list[ConfigurationLink], changed_ids: list[Identifier]) -> dict:
    ids = {item.item_id for item in items}
    if any(x not in ids for x in changed_ids): raise ValueError('Unknown changed configuration item')
    downstream = {i: [] for i in ids}
    for link in links:
        if link.upstream_id not in ids or link.downstream_id not in ids:
            raise ValueError('Configuration link references unknown item')
        downstream[link.upstream_id].append(link.downstream_id)
    stale, frontier = set(), list(changed_ids)
    while frontier:
        node = frontier.pop()
        for child in downstream[node]:
            if child not in stale and child not in changed_ids:
                stale.add(child); frontier.append(child)
    return {'method': 'configuration_transitive_invalidation_v1', 'changed_ids': changed_ids,
            'stale_downstream_ids': sorted(stale), 'recalculation_required': bool(stale)}


class BaselineRecord(Model):
    baseline_id: Identifier
    type: Literal['DESIGN', 'AS_BUILT', 'COMMISSIONING', 'OPERATIONAL']
    revision: int = Field(ge=1, strict=True)
    effective_at: datetime
    source_item_ids: list[Identifier] = Field(min_length=1)
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def aware(self):
        if self.effective_at.tzinfo is None: raise ValueError('Baseline timestamp must be timezone-aware')
        return self


class DecommissioningItem(Model):
    asset_id: Identifier
    dismantling_cost: NonNegative = 0.0
    transport_cost: NonNegative = 0.0
    recycling_cost: NonNegative = 0.0
    disposal_cost: NonNegative = 0.0
    salvage_value: NonNegative = 0.0
    currency: str
    source: str


class BenchmarkMetric(Model):
    project_id: Identifier
    metric: Literal['KWH_PER_KWP', 'CAPEX_PER_KWDC', 'CAPEX_PER_KWAC', 'OPEX_PER_KW_YEAR',
                    'CABLE_M_PER_MW', 'CONCRETE_M3_PER_MW', 'INVERTER_LOADING', 'PR', 'AVAILABILITY', 'YIELD', 'DOWNTIME']
    value: float
    unit: str
    quality: Literal['VERIFIED', 'MEASURED']
    period: str
    source: str


def portfolio_benchmark(metrics: list[BenchmarkMetric]) -> dict:
    grouped: dict[str, list[BenchmarkMetric]] = {}
    for metric in metrics:
        grouped.setdefault(metric.metric, []).append(metric)
    return {'method': 'registered_project_benchmark_v1',
            'metrics': {name: {'project_count': len(rows), 'median': median([r.value for r in rows]),
                               'min': min(r.value for r in rows), 'max': max(r.value for r in rows),
                               'unit': rows[0].unit, 'project_ids': sorted({r.project_id for r in rows})}
                        for name, rows in sorted(grouped.items())},
            'limitations': ['Only VERIFIED/MEASURED registered project metrics are accepted; no external or synthetic benchmarks.']}


VerificationStatus = Literal['VERIFIED', 'VERIFICATION_WARNING', 'VERIFICATION_FAILED', 'NOT_VERIFIED']


class VerificationRecord(Model):
    verification_id: Identifier
    calculation_id: Identifier
    method: str
    primary_value: float | None = None
    independent_value: float | None = None
    tolerance: NonNegative | None = None
    status: VerificationStatus = 'NOT_VERIFIED'
    evidence_ids: list[Identifier] = Field(default_factory=list)
    critical: bool = False


def independent_numeric_verification(calculation_id: Identifier, primary_value: float, independent_value: float,
                                     tolerance: NonNegative, *, critical: bool = True) -> VerificationRecord:
    error = abs(primary_value - independent_value)
    status: VerificationStatus = 'VERIFIED' if error <= tolerance else 'VERIFICATION_FAILED'
    return VerificationRecord(verification_id=f'verify:{calculation_id}', calculation_id=calculation_id,
                              method='independent_numeric_identity_v1', primary_value=primary_value,
                              independent_value=independent_value, tolerance=tolerance, status=status, critical=critical)


def verify_energy_aggregation(interval_energy_kwh: list[NonNegative], reported_total_kwh: NonNegative,
                              tolerance_kwh: NonNegative = 1e-6) -> VerificationRecord:
    independent = math.fsum(interval_energy_kwh)
    return independent_numeric_verification('annual_energy_aggregation', reported_total_kwh, independent, tolerance_kwh)


def verify_cashflow_identity(cashflows: list[float], reported_net_cashflow: float, tolerance: NonNegative = 1e-6) -> VerificationRecord:
    return independent_numeric_verification('cashflow_identity', reported_net_cashflow, math.fsum(cashflows), tolerance)


ValidationBasis = Literal[
    'ANALYTICAL_GOLDEN',
    'REFERENCE_SOLVER',
    'BENCHMARK_DATASET',
    'PEER_REVIEWED_CASE',
    'MANUFACTURER_DATA',
    'FIELD_DATA',
]


class CalculationValidation(Model):
    calculation_id: Identifier
    discipline: Discipline
    method: str
    implementation: str
    reference: str
    validation_case: str
    expected_result: str
    tolerance: str
    test_id: str
    validation_status: Literal['VALIDATED', 'FAILED', 'NOT_VALIDATED']
    validation_basis: ValidationBasis = 'ANALYTICAL_GOLDEN'
    limitations: list[str] = Field(default_factory=list)
    version: str


class ModelValidationRegistry(Model):
    records: list[CalculationValidation]

    def critical_unvalidated(self, critical_ids: list[Identifier]) -> list[Identifier]:
        by_id = {r.calculation_id: r for r in self.records}
        return [cid for cid in critical_ids if cid not in by_id or by_id[cid].validation_status != 'VALIDATED']


class EnergyReconciliationInput(Model):
    pv_dc_kwh: NonNegative | None = None
    inverter_ac_kwh: NonNegative | None = None
    plant_ac_kwh: NonNegative | None = None
    grid_import_kwh: NonNegative | None = None
    grid_export_kwh: NonNegative | None = None
    load_kwh: NonNegative | None = None
    bess_charge_kwh: NonNegative | None = None
    bess_discharge_kwh: NonNegative | None = None
    source_ids: list[Identifier] = Field(min_length=1)


def reconcile_energy(data: EnergyReconciliationInput) -> dict:
    # AC-bus identity where the needed boundaries are supplied. Missing boundaries stay unknown.
    required = [data.plant_ac_kwh, data.grid_import_kwh, data.grid_export_kwh, data.load_kwh,
                data.bess_charge_kwh, data.bess_discharge_kwh]
    if any(v is None for v in required):
        return {'method': 'meter_boundary_reconciliation_v1', 'status': 'NOT_CHECKED',
                'residual_kwh': None, 'reason': 'Complete AC-bus metering boundaries were not supplied'}
    lhs = data.plant_ac_kwh + data.grid_import_kwh + data.bess_discharge_kwh
    rhs = data.load_kwh + data.grid_export_kwh + data.bess_charge_kwh
    residual = lhs - rhs
    return {'method': 'meter_boundary_reconciliation_v1', 'status': 'CALCULATED', 'residual_kwh': residual,
            'supply_kwh': lhs, 'use_kwh': rhs, 'source_ids': data.source_ids,
            'limitations': ['Boundary reconciliation only; meter accuracy and settlement rules are not inferred.']}


class ReleaseReadinessInput(Model):
    verifications: list[VerificationRecord] = Field(default_factory=list)
    requirements: list[RequirementRecord] = Field(default_factory=list)
    interfaces: list[InterfaceRecord] = Field(default_factory=list)
    queries: list[TechnicalQuery] = Field(default_factory=list)
    ncrs: list[NCRRecord] = Field(default_factory=list)
    hold_points: list[HoldPoint] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)


def release_readiness(data: ReleaseReadinessInput) -> dict:
    blockers = []
    blockers += [f'verification:{x.verification_id}' for x in data.verifications if x.critical and x.status == 'VERIFICATION_FAILED']
    blockers += [f'requirement:{x.requirement_id}' for x in data.requirements if x.priority == 'CRITICAL' and x.status in {'NON_COMPLIANT', 'NOT_CHECKED'}]
    blockers += [f'interface:{x.interface_id}' for x in data.interfaces if x.critical and x.status != 'RESOLVED']
    blockers += [f'rfi:{x.query_id}' for x in data.queries if x.critical and x.status != 'CLOSED']
    blockers += [f'ncr:{x.ncr_id}' for x in data.ncrs if x.severity == 'CRITICAL' and x.status != 'CLOSED']
    blockers += [f'hold:{x.hold_id}' for x in data.hold_points if x.status == 'OPEN']
    blockers += [f'missing:{x.item_id}' for x in data.missing_information if x.severity == 'CRITICAL' and x.status == 'OPEN']
    return {'method': 'professional_release_readiness_v1', 'status': 'BLOCKED' if blockers else 'READY_FOR_REVIEW',
            'blockers': sorted(blockers),
            'limitations': ['READY_FOR_REVIEW is not professional certification, utility approval, IFC release, or bank approval.']}

# ---------------------------------------------------------------------------
# Final professional-maturity workflow controls.
# These add governance/verification behavior only; they do not create physical
# solvers for grid, structural, civil, SCADA protocol driving, or cybersecurity.
# ---------------------------------------------------------------------------


class DeliverableRecord(Model):
    deliverable_id: Identifier
    discipline: Discipline
    title: str
    revision: str
    planned_issue_date: date | None = None
    actual_issue_date: date | None = None
    predecessor_ids: list[Identifier] = Field(default_factory=list)
    owner: str | None = None
    status: Literal['NOT_STARTED', 'IN_PROGRESS', 'UNDER_REVIEW', 'ISSUED', 'SUPERSEDED'] = 'NOT_STARTED'
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def issued_has_evidence(self):
        if self.status == 'ISSUED' and not self.evidence_ids:
            raise ValueError('Issued deliverable requires evidence/reference')
        if self.actual_issue_date and self.status not in {'ISSUED', 'SUPERSEDED'}:
            raise ValueError('actual_issue_date requires ISSUED or SUPERSEDED status')
        return self


class DeliverableSchedule(Model):
    deliverables: list[DeliverableRecord] = Field(default_factory=list)

    @model_validator(mode='after')
    def valid_graph(self):
        ids = {d.deliverable_id for d in self.deliverables}
        if len(ids) != len(self.deliverables):
            raise ValueError('Duplicate deliverable ID')
        graph = {d.deliverable_id: d.predecessor_ids for d in self.deliverables}
        if any(p not in ids for preds in graph.values() for p in preds):
            raise ValueError('Unknown deliverable predecessor')
        visiting, visited = set(), set()
        def visit(node):
            if node in visiting:
                raise ValueError('Deliverable dependency cycle')
            if node in visited:
                return
            visiting.add(node)
            for pred in graph[node]:
                visit(pred)
            visiting.remove(node)
            visited.add(node)
        for node in ids:
            visit(node)
        return self


def deliverable_schedule_summary(schedule: DeliverableSchedule) -> dict:
    overdue = []
    for row in schedule.deliverables:
        if row.planned_issue_date and row.status not in {'ISSUED', 'SUPERSEDED'}:
            overdue.append(row.deliverable_id)
    return {
        'method': 'engineering_deliverable_dependency_schedule_v1',
        'deliverable_count': len(schedule.deliverables),
        'issued_count': sum(d.status in {'ISSUED', 'SUPERSEDED'} for d in schedule.deliverables),
        'open_deliverables': [d.deliverable_id for d in schedule.deliverables if d.status not in {'ISSUED', 'SUPERSEDED'}],
        'dependency_edges': sum(len(d.predecessor_ids) for d in schedule.deliverables),
        'limitations': ['Dependency/issue register only; no CPM/Primavera scheduling engine or automatic date forecast.'],
    }


class QualityControlPlan(Model):
    plan_id: Identifier
    revision: int = Field(ge=1, strict=True)
    items: list[InspectionTestItem] = Field(default_factory=list)
    approved_evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique_items(self):
        ids = [item.item_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate inspection/test item ID')
        return self

    def release_blockers(self) -> list[Identifier]:
        blockers = []
        for item in self.items:
            if item.point_type == 'HOLD' and item.status not in {'PASS', 'NOT_APPLICABLE'}:
                blockers.append(item.item_id)
            if item.status == 'FAIL':
                blockers.append(item.item_id)
            if item.status == 'PASS' and item.required_evidence and not item.evidence_ids:
                blockers.append(item.item_id)
        return sorted(set(blockers))


ConstructionCheck = Literal[
    'MODULE_INSTALLATION', 'STRUCTURE_ALIGNMENT', 'BOLT_TORQUE', 'DC_CABLE', 'AC_CABLE', 'TERMINATION',
    'LABELING', 'FOUNDATION', 'GROUNDING', 'INSULATION_TEST', 'POLARITY_TEST', 'CONTINUITY_TEST', 'PUNCH_ITEM'
]


class ConstructionQARecord(Model):
    record_id: Identifier
    check_type: ConstructionCheck
    asset_or_location: str
    acceptance_criteria: str
    measured_or_observed: str | None = None
    status: Literal['NOT_CHECKED', 'PASS', 'WARNING', 'FAIL'] = 'NOT_CHECKED'
    evidence_ids: list[Identifier] = Field(default_factory=list)
    as_built_item_id: Identifier | None = None
    inspector_role: str | None = None

    @model_validator(mode='after')
    def conclusion_requires_evidence(self):
        if self.status in {'PASS', 'WARNING', 'FAIL'} and not self.evidence_ids:
            raise ValueError('Construction QA conclusion requires evidence')
        return self


BaselineType = Literal['DESIGN', 'AS_BUILT', 'COMMISSIONING', 'OPERATIONAL']


def transition_baseline(current: BaselineRecord, target: BaselineRecord, *, transition_evidence_id: Identifier) -> dict:
    order: dict[BaselineType, BaselineType | None] = {
        'DESIGN': 'AS_BUILT', 'AS_BUILT': 'COMMISSIONING', 'COMMISSIONING': 'OPERATIONAL', 'OPERATIONAL': None
    }
    expected = order[current.type]
    if expected != target.type:
        raise ValueError(f'Invalid baseline transition {current.type} -> {target.type}; expected {expected}')
    if target.effective_at < current.effective_at:
        raise ValueError('Target baseline cannot predate current baseline')
    if target.revision < 1:
        raise ValueError('Target baseline revision invalid')
    return {
        'method': 'controlled_baseline_transition_v1',
        'from_baseline': current.baseline_id,
        'from_type': current.type,
        'to_baseline': target.baseline_id,
        'to_type': target.type,
        'transition_evidence_id': transition_evidence_id,
        'operational_model_is_distinct': target.type == 'OPERATIONAL',
        'limitations': ['Transition records lifecycle state; it does not infer as-built correctness or commissioning acceptance.'],
    }


class ProjectKPIRecord(Model):
    project_id: Identifier
    kpi_id: Identifier
    name: str
    value: float
    unit: str
    period: str
    quality: Literal['MEASURED', 'VERIFIED', 'CALCULATED', 'ESTIMATED']
    source: str
    evidence_ids: list[Identifier] = Field(default_factory=list)
    calculation_method: str | None = None

    @model_validator(mode='after')
    def traceable(self):
        if self.quality in {'MEASURED', 'VERIFIED'} and not self.evidence_ids:
            raise ValueError('Measured/verified KPI requires evidence')
        if self.quality == 'CALCULATED' and not self.calculation_method:
            raise ValueError('Calculated KPI requires calculation_method')
        return self


def kpi_dataset(records: list[ProjectKPIRecord]) -> dict:
    return {
        'method': 'traceable_project_kpi_dataset_v1',
        'records': [r.model_dump(mode='json') for r in records],
        'project_ids': sorted({r.project_id for r in records}),
        'kpi_names': sorted({r.name for r in records}),
        'limitations': ['Data model only; no management score, target, benchmark, or dashboard is inferred.'],
    }


class ModelVersionRecord(Model):
    model_id: Identifier
    version: str
    implementation: str
    schema_version: str
    content_hash: str
    validation_record_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['CURRENT', 'DEPRECATED', 'RETIRED'] = 'CURRENT'


class ModelMigrationRecord(Model):
    migration_id: Identifier
    model_id: Identifier
    from_version: str
    to_version: str
    migration_method: str
    reversible: bool
    validation_evidence_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['PLANNED', 'VALIDATED', 'FAILED'] = 'PLANNED'

    @model_validator(mode='after')
    def validated_requires_evidence(self):
        if self.from_version == self.to_version:
            raise ValueError('Migration requires different source and target versions')
        if self.status == 'VALIDATED' and not self.validation_evidence_ids:
            raise ValueError('Validated migration requires validation evidence')
        return self


class AssetCriticalityRecord(Model):
    asset_id: Identifier
    safety_consequence: Literal['NONE', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'] = 'NONE'
    production_consequence: Literal['NONE', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'] = 'NONE'
    repair_consequence: Literal['NONE', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'] = 'NONE'
    overall_criticality: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    basis: str
    evidence_ids: list[Identifier] = Field(default_factory=list)


class RAMBoundary(Model):
    boundary_id: Identifier
    included_asset_ids: list[Identifier] = Field(min_length=1)
    failure_modes: list[FailureModeRecord] = Field(default_factory=list)
    criticality_records: list[AssetCriticalityRecord] = Field(default_factory=list)
    redundancy_records: list[RedundancyRecord] = Field(default_factory=list)
    spare_strategy: list[SpareStrategyItem] = Field(default_factory=list)

    def readiness(self) -> dict:
        assets = set(self.included_asset_ids)
        unknown_refs = sorted({fm.asset_id for fm in self.failure_modes if fm.asset_id not in assets})
        sourced_rates = [fm.failure_mode_id for fm in self.failure_modes if fm.failure_rate_per_year is not None]
        return {
            'method': 'ram_boundary_register_v1',
            'status': 'NOT_CHECKED' if unknown_refs else 'FOUNDATION_READY',
            'unknown_asset_references': unknown_refs,
            'failure_rate_records_with_sources': sourced_rates,
            'limitations': ['No probabilistic RAM solver, MTBF/MTTR inference, or availability prediction is performed.'],
        }


class SecurityZone(Model):
    zone_id: Identifier
    zone_type: Literal['OT_CONTROL', 'OT_MONITORING', 'DMZ', 'IT', 'VENDOR_REMOTE', 'PUBLIC']
    allowed_peer_zone_ids: list[Identifier] = Field(default_factory=list)
    purpose: str


class AccessRole(Model):
    role_id: Identifier
    permissions: list[str] = Field(default_factory=list)
    credential_policy_id: Identifier
    privileged: bool = False


class OTCybersecurityArchitecture(Model):
    architecture_id: Identifier
    zones: list[SecurityZone] = Field(min_length=1)
    roles: list[AccessRole] = Field(default_factory=list)
    requirements: list[CybersecurityRequirement] = Field(default_factory=list)
    audit_log_required: bool = True
    secrets_embedded: Literal[False] = False

    @model_validator(mode='after')
    def references_and_boundaries(self):
        zone_ids = {z.zone_id for z in self.zones}
        if len(zone_ids) != len(self.zones):
            raise ValueError('Duplicate security zone ID')
        for zone in self.zones:
            unknown = set(zone.allowed_peer_zone_ids) - zone_ids
            if unknown:
                raise ValueError(f'Unknown peer security zone(s): {sorted(unknown)}')
        role_ids = [r.role_id for r in self.roles]
        if len(role_ids) != len(set(role_ids)):
            raise ValueError('Duplicate access role ID')
        return self


class StringVoltageBoundaryInput(Model):
    voc_v: Positive
    voc_temperature_coefficient: float
    coefficient_unit: Literal['percent_per_c', 'volt_per_c']
    reference_temperature_c: float = 25.0
    minimum_cell_temperature_c: float
    maximum_cell_temperature_c: float
    modules_per_string: int = Field(gt=0, strict=True)
    inverter_max_dc_voltage_v: Positive

    @model_validator(mode='after')
    def temps(self):
        if self.minimum_cell_temperature_c > self.maximum_cell_temperature_c:
            raise ValueError('minimum_cell_temperature_c must be <= maximum_cell_temperature_c')
        return self


def verify_string_voltage_boundary(data: StringVoltageBoundaryInput, reported_string_max_voc_v: Positive,
                                   tolerance_v: NonNegative = 1e-6) -> VerificationRecord:
    # Independent boundary arithmetic intentionally does not call pv_electrical.corrected/size_strings.
    def endpoint(temp: float) -> float:
        if data.coefficient_unit == 'percent_per_c':
            return data.voc_v * (1.0 + (data.voc_temperature_coefficient / 100.0) * (temp - data.reference_temperature_c))
        return data.voc_v + data.voc_temperature_coefficient * (temp - data.reference_temperature_c)
    endpoints = [endpoint(data.minimum_cell_temperature_c), endpoint(data.maximum_cell_temperature_c)]
    if any((not math.isfinite(v) or v <= 0) for v in endpoints):
        return VerificationRecord(verification_id='verify:string_max_voc', calculation_id='string_max_voc',
                                  method='independent_endpoint_voltage_boundary_v1', status='VERIFICATION_FAILED', critical=True)
    independent = max(endpoints) * data.modules_per_string
    record = independent_numeric_verification('string_max_voc', reported_string_max_voc_v, independent, tolerance_v)
    if independent > data.inverter_max_dc_voltage_v and record.status == 'VERIFIED':
        # Value identity may verify while the design itself violates the inverter boundary.
        return record.model_copy(update={'status': 'VERIFICATION_WARNING'})
    return record

class EngineeringAuthorityMatrix(Model):
    records: list[AuthorityRecord] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique_outputs(self):
        ids = [r.output_id for r in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate authority output_id')
        return self

    def not_checked_outputs(self) -> list[Identifier]:
        return sorted(r.output_id for r in self.records if r.basis == 'NOT_CHECKED')


class DesignResponsibilityMatrix(Model):
    records: list[ResponsibilityRecord] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique_deliverables(self):
        ids = [r.deliverable_id for r in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate responsibility deliverable_id')
        return self

    def external_approval_deliverables(self) -> list[Identifier]:
        return sorted(r.deliverable_id for r in self.records if r.external_approval_required)


class ContractScopeMatrix(Model):
    records: list[ScopeBoundary] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique_items(self):
        ids = [r.item_id for r in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate contract-scope item_id')
        return self

    def by_scope(self) -> dict[str, list[Identifier]]:
        scopes = {'OWNER': [], 'EPC': [], 'SUPPLIER': [], 'UTILITY': []}
        for row in self.records:
            scopes[row.scope].append(row.item_id)
        return {k: sorted(v) for k, v in scopes.items()}
