"""Typed extension contracts. These models do not run unsupported physical studies."""
from datetime import datetime
from typing import Literal, Protocol

from pydantic import Field, model_validator

from .models import Model, Identifier, Positive, NonNegative, Fraction


class WeatherRecord(Model):
    timestamp: datetime
    ghi_w_m2: NonNegative | None = None
    dni_w_m2: NonNegative | None = None
    dhi_w_m2: NonNegative | None = None
    ambient_temperature_c: float | None = None
    wind_speed_m_s: NonNegative | None = None


class ResourceDataset(Model):
    dataset_id: Identifier
    kind: Literal['TMY', 'MEASURED', 'USER_SUPPLIED', 'PROVIDER']
    source: str
    retrieved_at: datetime | None = None
    latitude_deg: float = Field(ge=-90, le=90)
    longitude_deg: float = Field(ge=-180, le=180)
    elevation_m: float | None = None
    timezone: str
    interval_minutes: int = Field(gt=0, le=1440, strict=True)
    records: list[WeatherRecord] = Field(min_length=1, max_length=100000)

    @model_validator(mode='after')
    def aware(self):
        if any(r.timestamp.tzinfo is None for r in self.records): raise ValueError('Weather timestamps must be timezone-aware')
        return self


class Obstacle(Model):
    obstacle_id: Identifier
    footprint_geojson: dict
    crs: str
    height_m: NonNegative
    base_elevation_m: float = Field(default=0.0, allow_inf_nan=False)
    source: str


class Scene(Model):
    scene_id: Identifier
    obstacles: list[Obstacle] = Field(default_factory=list)
    horizon_azimuth_deg: list[float] | None = None
    horizon_elevation_deg: list[float] | None = None
    terrain_source: str | None = None
    albedo: Fraction | None = None
    gcr: Fraction | None = None
    tracker_axis_azimuth_deg: float | None = None
    tracker_axis_tilt_deg: float | None = None

    @model_validator(mode='after')
    def horizon(self):
        if (self.horizon_azimuth_deg is None) != (self.horizon_elevation_deg is None): raise ValueError('Both horizon angle arrays required')
        if self.horizon_azimuth_deg is not None and len(self.horizon_azimuth_deg) != len(self.horizon_elevation_deg): raise ValueError('Horizon arrays must align')
        return self


class TransformerSpec(Model):
    component_id: Identifier
    revision: int = Field(ge=1, strict=True)
    rated_power_kva: Positive | None = None
    primary_voltage_v: Positive | None = None
    secondary_voltage_v: Positive | None = None
    no_load_loss_w: NonNegative | None = None
    rated_load_loss_w: NonNegative | None = None
    impedance_fraction: Fraction | None = None
    evidence_ids: list[Identifier]


class TopologyComponent(Model):
    instance_id: Identifier
    kind: Literal['MODULE', 'STRING', 'MPPT', 'INVERTER', 'COMBINER', 'LV_BOARD', 'TRANSFORMER',
                  'MV_BOARD', 'GRID', 'BATTERY', 'BMS', 'PCS', 'CABLE', 'LOAD', 'METER', 'BUS']
    catalog_id: Identifier | None = None
    catalog_revision: int | None = Field(default=None, ge=1, strict=True)
    quantity: int = Field(ge=1, le=100000, strict=True)
    voltage_v: Positive | None = None
    power_kw: NonNegative | None = None
    length_m: NonNegative | None = None


class Connection(Model):
    from_id: Identifier
    to_id: Identifier
    circuit: Literal['DC', 'LV_AC', 'MV_AC']


class Topology(Model):
    components: list[TopologyComponent] = Field(max_length=10000)
    connections: list[Connection] = Field(max_length=20000)

    @model_validator(mode='after')
    def references(self):
        ids = {c.instance_id for c in self.components}
        if len(ids) != len(self.components): raise ValueError('Duplicate topology instance')
        if any(c.from_id not in ids or c.to_id not in ids for c in self.connections): raise ValueError('Dangling topology connection')
        return self


