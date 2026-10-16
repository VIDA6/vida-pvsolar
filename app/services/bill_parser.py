"""Configurable label/value bill interpretation independent of OCR engine."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..platform.bills import (
    BillFieldProvenance, BillRecord, TariffInfo,
)
from ..platform.document_intelligence import BoundingBox, DocumentExtraction
from .bill_normalization import (
    digits_only, normalize_date, normalize_text, parse_number,
)

Kind = Literal['NUMBER', 'INTEGER', 'IDENTIFIER', 'DATE', 'TEXT']


@dataclass(frozen=True)
class FieldSpec:
    kind: Kind
    unit: str | None
    aliases: tuple[tuple[str, float], ...]


DEFAULT_LABEL_REGISTRY: dict[str, FieldSpec] = {
    'consumption_kwh': FieldSpec('NUMBER', 'kWh', (
        ('مصرف دوره', .98), ('انرژی مصرفی', .95), ('مصرف کل', .90),
        ('Consumption', .95), ('Energy Usage', .95), ('Total Energy', .85),
        ('مصرف', .70),
    )),
    'billing_days': FieldSpec('INTEGER', 'day', (
        ('تعداد روز', .99), ('روز دوره', .90), ('Billing Days', .98), ('Days', .75),
    )),
    'previous_reading': FieldSpec('NUMBER', 'kWh', (
        ('قرائت قبلی', .98), ('عدد قبلی کنتور', .95), ('Previous Reading', .98),
    )),
    'current_reading': FieldSpec('NUMBER', 'kWh', (
        ('قرائت فعلی', .98), ('عدد فعلی کنتور', .95), ('Current Reading', .98),
    )),
    'meter_multiplier': FieldSpec('NUMBER', None, (
        ('ضریب کنتور', .99), ('Meter Multiplier', .99), ('Multiplier', .85),
    )),
    'ct_ratio': FieldSpec('NUMBER', None, (
        ('ضریب CT', .99), ('CT Ratio', .99),
    )),
    'pt_ratio': FieldSpec('NUMBER', None, (
        ('ضریب PT', .99), ('PT Ratio', .99),
    )),
    'peak_kwh': FieldSpec('NUMBER', 'kWh', (
        ('مصرف اوج بار', .99), ('اوج بار', .90), ('Peak Energy', .98), ('Peak kWh', .99),
    )),
    'mid_peak_kwh': FieldSpec('NUMBER', 'kWh', (
        ('مصرف میان باری', .99), ('میان باری', .92), ('Mid Peak', .98), ('Mid-Peak', .98),
    )),
    'off_peak_kwh': FieldSpec('NUMBER', 'kWh', (
        ('مصرف کم باری', .99), ('کم باری', .92), ('Off Peak', .98), ('Off-Peak', .98),
    )),
    'reactive_energy_kvarh': FieldSpec('NUMBER', 'kvarh', (
        ('انرژی راکتیو', .99), ('مصرف راکتیو', .95), ('Reactive Energy', .98),
    )),
    'maximum_demand_kw': FieldSpec('NUMBER', 'kW', (
        ('حداکثر دیماند', .99), ('دیماند مصرفی', .95), ('Maximum Demand', .98), ('Max Demand', .95),
    )),
    'maximum_demand_kva': FieldSpec('NUMBER', 'kVA', (
        ('حداکثر دیماند kVA', .99), ('Maximum Demand kVA', .99),
    )),
    'contract_demand_kw': FieldSpec('NUMBER', 'kW', (
        ('قدرت قراردادی', .99), ('دیماند قراردادی', .98), ('Contract Demand', .98),
    )),
    'power_factor': FieldSpec('NUMBER', None, (
        ('ضریب قدرت', .99), ('Power Factor', .99), ('PF', .80),
    )),
    'fixed_charge': FieldSpec('NUMBER', 'currency', (
        ('آبونمان', .98), ('هزینه ثابت', .95), ('Fixed Charge', .98),
    )),
    'energy_charge': FieldSpec('NUMBER', 'currency', (
        ('بهای انرژی', .99), ('هزینه انرژی', .96), ('Energy Charge', .98),
    )),
    'demand_charge': FieldSpec('NUMBER', 'currency', (
        ('بهای دیماند', .99), ('هزینه دیماند', .97), ('Demand Charge', .98),
    )),
    'tax': FieldSpec('NUMBER', 'currency', (
        ('مالیات', .98), ('ارزش افزوده', .90), ('Tax', .98), ('VAT', .95),
    )),
    'other_charges': FieldSpec('NUMBER', 'currency', (
        ('سایر هزینه ها', .98), ('سایر عوارض', .90), ('Other Charges', .98),
    )),
    'total_amount': FieldSpec('NUMBER', 'currency', (
        ('مبلغ قابل پرداخت', .99), ('مبلغ کل', .95), ('Total Amount', .98), ('Amount Due', .98),
    )),
    'bill_identifier': FieldSpec('IDENTIFIER', None, (
        ('شناسه قبض', .99), ('Bill ID', .98), ('Bill Identifier', .99),
    )),
    'payment_identifier': FieldSpec('IDENTIFIER', None, (
        ('شناسه پرداخت', .99), ('Payment ID', .98), ('Payment Identifier', .99),
    )),
    'meter_id': FieldSpec('IDENTIFIER', None, (
        ('شماره کنتور', .99), ('Meter Number', .98), ('Meter ID', .98),
    )),
    'account_id': FieldSpec('IDENTIFIER', None, (
        ('شماره پرونده', .95), ('شماره اشتراک', .98), ('Account Number', .98), ('Account ID', .98),
    )),
    'billing_period_start': FieldSpec('DATE', None, (
        ('تاریخ قرائت قبلی', .99), ('شروع دوره', .95), ('Period Start', .98), ('From Date', .95),
    )),
    'billing_period_end': FieldSpec('DATE', None, (
        ('تاریخ قرائت', .90), ('تاریخ قرائت فعلی', .99), ('پایان دوره', .95),
        ('Period End', .98), ('To Date', .95),
    )),
    'tariff_class': FieldSpec('TEXT', None, (
        ('نوع تعرفه', .99), ('تعرفه', .90), ('Tariff Class', .98), ('Tariff', .85),
    )),
    'tariff_code': FieldSpec('TEXT', None, (
        ('کد تعرفه', .99), ('Tariff Code', .99),
    )),
    'energy_rate': FieldSpec('NUMBER', 'currency/kWh', (
        ('نرخ انرژی', .98), ('Energy Rate', .98),
    )),
    'peak_rate': FieldSpec('NUMBER', 'currency/kWh', (
        ('نرخ اوج بار', .99), ('Peak Rate', .98),
    )),
    'mid_peak_rate': FieldSpec('NUMBER', 'currency/kWh', (
        ('نرخ میان باری', .99), ('Mid Peak Rate', .98),
    )),
    'off_peak_rate': FieldSpec('NUMBER', 'currency/kWh', (
        ('نرخ کم باری', .99), ('Off Peak Rate', .98),
    )),
    'demand_rate': FieldSpec('NUMBER', 'currency/kW', (
        ('نرخ دیماند', .99), ('Demand Rate', .98),
    )),
    'tax_rate': FieldSpec('NUMBER', '%', (
        ('نرخ مالیات', .98), ('Tax Rate', .98), ('VAT Rate', .98),
    )),
}
@dataclass(frozen=True)
class TextCandidate:
    page: int
    raw: str
    normalized: str
    method: str
    confidence: float
    bounding_box: BoundingBox | None = None


def _candidates(document: DocumentExtraction) -> list[TextCandidate]:
    out: list[TextCandidate] = []
    for page in document.pages:
        if page.blocks:
            for block in sorted(page.blocks, key=lambda b: b.reading_order):
                raw = block.text.strip()
                if raw:
                    out.append(TextCandidate(
                        page=page.page,
                        raw=raw,
                        normalized=normalize_text(raw),
                        method="OCR",
                        confidence=block.confidence,
                        bounding_box=block.bounding_box,
                    ))
        else:
            for raw in page.text.splitlines():
                raw = raw.strip()
                if raw:
                    out.append(TextCandidate(
                        page=page.page, raw=raw, normalized=normalize_text(raw),
                        method=page.method, confidence=page.confidence,
                    ))
    for table in document.tables:
        rows: dict[int, list] = {}
        for cell in table.cells:
            rows.setdefault(cell.row, []).append(cell)
        for row_cells in rows.values():
            ordered = sorted(row_cells, key=lambda c: c.column)
            raw = ' | '.join(c.text for c in ordered)
            out.append(TextCandidate(
                page=table.page, raw=raw, normalized=normalize_text(raw),
                method='TABLE_EXTRACTION',
                confidence=min(c.confidence for c in ordered),
            ))
    return out


def _remainder(candidate: TextCandidate, alias: str) -> str:
    raw_idx = candidate.raw.casefold().find(alias.casefold())
    if raw_idx >= 0:
        before = candidate.raw[:raw_idx].strip(' :：|=-')
        after = candidate.raw[raw_idx + len(alias):].strip(' :：|=-')
        return after or before

    normalized_alias = normalize_text(alias)
    idx = candidate.normalized.casefold().find(normalized_alias.casefold())
    if idx < 0:
        return ''
    before = candidate.normalized[:idx].strip(' :：|=-')
    after = candidate.normalized[idx + len(normalized_alias):].strip(' :：|=-')
    return after or before


def _extract_value(kind: Kind, text: str, *, timezone: str):
    if kind == 'NUMBER':
        return parse_number(text)
    if kind == 'INTEGER':
        value = parse_number(text)
        return int(value) if value is not None and value.is_integer() else None
    if kind == 'IDENTIFIER':
        return digits_only(text) or (normalize_text(text).strip() or None)
    if kind == 'DATE':
        return normalize_date(text, timezone=timezone)
    if kind == 'TEXT':
        return normalize_text(text).strip() or None
    return None


def _currency_from_text(text: str) -> tuple[str, float, str | None]:
    normalized = normalize_text(text).casefold()
    hits: list[tuple[str, str]] = []
    for marker, currency in (
        ('تومان', 'TOMAN'), ('ریال', 'IRR'), ('irr', 'IRR'),
        ('toman', 'TOMAN'), ('usd', 'USD'), ('$', 'USD'),
        ('eur', 'EUR'), ('€', 'EUR'), ('try', 'TRY'),
        ('aed', 'AED'), ('sar', 'SAR'), ('qar', 'QAR'),
    ):
        if marker.casefold() in normalized:
            hits.append((marker, currency))
    unique = {currency for _, currency in hits}
    if len(unique) == 1:
        currency = next(iter(unique))
        marker = next(marker for marker, cur in hits if cur == currency)
        return currency, .99 if marker not in {'$', '€'} else .9, marker
    if len(unique) > 1:
        return 'UNKNOWN', .2, None
    return 'UNKNOWN', 0.0, None
def parse_bill(
    document: DocumentExtraction, *, country_hint: str | None = None,
    region_hint: str | None = None, timezone: str = 'Asia/Tehran',
    registry: dict[str, FieldSpec] | None = None,
) -> tuple[BillRecord, bool, float, list[str]]:
    registry = registry or DEFAULT_LABEL_REGISTRY
    candidates = _candidates(document)
    values: dict[str, object] = {}
    provenance: list[BillFieldProvenance] = []
    review_flags: list[str] = []
    found_aliases: dict[str, float] = {}

    for field_name, spec in registry.items():
        best = None
        for candidate_index, candidate in enumerate(candidates):
            for alias, alias_conf in spec.aliases:
                norm_alias = normalize_text(alias)
                if norm_alias.casefold() not in candidate.normalized.casefold():
                    continue
                raw_value = _remainder(candidate, alias)
                parsed = _extract_value(spec.kind, raw_value, timezone=timezone)
                if parsed is None and candidate_index + 1 < len(candidates):
                    neighbor = candidates[candidate_index + 1]
                    if neighbor.page == candidate.page:
                        raw_value = neighbor.raw
                        parsed = _extract_value(spec.kind, raw_value, timezone=timezone)
                if parsed is None:
                    continue
                unit_conf = 1.0
                expected_unit = spec.unit
                if expected_unit and expected_unit not in {'currency', 'currency/kWh', 'currency/kW'}:
                    line_fold = candidate.normalized.casefold()
                    if expected_unit.casefold() not in line_fold and field_name not in {
                        'consumption_kwh', 'peak_kwh', 'mid_peak_kwh',
                        'off_peak_kwh', 'previous_reading', 'current_reading',
                    }:
                        unit_conf = .85
                score = candidate.confidence * alias_conf * unit_conf
                if best is None or score > best[0]:
                    best = (
                        score, parsed, raw_value, alias, candidate,
                        expected_unit, alias_conf,
                    )
        if best is None:
            continue
        score, parsed, raw_value, alias, candidate, unit, alias_conf = best
        values[field_name] = parsed
        found_aliases[field_name] = alias_conf
        normalized_value = (
            parsed.model_dump_json() if hasattr(parsed, 'model_dump_json') else str(parsed)
        )
        needs_review = score < .8 or alias_conf < .8
        if needs_review:
            review_flags.append('LOW_FIELD_CONFIDENCE')
        if alias_conf < .8:
            review_flags.append('AMBIGUOUS_LABEL')
        provenance.append(BillFieldProvenance(
            field_name=field_name, raw_label=alias, raw_value=raw_value,
            normalized_value=normalized_value, unit=unit,
            page=candidate.page, bounding_box=candidate.bounding_box,
            extraction_method=candidate.method,
            source_text=candidate.raw, confidence=max(0.0, min(1.0, score)),
            verification_status='REVIEW_REQUIRED' if needs_review else 'UNVERIFIED',
            needs_review=needs_review,
        ))

    full_text = '\n'.join(c.raw for c in candidates)
    currency, currency_conf, currency_marker = _currency_from_text(full_text)
    if currency_marker is not None:
        page = next((c.page for c in candidates if currency_marker.casefold() in c.normalized.casefold()), 1)
        provenance.append(BillFieldProvenance(
            field_name='currency', raw_label=currency_marker,
            raw_value=currency_marker, normalized_value=currency,
            unit=currency, page=page, extraction_method='RULE_BASED',
            source_text=currency_marker, confidence=currency_conf,
            verification_status='UNVERIFIED', needs_review=False,
        ))
    elif any(
        name in values for name in
        ('fixed_charge', 'energy_charge', 'demand_charge', 'tax', 'total_amount')
    ):
        review_flags.append('UNKNOWN_CURRENCY')

    tariff_fields = {
        key: values.pop(key) for key in list(values)
        if key in {'tariff_code', 'energy_rate', 'peak_rate', 'mid_peak_rate',
                   'off_peak_rate', 'demand_rate', 'tax_rate'}
    }
    tariff = None
    if tariff_fields or values.get('tariff_class'):
        tariff = TariffInfo(
            tariff_name=values.get('tariff_class'),
            tariff_code=tariff_fields.get('tariff_code'),
            energy_rate=tariff_fields.get('energy_rate'),
            peak_rate=tariff_fields.get('peak_rate'),
            mid_peak_rate=tariff_fields.get('mid_peak_rate'),
            off_peak_rate=tariff_fields.get('off_peak_rate'),
            demand_rate=tariff_fields.get('demand_rate'),
            tax_rate=tariff_fields.get('tax_rate'),
            fixed_charge=values.get('fixed_charge'),
            currency=currency,
            evidence=[
                p for p in provenance
                if p.field_name.startswith('tariff') or p.field_name.endswith('_rate')
            ],
        )

    evidence_conf = [p.confidence for p in provenance]
    base_confidence = sum(evidence_conf) / len(evidence_conf) if evidence_conf else 0.0
    reasons: list[str] = []
    score = 0.0
    for field, weight in (
        ('consumption_kwh', .35), ('billing_days', .15),
        ('meter_id', .10), ('bill_identifier', .10),
        ('billing_period_end', .10), ('total_amount', .10),
        ('peak_kwh', .05), ('off_peak_kwh', .05),
    ):
        if field in values or any(p.field_name == field for p in provenance):
            score += weight
            reasons.append(f'FOUND:{field}')
    electricity_markers = ('برق', 'electricity', 'kwh', 'کیلووات ساعت')
    if any(marker in normalize_text(full_text).casefold() for marker in electricity_markers):
        score += .15
        reasons.append('ELECTRICITY_MARKER')
    score = min(1.0, score)
    is_bill = score >= .45

    bill_identifier = values.get('bill_identifier')
    suffix = str(bill_identifier)[-20:] if bill_identifier else document.document.sha256[:20]
    bill_id = f'bill.{suffix}'
    return BillRecord(
        bill_id=bill_id,
        document_id=document.document.document_id,
        utility_name=None,
        country=country_hint,
        region=region_hint,
        source_type='OCR' if document.ocr_used else 'NATIVE_DOCUMENT',
        verification_status='UNVERIFIED',
        confidence=min(base_confidence, score) if is_bill else base_confidence * .5,
        currency=currency,
        tariff=tariff,
        field_provenance=provenance,
        review_flags=list(dict.fromkeys(review_flags)),
        **values,
    ), is_bill, score, reasons
