"""Typed electricity-bill and consumption-intelligence contracts."""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .document_intelligence import (
    BoundingBox, DocumentExtraction, DocumentMetadata, ExtractionMethod,
)
from .models import Identifier, Model

BillVerification = Literal['VERIFIED', 'REVIEW_REQUIRED', 'UNVERIFIED', 'REJECTED']
DateCalendar = Literal['SOLAR_HIJRI', 'GREGORIAN', 'UNKNOWN']
BillSourceType = Literal['NATIVE_DOCUMENT', 'OCR', 'USER_INPUT', 'USER_CORRECTED']
IssueSeverity = Literal['INFO', 'WARNING', 'BLOCKED']
HistoryStatus = Literal['MEASURED', 'ESTIMATED', 'EXCLUDED_DUPLICATE', 'EXCLUDED_OVERLAP']
CurrencyCode = Literal['IRR', 'TOMAN', 'USD', 'EUR', 'TRY', 'AED', 'SAR', 'QAR', 'UNKNOWN']
ConfidenceScore = Annotated[float, Field(ge=0, le=1)]
NonNegative = Annotated[float, Field(ge=0)]
Positive = Annotated[float, Field(gt=0)]

ERROR_CODES = frozenset({
    'UNSUPPORTED_DOCUMENT_TYPE', 'DOCUMENT_TOO_LARGE', 'DOCUMENT_CORRUPTED',
    'DOCUMENT_EMPTY', 'DOCUMENT_PAGE_LIMIT_EXCEEDED',
    'OCR_UNAVAILABLE', 'OCR_LOW_CONFIDENCE',
    'BILL_CONSUMPTION_MISSING', 'BILL_DATE_INVALID', 'BILL_PERIOD_INVALID',
    'METER_READING_CONFLICT', 'ENERGY_COMPONENT_MISMATCH',
    'TOTAL_COST_MISMATCH', 'UNKNOWN_CURRENCY', 'UNKNOWN_TARIFF',
    'DUPLICATE_BILL', 'OVERLAPPING_BILL_PERIOD',
})
WARNING_CODES = frozenset({
    'LOW_FIELD_CONFIDENCE', 'OCR_FALLBACK_USED', 'AMBIGUOUS_LABEL',
    'AMBIGUOUS_UNIT', 'DATE_CALENDAR_INFERRED', 'TARIFF_NOT_IDENTIFIED',
    'DEMAND_NOT_AVAILABLE', 'PROFILE_SYNTHETIC', 'INSUFFICIENT_HISTORY',
    'MISSING_PERIOD', 'BILLING_DAYS_MISMATCH', 'METER_MULTIPLIER_USED',
})


class NormalizedDate(Model):
    raw_date: str
    calendar: DateCalendar
    normalized_date: date | None = None
    timezone: str | None = None
    confidence: ConfidenceScore = 0.0


class BillFieldProvenance(Model):
    field_name: Identifier
    raw_label: str | None = None
    raw_value: str
    normalized_value: str | None = None
    unit: str | None = None
    page: Annotated[int, Field(ge=1, strict=True)]
    bounding_box: BoundingBox | None = None
    extraction_method: ExtractionMethod
    source_text: str | None = None
    confidence: ConfidenceScore
    verification_status: BillVerification = 'UNVERIFIED'
    needs_review: bool = False


class TariffInfo(Model):
    tariff_name: str | None = None
    tariff_code: str | None = None
    energy_rate: NonNegative | None = None
    peak_rate: NonNegative | None = None
    mid_peak_rate: NonNegative | None = None
    off_peak_rate: NonNegative | None = None
    demand_rate: NonNegative | None = None
    fixed_charge: NonNegative | None = None
    tax_rate: NonNegative | None = None
    currency: CurrencyCode = 'UNKNOWN'
    evidence: list[BillFieldProvenance] = Field(default_factory=list, max_length=100)
class BillRecord(Model):
    bill_id: Identifier
    document_id: Identifier
    utility_name: str | None = None
    country: str | None = None
    region: str | None = None
    customer_type: str | None = None
    tariff_class: str | None = None
    account_id: str | None = None
    meter_id: str | None = None
    billing_period_start: NormalizedDate | None = None
    billing_period_end: NormalizedDate | None = None
    billing_days: Annotated[int, Field(strict=True)] | None = None
    previous_reading: NonNegative | None = None
    current_reading: NonNegative | None = None
    meter_multiplier: Positive | None = None
    ct_ratio: Positive | None = None
    pt_ratio: Positive | None = None
    consumption_kwh: NonNegative | None = None
    peak_kwh: NonNegative | None = None
    mid_peak_kwh: NonNegative | None = None
    off_peak_kwh: NonNegative | None = None
    reactive_energy_kvarh: NonNegative | None = None
    maximum_demand_kw: NonNegative | None = None
    maximum_demand_kva: NonNegative | None = None
    contract_demand_kw: NonNegative | None = None
    power_factor: Annotated[float, Field(gt=0, le=1)] | None = None
    fixed_charge: NonNegative | None = None
    energy_charge: NonNegative | None = None
    demand_charge: NonNegative | None = None
    tax: NonNegative | None = None
    other_charges: NonNegative | None = None
    total_amount: NonNegative | None = None
    currency: CurrencyCode = 'UNKNOWN'
    bill_identifier: str | None = None
    payment_identifier: str | None = None
    tariff: TariffInfo | None = None
    source_type: BillSourceType
    verification_status: BillVerification = 'UNVERIFIED'
    confidence: ConfidenceScore = 0.0
    field_provenance: list[BillFieldProvenance] = Field(default_factory=list, max_length=500)
    review_flags: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode='after')
    def provenance_consistency(self):
        names = [p.field_name for p in self.field_provenance]
        if len(names) != len(set(names)):
            # Multiple evidence items per field belong in a richer evidence list, not duplicate final values.
            raise ValueError('Final bill record contains duplicate field provenance entries')
        return self