class StandardReference(Model):
    identifier: str
    edition: str
    jurisdiction: str
    clause: str | None = None
    applicability: str
    source: str
    effective_date: str | None = None


class StudyRequest(Model):
    study_id: Identifier
    domain: Literal['POWER_FLOW', 'VOLTAGE_RISE', 'SHORT_CIRCUIT', 'PROTECTION', 'HARMONICS', 'REACTIVE_POWER',
                    'POWER_FACTOR', 'GRID_CODE_COMPLIANCE', 'EARTHING', 'LIGHTNING_SPD',
                    'STRUCTURAL', 'GEOTECHNICAL', 'GRID_APPROVAL']
    topology: Topology | None = None
    standards: list[StandardReference] = Field(default_factory=list)
    evidence_ids: list[Identifier] = Field(default_factory=list)


class StudyResult(Model):
    study_id: Identifier
    status: Literal['NOT_CHECKED'] = 'NOT_CHECKED'
    reason: str
    solver_reference: str | None = None


class StudyAdapter(Protocol):
    def evaluate(self, request: StudyRequest) -> StudyResult: ...


class StructuralInput(Model):
    module_weight_kg: NonNegative | None = None
    mounting_weight_kg: NonNegative | None = None
    roof_area_m2: Positive | None = None
    roof_allowable_load_pa: Positive | None = None
    wind_pressure_pa: NonNegative | None = None
    snow_pressure_pa: NonNegative | None = None
    mounting_geometry_reference: str | None = None
    evidence_ids: list[Identifier] = Field(default_factory=list)


class ProtectionDevice(Model):
    device_id: Identifier
    rated_current_a: Positive | None = None
    breaking_capacity_a: Positive | None = None
    trip_curve_reference: str | None = None
    settings_evidence_id: Identifier | None = None


class Warranty(Model):
    component_id: Identifier
    years: Positive | None = None
    cycle_limit: NonNegative | None = None
    throughput_limit_kwh: NonNegative | None = None
    conditions: list[str] = Field(default_factory=list)
    evidence_id: Identifier


class FlexibleLoad(Model):
    load_id: Identifier
    kind: Literal['EV', 'SHIFTABLE', 'DEMAND_RESPONSE', 'GENERATOR']
    required_energy_kwh: NonNegative | None = None
    max_power_kw: NonNegative | None = None
    earliest_start: datetime | None = None
    latest_end: datetime | None = None
    source: str


class Financing(Model):
    currency: str
    debt_amount: NonNegative
    equity_amount: NonNegative
    interest_fraction: NonNegative
    repayment_years: int = Field(gt=0)
    grace_years: int = Field(ge=0)
    fees: NonNegative


class CurrencyAssumption(Model):
    from_currency: str
    to_currency: str
    rate: Positive
    effective_at: datetime
    source: str
    scenario_id: Identifier


class TaxPolicy(Model):
    jurisdiction: str
    effective_date: str
    method_reference: str
    source: str


class ProcurementQuote(Model):
    vendor: str
    catalog_id: Identifier
    revision: int = Field(ge=1)
    price: NonNegative
    currency: str
    valid_until: datetime
    lead_time_days: NonNegative | None = None
    technical_deviations: list[str] = Field(default_factory=list)
    source: str


class CommissioningCheck(Model):
    check_id: Identifier
    component_id: Identifier
    status: Literal['PASS', 'WARNING', 'FAIL', 'NOT_CHECKED']
    evidence_ids: list[Identifier]
    measured_at: datetime | None = None
    notes: str | None = None


class PerformanceGuarantee(Model):
    guarantee_id: Identifier
    metric: str
    contracted_value: float
    unit: str
    contract_evidence_id: Identifier
    measured_evidence_ids: list[Identifier] = Field(default_factory=list)
    acceptance_status: Literal['NOT_CHECKED'] = 'NOT_CHECKED'


class FailureMode(Model):
    mode_id: Identifier
    component_id: Identifier
    cause: str | None = None
    effect: str
    detection: str | None = None
    mitigation: str | None = None
    severity_description: str | None = None
    failure_rate_per_year: NonNegative | None = None
    source: str


