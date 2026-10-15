"""Consumption-history assembly, overlap protection and summary metrics."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date

from ..platform.bills import (
    BillRecord, ConsumptionHistory, ConsumptionHistoryEntry, ConsumptionSummary,
)
from .bill_common import account_key as _account_key, billing_period as _period


def _semantic_key(bill: BillRecord):
    start, end = _period(bill)
    if bill.bill_identifier:
        return ('bill_identifier', bill.bill_identifier)
    if start and end and bill.consumption_kwh is not None:
        return (
            'period',
            _account_key(bill), bill.meter_id,
            start.isoformat(), end.isoformat(),
            round(bill.consumption_kwh, 6),
        )
    return ('bill_id', bill.bill_id)


def build_history(bills: list[BillRecord]) -> ConsumptionHistory:
    ordered = sorted(
        bills,
        key=lambda b: (
            (_period(b)[0] or date.max),
            (_period(b)[1] or date.max),
            b.bill_id,
        ),
    )
    entries: list[ConsumptionHistoryEntry] = []
    warnings: list[str] = []
    seen: set[tuple] = set()
    accepted_by_account: dict[str, list[tuple[date, date, str]]] = defaultdict(list)

    for bill in ordered:
        start, end = _period(bill)
        if (
            start is None or end is None or end <= start
            or bill.billing_days is None or bill.billing_days <= 0
            or bill.consumption_kwh is None
        ):
            warnings.append(f'INCOMPLETE_BILL_EXCLUDED:{bill.bill_id}')
            continue
        key = _semantic_key(bill)
        duplicate = key in seen
        seen.add(key)
        account_key = _account_key(bill)
        overlap = False
        if account_key:
            overlap = any(
                start < other_end and end > other_start
                for other_start, other_end, _ in accepted_by_account[account_key]
            )

        status = 'MEASURED'
        entry_warnings: list[str] = []
        if duplicate:
            status = 'EXCLUDED_DUPLICATE'
            entry_warnings.append('DUPLICATE_BILL')
            warnings.append(f'DUPLICATE_BILL:{bill.bill_id}')
        elif overlap:
            status = 'EXCLUDED_OVERLAP'
            entry_warnings.append('OVERLAPPING_BILL_PERIOD')
            warnings.append(f'OVERLAPPING_BILL_PERIOD:{bill.bill_id}')
        else:
            if account_key:
                accepted_by_account[account_key].append((start, end, bill.bill_id))

        blended = (
            bill.total_amount / bill.consumption_kwh
            if bill.total_amount is not None and bill.consumption_kwh > 0
            else None
        )
        entries.append(ConsumptionHistoryEntry(
            bill_id=bill.bill_id,
            account_key=account_key,
            period_start=start, period_end=end,
            billing_days=bill.billing_days,
            kwh=bill.consumption_kwh,
            peak_kwh=bill.peak_kwh,
            mid_peak_kwh=bill.mid_peak_kwh,
            off_peak_kwh=bill.off_peak_kwh,
            demand_kw=bill.maximum_demand_kw,
            cost=bill.total_amount,
            currency=bill.currency,
            kwh_per_day=bill.consumption_kwh / bill.billing_days,
            effective_blended_cost_per_kwh=blended,
            status=status,
            confidence=bill.confidence,
            warnings=entry_warnings,
        ))

    return ConsumptionHistory(
        entries=entries, warnings=list(dict.fromkeys(warnings))
    )
def _month_key(entry: ConsumptionHistoryEntry) -> str:
    return entry.period_end.strftime('%Y-%m')


def _month_span(start: date, end: date) -> list[str]:
    year, month = start.year, start.month
    out: list[str] = []
    while (year, month) <= (end.year, end.month):
        out.append(f'{year:04d}-{month:02d}')
        month += 1
        if month == 13:
            year += 1
            month = 1
    return out


def summarize_history(history: ConsumptionHistory) -> ConsumptionSummary:
    accepted = [
        e for e in history.entries if e.status in {'MEASURED', 'ESTIMATED'}
    ]
    if not accepted:
        return ConsumptionSummary(
            bill_count=0, data_completeness=0.0, confidence=0.0,
            warnings=list(dict.fromkeys([
                *history.warnings, 'INSUFFICIENT_HISTORY'
            ])),
        )

    total_kwh = math.fsum(e.kwh for e in accepted)
    total_days = sum(e.billing_days for e in accepted)
    start = min(e.period_start for e in accepted)
    end = max(e.period_end for e in accepted)
    span_days = max(1, (end - start).days)
    completeness = min(1.0, total_days / span_days)

    monthly = defaultdict(float)
    for entry in accepted:
        monthly[_month_key(entry)] += entry.kwh
    month_values = list(monthly.values())
    average_month = total_kwh / len(monthly) if monthly else None
    peak_month = max(monthly, key=monthly.get) if monthly else None
    low_month = min(monthly, key=monthly.get) if monthly else None

    expected_months = _month_span(start, end)
    missing_months = [m for m in expected_months if m not in monthly]
    warnings = list(history.warnings)
    if missing_months:
        warnings.extend(f'MISSING_PERIOD:{m}' for m in missing_months)

    if span_days >= 330 and span_days <= 400 and not missing_months:
        annualized = total_kwh
        annual_status = 'MEASURED'
    else:
        annualized = total_kwh / total_days * 365.0 if total_days > 0 else None
        annual_status = 'ESTIMATED' if annualized is not None else 'UNAVAILABLE'
        warnings.append('INSUFFICIENT_HISTORY')

    seasonality: dict[str, float] = {}
    if len(monthly) >= 6 and average_month and average_month > 0:
        seasonality = {
            month: value / average_month for month, value in sorted(monthly.items())
        }

    currencies = {
        e.currency for e in accepted
        if e.cost is not None and e.currency != 'UNKNOWN'
    }
    blended = None
    cost_currency = 'UNKNOWN'
    if len(currencies) == 1:
        currency = next(iter(currencies))
        cost_entries = [e for e in accepted if e.cost is not None and e.currency == currency]
        cost_kwh = math.fsum(e.kwh for e in cost_entries)
        if cost_kwh > 0:
            blended = math.fsum(e.cost for e in cost_entries) / cost_kwh
            cost_currency = currency
    elif len(currencies) > 1:
        warnings.append('MIXED_CURRENCY_COST_NOT_AGGREGATED')

    peak_demand_values = [e.demand_kw for e in accepted if e.demand_kw is not None]
    base_conf = math.fsum(e.confidence for e in accepted) / len(accepted)
    confidence = base_conf * (0.7 + 0.3 * completeness)
    if missing_months:
        confidence *= .9
    if len(accepted) < 6:
        confidence *= .85

    return ConsumptionSummary(
        bill_count=len(accepted), coverage_start=start, coverage_end=end,
        total_kwh=total_kwh,
        average_daily_kwh=total_kwh / total_days if total_days else None,
        average_monthly_kwh=average_month,
        min_month_kwh=min(month_values) if month_values else None,
        max_month_kwh=max(month_values) if month_values else None,
        annualized_kwh=annualized,
        annualized_status=annual_status,
        seasonality_index=seasonality,
        peak_month=peak_month, low_month=low_month,
        peak_demand_kw=max(peak_demand_values) if peak_demand_values else None,
        average_effective_cost_per_kwh=blended,
        cost_currency=cost_currency,
        data_completeness=completeness,
        confidence=max(0.0, min(1.0, confidence)),
        warnings=list(dict.fromkeys(warnings)),
    )