class BillValidationIssue(Model):
    code: str
    severity: IssueSeverity
    field_name: str | None = None
    message: str
    expected: str | None = None
    actual: str | None = None


class BillValidationResult(Model):
    bill_id: Identifier
    status: BillVerification
    confidence: ConfidenceScore
    issues: list[BillValidationIssue] = Field(default_factory=list, max_length=200)
    review_flags: list[str] = Field(default_factory=list, max_length=100)


class BillAnalysisResult(Model):
    is_electricity_bill: bool
    classification_confidence: ConfidenceScore
    classification_reasons: list[str] = Field(default_factory=list, max_length=50)
    document: DocumentMetadata
    document_extraction: DocumentExtraction
    bill: BillRecord
    validation: BillValidationResult
    document_sha256: Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
    extraction_warnings: list[str] = Field(default_factory=list, max_length=100)
    persisted: bool = False


class BillCorrection(Model):
    bill_id: Identifier
    field_name: Identifier
    original_value: str | None = None
    corrected_value: str
    corrected_by: Annotated[str, Field(min_length=1, max_length=256)]
    correction_timestamp: datetime
    extraction_method: Literal['USER_CORRECTED'] = 'USER_CORRECTED'


class ConsumptionHistoryEntry(Model):
    bill_id: Identifier
    account_key: str | None = None
    period_start: date
    period_end: date
    billing_days: Annotated[int, Field(gt=0, strict=True)]
    kwh: NonNegative
    peak_kwh: NonNegative | None = None
    mid_peak_kwh: NonNegative | None = None
    off_peak_kwh: NonNegative | None = None
    demand_kw: NonNegative | None = None
    cost: NonNegative | None = None
    currency: CurrencyCode = 'UNKNOWN'
    kwh_per_day: NonNegative
    effective_blended_cost_per_kwh: NonNegative | None = None
    status: HistoryStatus = 'MEASURED'
    confidence: ConfidenceScore = 0.0
    warnings: list[str] = Field(default_factory=list, max_length=50)
class ConsumptionHistory(Model):
    entries: list[ConsumptionHistoryEntry] = Field(default_factory=list, max_length=10000)
    warnings: list[str] = Field(default_factory=list, max_length=200)


class ConsumptionSummary(Model):
    bill_count: Annotated[int, Field(ge=0, strict=True)]
    coverage_start: date | None = None
    coverage_end: date | None = None
    total_kwh: NonNegative | None = None
    average_daily_kwh: NonNegative | None = None
    average_monthly_kwh: NonNegative | None = None
    min_month_kwh: NonNegative | None = None
    max_month_kwh: NonNegative | None = None
    annualized_kwh: NonNegative | None = None
    annualized_status: Literal['MEASURED', 'ESTIMATED', 'UNAVAILABLE'] = 'UNAVAILABLE'
    seasonality_index: dict[str, float] = Field(default_factory=dict)
    peak_month: str | None = None
    low_month: str | None = None
    peak_demand_kw: NonNegative | None = None
    average_effective_cost_per_kwh: NonNegative | None = None
    cost_currency: CurrencyCode = 'UNKNOWN'
    data_completeness: ConfidenceScore = 0.0
    confidence: ConfidenceScore = 0.0
    warnings: list[str] = Field(default_factory=list, max_length=200)


class BillHistoryRequest(Model):
    bills: list[BillRecord] = Field(min_length=1, max_length=10000)


class ProfileCalibrationRequest(Model):
    template: dict
    bills: list[BillRecord] = Field(min_length=1, max_length=120)


class ProfileCalibrationMetric(Model):
    month: str
    before_kwh: NonNegative
    target_kwh: NonNegative
    after_kwh: NonNegative
    scale_factor: NonNegative
    monthly_error_kwh: float


class ProfileCalibrationResult(Model):
    profile: dict
    metrics: list[ProfileCalibrationMetric]
    annual_error_kwh: float
    confidence: ConfidenceScore
    warnings: list[str] = Field(default_factory=list, max_length=100)


class IntervalConsumptionPoint(Model):
    timestamp: datetime
    power_kw: NonNegative | None = None
    energy_kwh: NonNegative | None = None
    quality: Literal['MEASURED', 'MISSING', 'FILLED', 'ESTIMATED'] = 'MEASURED'
    source_format: Literal['CSV', 'EXCEL', 'JSON', 'AMI', 'SMART_METER', 'OTHER'] = 'OTHER'

    @model_validator(mode='after')
    def value_required(self):
        if self.timestamp.tzinfo is None:
            raise ValueError('Interval timestamp must be timezone-aware')
        if self.quality != 'MISSING' and self.power_kw is None and self.energy_kwh is None:
            raise ValueError('Non-missing interval requires power_kw or energy_kwh')
        return self