class TwinModel(Model):
    project_id: Identifier
    maturity: Literal['MODEL_ONLY', 'CONNECTED', 'CALIBRATED', 'VALIDATED']
    calibration_period: tuple[datetime, datetime] | None = None
    validation_period: tuple[datetime, datetime] | None = None
    raw_evidence_ids: list[Identifier]
    model_version: str

    @model_validator(mode='after')
    def periods(self):
        if self.maturity in {'CALIBRATED', 'VALIDATED'} and self.calibration_period is None: raise ValueError('Calibration period required')
        if self.maturity == 'VALIDATED' and self.validation_period is None: raise ValueError('Separate validation period required')
        for period in (self.calibration_period, self.validation_period):
            if period and (any(t.tzinfo is None for t in period) or period[0] >= period[1]): raise ValueError('Valid aware period required')
        if self.calibration_period and self.validation_period:
            if max(self.calibration_period[0], self.validation_period[0]) < min(self.calibration_period[1], self.validation_period[1]):
                raise ValueError('Calibration and validation periods overlap')
        return self


class MLModelRecord(Model):
    model_id: Identifier
    version: str
    features: list[str]
    training_data_reference: str
    evaluation_metrics: dict[str, float]
    applicability: str


class Experiment(Model):
    experiment_id: Identifier
    scenario_ids: list[Identifier]
    variable_ranges: dict[str, tuple[float, float]]
    method: str
    software_version: str
    seed: int | None = None


class InteroperabilityMetric(Model):
    metric: str
    value: float
    unit: str
    period: str
    system_boundary: str
    tool: Literal['VIDA', 'PVSYST', 'SAM', 'HOMER']
    tool_version: str
    source: str


class Job(Model):
    job_id: Identifier
    method: str
    input_hash: str
    state: Literal['PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED']
    result_reference: str | None = None


class Renderer(Protocol):
    def render(self, package_json: str, language: Literal['en', 'fa'], rtl: bool) -> bytes: ...


class CalendarAdapter(Protocol):
    def to_gregorian_iso(self, local_date: str) -> str: ...


class ProviderAdapter(Protocol):
    async def fetch(self, dataset_reference: str) -> ResourceDataset: ...


class QualityDimensions(Model):
    input_completeness_fraction: Fraction | None = None
    source_quality: Literal['VERIFIED', 'UNVERIFIED', 'CONFLICTING', 'UNKNOWN']
    data_coverage_fraction: Fraction | None = None
    model_applicability: Literal['APPLICABLE', 'OUTSIDE_SCOPE', 'NOT_CHECKED']
    validation_status: Literal['VALIDATED', 'NOT_CHECKED']
    uncertainty_available: bool | None = None
    not_checked_count: int = Field(ge=0)
    # No confidence percentage or automatic evidence-level score.


class BankabilityReview(Model):
    project_id: Identifier
    energy_calculation_reference: str | None = None
    uncertainty_calculation_reference: str | None = None
    technology_evidence_ids: list[Identifier] = Field(default_factory=list)
    financial_assumption_ids: list[Identifier] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    quality: QualityDimensions
    bank_approval: Literal['NOT_CHECKED'] = 'NOT_CHECKED'


class FinancialBasis(Model):
    rate_basis: Literal['NOMINAL', 'REAL']
    discount_rate: NonNegative
    inflation_fraction: float | None = Field(default=None, gt=-1)
    currency: str
    source: str


class Scenario(Model):
    scenario_id: Identifier
    base_revision_id: Identifier
    changed_input_references: list[str]
    method: str
    seed: int | None = None


class FleetAsset(Model):
    project_id: Identifier
    revision_id: Identifier
    metric: str
    value: float
    unit: str
    period: str
    source: str


class MaintenanceEvidence(Model):
    component_id: Identifier
    anomaly_evidence_ids: list[Identifier]
    maintenance_evidence_ids: list[Identifier]
    criticality_description: str
    recommendation: str | None = None
    source: str
