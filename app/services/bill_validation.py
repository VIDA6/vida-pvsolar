"""Independent engineering validation and confidence scoring for bill records."""
from __future__ import annotations

import math

from ..platform.bills import (
    BillRecord, BillValidationIssue, BillValidationResult,
)


def _issue(
    code: str, severity: str, message: str, *,
    field_name: str | None = None,
    expected: object | None = None, actual: object | None = None,
) -> BillValidationIssue:
    return BillValidationIssue(
        code=code, severity=severity, field_name=field_name,
        message=message,
        expected=None if expected is None else str(expected),
        actual=None if actual is None else str(actual),
    )


def _relative_mismatch(actual: float, expected: float) -> float:
    denom = max(abs(expected), 1e-9)
    return abs(actual - expected) / denom


def validate_bill(bill: BillRecord) -> BillValidationResult:
    issues: list[BillValidationIssue] = []

    if bill.consumption_kwh is None:
        issues.append(_issue(
            'BILL_CONSUMPTION_MISSING', 'BLOCKED',
            'Consumption kWh is missing and cannot be silently set to zero.',
            field_name='consumption_kwh',
        ))

    start = (
        bill.billing_period_start.normalized_date
        if bill.billing_period_start else None
    )
    end = (
        bill.billing_period_end.normalized_date
        if bill.billing_period_end else None
    )
    if bill.billing_period_start and start is None:
        issues.append(_issue(
            'BILL_DATE_INVALID', 'BLOCKED',
            'Billing-period start date could not be normalized.',
            field_name='billing_period_start',
            actual=bill.billing_period_start.raw_date,
        ))
    if bill.billing_period_end and end is None:
        issues.append(_issue(
            'BILL_DATE_INVALID', 'BLOCKED',
            'Billing-period end date could not be normalized.',
            field_name='billing_period_end',
            actual=bill.billing_period_end.raw_date,
        ))
    if start is not None and end is not None:
        if end <= start:
            issues.append(_issue(
                'BILL_PERIOD_INVALID', 'BLOCKED',
                'Billing-period end must be after start.',
                expected=f'> {start.isoformat()}', actual=end.isoformat(),
            ))
        elif bill.billing_days is not None:
            actual_days = (end - start).days
            if bill.billing_days <= 0:
                issues.append(_issue(
                    'BILL_PERIOD_INVALID', 'BLOCKED',
                    'billing_days must be positive.',
                    field_name='billing_days', actual=bill.billing_days,
                ))
            elif abs(actual_days - bill.billing_days) > 2:
                issues.append(_issue(
                    'BILLING_DAYS_MISMATCH', 'WARNING',
                    'Billing days differ from normalized date span beyond tolerance.',
                    field_name='billing_days',
                    expected=actual_days, actual=bill.billing_days,
                ))
    elif bill.billing_days is not None and bill.billing_days <= 0:
        issues.append(_issue(
            'BILL_PERIOD_INVALID', 'BLOCKED',
            'billing_days must be positive.',
            field_name='billing_days', actual=bill.billing_days,
        ))
    if bill.previous_reading is not None and bill.current_reading is not None:
        if bill.current_reading < bill.previous_reading:
            issues.append(_issue(
                'METER_READING_CONFLICT', 'BLOCKED',
                'Current meter reading is below previous reading and no rollover model is available.',
                expected=f'>= {bill.previous_reading}',
                actual=bill.current_reading,
            ))
        elif bill.consumption_kwh is not None:
            multiplier = bill.meter_multiplier or 1.0
            ct = bill.ct_ratio or 1.0
            pt = bill.pt_ratio or 1.0
            expected_kwh = (
                (bill.current_reading - bill.previous_reading)
                * multiplier * ct * pt
            )
            tolerance = max(1.0, 0.02 * max(expected_kwh, bill.consumption_kwh))
            if abs(bill.consumption_kwh - expected_kwh) > tolerance:
                issues.append(_issue(
                    'METER_READING_CONFLICT', 'WARNING',
                    'Consumption conflicts with meter-reading difference after explicit multiplier/CT/PT factors.',
                    field_name='consumption_kwh',
                    expected=round(expected_kwh, 6),
                    actual=bill.consumption_kwh,
                ))
            if any(x is not None for x in (bill.meter_multiplier, bill.ct_ratio, bill.pt_ratio)):
                issues.append(_issue(
                    'METER_MULTIPLIER_USED', 'INFO',
                    'Meter multiplier/CT/PT factors were explicitly included in reading validation.',
                ))

    components = [bill.peak_kwh, bill.mid_peak_kwh, bill.off_peak_kwh]
    known_components = [x for x in components if x is not None]
    if bill.consumption_kwh is not None and len(known_components) == 3:
        component_total = math.fsum(known_components)
        mismatch = _relative_mismatch(component_total, bill.consumption_kwh)
        tolerance_abs = max(1.0, 0.02 * max(bill.consumption_kwh, component_total))
        if abs(component_total - bill.consumption_kwh) > tolerance_abs:
            issues.append(_issue(
                'ENERGY_COMPONENT_MISMATCH',
                'BLOCKED' if mismatch > .10 else 'WARNING',
                'Peak + mid-peak + off-peak energy does not match total consumption.',
                expected=bill.consumption_kwh,
                actual=round(component_total, 6),
            ))

    charge_fields = [
        bill.fixed_charge, bill.energy_charge, bill.demand_charge,
        bill.tax, bill.other_charges,
    ]
    known_charges = [x for x in charge_fields if x is not None]
    if bill.total_amount is not None and len(known_charges) >= 2:
        charge_total = math.fsum(known_charges)
        tolerance = max(1.0, 0.01 * max(bill.total_amount, charge_total))
        if abs(charge_total - bill.total_amount) > tolerance:
            mismatch = _relative_mismatch(charge_total, bill.total_amount)
            issues.append(_issue(
                'TOTAL_COST_MISMATCH',
                'BLOCKED' if mismatch > .20 else 'WARNING',
                'Known charge components do not reconcile to total amount within rounding tolerance.',
                expected=bill.total_amount,
                actual=round(charge_total, 6),
            ))

    if bill.total_amount is not None and bill.currency == 'UNKNOWN':
        issues.append(_issue(
            'UNKNOWN_CURRENCY', 'WARNING',
            'Currency/denomination is not identified; no silent Rial/Toman conversion is allowed.',
            field_name='currency',
        ))

    if bill.tariff is None or (
        bill.tariff.tariff_name is None
        and bill.tariff.tariff_code is None
        and all(
            value is None for value in (
                bill.tariff.energy_rate if bill.tariff else None,
                bill.tariff.peak_rate if bill.tariff else None,
                bill.tariff.mid_peak_rate if bill.tariff else None,
                bill.tariff.off_peak_rate if bill.tariff else None,
                bill.tariff.demand_rate if bill.tariff else None,
            )
        )
    ):
        issues.append(_issue(
            'UNKNOWN_TARIFF', 'INFO',
            'Tariff was not identified from explicit bill evidence.',
        ))

    for evidence in bill.field_provenance:
        if evidence.confidence < .75:
            issues.append(_issue(
                'LOW_FIELD_CONFIDENCE', 'WARNING',
                'Extracted field confidence is below review threshold.',
                field_name=evidence.field_name,
                actual=round(evidence.confidence, 4),
            ))
    blocked = [i for i in issues if i.severity == 'BLOCKED']
    warnings = [i for i in issues if i.severity == 'WARNING']
    confidence = bill.confidence
    if blocked:
        confidence *= 0.55
    confidence *= 0.90 ** min(len(warnings), 5)
    confidence = max(0.0, min(1.0, confidence))

    fatal_codes = {
        'BILL_PERIOD_INVALID',
        'BILL_DATE_INVALID',
    }
    if any(i.code in fatal_codes and i.severity == 'BLOCKED' for i in issues):
        status = 'REJECTED'
    elif blocked or warnings:
        status = 'REVIEW_REQUIRED'
    elif confidence >= .90:
        status = 'VERIFIED'
    elif confidence > 0:
        status = 'UNVERIFIED'
    else:
        status = 'UNVERIFIED'

    flags: list[str] = []
    for issue in issues:
        mapping = {
            'LOW_FIELD_CONFIDENCE': 'LOW_FIELD_CONFIDENCE',
            'METER_READING_CONFLICT': 'CONFLICTING_VALUES',
            'UNKNOWN_TARIFF': 'UNKNOWN_TARIFF',
            'BILL_DATE_INVALID': 'DATE_AMBIGUOUS',
            'TOTAL_COST_MISMATCH': 'TOTAL_COST_MISMATCH',
            'ENERGY_COMPONENT_MISMATCH': 'ENERGY_COMPONENT_MISMATCH',
        }
        flag = mapping.get(issue.code)
        if flag:
            flags.append(flag)
    flags.extend(bill.review_flags)

    return BillValidationResult(
        bill_id=bill.bill_id,
        status=status,
        confidence=confidence,
        issues=issues,
        review_flags=list(dict.fromkeys(flags)),
    )
